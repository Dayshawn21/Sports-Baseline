import asyncio
import copy
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import cast

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.game_odds import GameMarket
from app.ingest import game_odds_io, game_odds_the_odds_api
from app.repositories import nba as nba_repo
from app.repositories import nfl as nfl_repo
from app.repositories import sport_game_odds
from app.services.nba.odds_source import NbaOddsSource
from app.services.nfl.odds_source import NflOddsIoSource

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)
NFL_EVENT = {
    **{key: value for key, value in json.loads((FIXTURES / "odds_api_io_nfl_event.json").read_text(encoding="utf-8")).items()},
    "id": 71515872, "date": "2026-12-27T18:00:00Z",
}
NO_START_GAME = {"game_id": 31, "game_date": date(2026, 12, 27), "start_utc": None, "home_team": "DAL", "away_team": "TB"}


class _Session:
    async def __aenter__(self) -> "_Session":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def commit(self) -> None:
        return None


def _provider(monkeypatch: pytest.MonkeyPatch, routes: dict[str, httpx.Response]) -> None:
    original = httpx.AsyncClient

    def handle(request: httpx.Request) -> httpx.Response:
        for suffix, response in routes.items():
            if request.url.path.endswith(suffix):
                return response
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "AsyncClient", lambda *args, **kwargs: original(*args, transport=httpx.MockTransport(handle), **kwargs))


def test_a_game_without_a_stored_start_is_selected_not_crashed_on() -> None:
    selected, counts = game_odds_io.select_events(NflOddsIoSource(), [NFL_EVENT], [NO_START_GAME], NOW)
    assert list(selected) == [71515872]
    assert selected[71515872].stored_start is None
    assert counts["started"] == 0


def test_a_game_without_a_stored_start_still_skips_a_provider_start_in_the_past() -> None:
    late = datetime(2026, 12, 28, tzinfo=UTC)
    selected, counts = game_odds_io.select_events(NflOddsIoSource(), [NFL_EVENT], [NO_START_GAME], late)
    assert selected == {} and counts["started"] == 1


def test_an_odds_api_io_run_writes_a_game_without_a_stored_start(monkeypatch: pytest.MonkeyPatch) -> None:
    events = [{key: value for key, value in NFL_EVENT.items() if key != "bookmakers"}]
    _provider(monkeypatch, {
        "/events": httpx.Response(200, json=events, headers={"x-ratelimit-remaining": "99"}),
        "/odds/multi": httpx.Response(200, json=[copy.deepcopy(NFL_EVENT)], headers={"x-ratelimit-remaining": "98"}),
    })
    written: list[int] = []

    async def write(_db: object, _sport: str, game_id: int, *_: object, **__: object) -> int:
        written.append(game_id)
        return len(written)

    async def games(*_: object) -> list[dict[str, object]]:
        return [dict(NO_START_GAME)]

    monkeypatch.setattr(game_odds_io, "SessionLocal", _Session)
    monkeypatch.setattr(game_odds_io, "_now", lambda: NOW)
    monkeypatch.setattr(nfl_repo, "get_upcoming_games", games)
    monkeypatch.setattr(sport_game_odds, "insert_snapshot", write)
    monkeypatch.setattr(settings, "odds_api_key", "test-key")

    counts = asyncio.run(game_odds_io.run(NflOddsIoSource(), 7, 20, False, game_odds_io.logging.getLogger("test")))

    assert counts["written"] == 3 and set(written) == {31}
    assert "failed" not in counts


def test_the_writer_accepts_a_scheduled_game_whose_start_is_not_known_yet() -> None:
    class Recording:
        statement = ""

        async def execute(self, statement: object, _params: dict[str, object]) -> object:
            self.statement = str(statement)

            class Result:
                @staticmethod
                def scalar_one_or_none() -> int:
                    return 1
            return Result()

    session = Recording()
    market = GameMarket("moneyline", None, "home", "away", -130, 110, 0.55, 0.45, {})
    asyncio.run(sport_game_odds.insert_snapshot(
        cast(AsyncSession, session), "nfl", 31, "odds_api_io", "draftkings", market, game_types=("REG",),
    ))
    assert "g.status = 'scheduled'" in session.statement
    assert "(g.start_utc IS NULL OR g.start_utc > statement_timestamp())" in session.statement


def test_a_write_the_guard_refuses_is_not_counted_as_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    events = json.loads((FIXTURES / "the_odds_api_game_events.json").read_text(encoding="utf-8"))["nba"][:1]
    _provider(monkeypatch, {
        "/sports": httpx.Response(200, json=[], headers={"x-requests-remaining": "480"}),
        "/odds/": httpx.Response(200, json=events, headers={"x-requests-remaining": "477"}),
    })

    async def refuse(*_: object, **__: object) -> None:
        return None

    async def games(*_: object) -> list[dict[str, object]]:
        return [{"game_id": 21, "start_utc": datetime(2030, 10, 20, 23, 10, tzinfo=UTC), "home_team": "DET", "away_team": "BOS"}]

    monkeypatch.setattr(game_odds_the_odds_api, "SessionLocal", _Session)
    monkeypatch.setattr(nba_repo, "get_upcoming_odds_games", games)
    monkeypatch.setattr(sport_game_odds, "insert_snapshot", refuse)
    monkeypatch.setattr(settings, "the_odds_api_key", "test-key")

    counts = asyncio.run(game_odds_the_odds_api.run(NbaOddsSource(), 2, 100, False, game_odds_the_odds_api.logging.getLogger("test")))

    assert counts["matched"] == 1
    assert counts["stored"] == 0 and counts["ineligible_at_write"] == 3
