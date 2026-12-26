"""The game and player pages serve the board's adopted picks, from the same rule and the same newest pull."""
import asyncio
import datetime as dt
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.db.pool import get_db
from app.repositories import nhl, report_snapshots
from app.repositories import nhl_context as context_repo
from app.repositories.report_snapshots import JsonObject, StoredSnapshot
from app.routers import nhl as nhl_router
from app.schemas.nhl import NhlAdoptedPickSchema
from app.services.nhl.line_only_props import build_line_only_props
from app.services.nhl.player_props import build_player_props
from app.services.nhl.prop_board import build_prop_board
from tests.helpers.nfl_track_record_service import GRADED_AT
from tests.test_nhl_prop_adoption_service import DAY, DB, FETCH, NOW, _game, _history, _line, _payload

OLDER = FETCH - dt.timedelta(hours=6)
PLAYER = {"player_id": 7, "name": "Player A", "position": "C"}


@dataclass
class Store:
    lines: list[dict[str, object]] = field(default_factory=lambda: [_line(1, "0.5")])
    game: dict[str, object] = field(default_factory=_game)
    newest_pull: dt.datetime | None = FETCH
    check: JsonObject | None = field(default_factory=_payload)
    reads: list[str] = field(default_factory=list)

    def of_game(self) -> list[dict[str, object]]:
        return [line for line in self.lines if line["game_id"] == self.game["game_id"]]


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    stored = Store()

    def stub(module: object, name: str, value: object) -> None:
        async def read(*_: object, **__: object) -> object:
            stored.reads.append(name)
            return value() if callable(value) else value

        monkeypatch.setattr(module, name, read)

    stub(nhl, "get_game_dates", [DAY])
    stub(nhl, "get_games_on", lambda: [stored.game])
    stub(nhl, "get_game", lambda: stored.game)
    stub(nhl, "get_newest_prop_pull", lambda: stored.newest_pull)
    stub(nhl, "get_date_line_only_lines", lambda: {1: stored.of_game()})
    stub(nhl, "get_line_only_lines", stored.of_game)
    stub(nhl, "get_player", PLAYER)
    stub(nhl, "get_player_line_dates", [DAY])
    stub(nhl, "get_player_lines", lambda: [line for line in stored.lines if line["player_id"] == 7])
    stub(nhl, "get_player_played_games", [])
    stub(nhl, "get_prior_history", {7: _history(), 8: _history(8)})
    stub(nhl, "get_completed_results", [])
    stub(nhl, "get_latest_market_rows", [])
    stub(nhl, "get_line_movement", [])
    stub(nhl, "get_prop_line_counts", {})
    stub(context_repo, "get_injury_snapshots", {})
    stub(context_repo, "get_goalie_snapshots", {})
    stub(report_snapshots, "get_snapshot", lambda: None if stored.check is None else StoredSnapshot(stored.check, GRADED_AT))
    return stored


def _board_picks() -> list[NhlAdoptedPickSchema]:
    return asyncio.run(build_prop_board(DB, DAY, DAY, as_of=NOW)).games[0].adopted_picks


def _game_picks() -> list[NhlAdoptedPickSchema]:
    props = asyncio.run(build_line_only_props(DB, 1, as_of=NOW))
    assert props is not None
    return props.adopted_picks


def _player_picks() -> list[NhlAdoptedPickSchema]:
    props = asyncio.run(build_player_props(DB, 7, DAY, DAY, as_of=NOW))
    assert props is not None and props.markets
    return [line.adopted_pick for market in props.markets for line in market.lines if line.adopted_pick is not None]


def test_board_game_and_player_pages_agree_on_the_picks(store: Store) -> None:
    store.lines = [
        _line(1, "0.5"), _line(2, "1.5"), _line(3, "0.5", "standard"), _line(4, "2.5", "demon"),
        _line(5, "0.5", player_id=8, player_name="Player B"),
    ]
    board = _board_picks()

    assert sorted(pick.provider_prop_id for pick in board) == ["p1", "p5"]
    assert _game_picks() == board
    assert _player_picks() == [pick for pick in board if pick.provider_prop_id == "p1"]


def test_the_player_page_marks_only_the_adopted_rung(store: Store) -> None:
    store.lines = [_line(1, "0.5"), _line(2, "1.5"), _line(3, "1.5", "standard")]
    props = asyncio.run(build_player_props(DB, 7, DAY, DAY, as_of=NOW))
    assert props is not None

    [market] = props.markets
    assert [(line.line, line.odds_type, line.adopted_pick is not None) for line in market.lines] == [
        (0.5, "goblin", True), (1.5, "standard", False), (1.5, "goblin", False),
    ]
    pick = market.lines[0].adopted_pick
    assert pick is not None and pick.probability == market.lines[0].p_over


def _no_picks(store: Store) -> None:
    assert (_game_picks(), _player_picks()) == ([], [])


def test_a_withdrawn_best_rung_leaves_no_weaker_pick(store: Store) -> None:
    store.lines = [_line(1, "0.5", fetched_at=OLDER), _line(2, "1.5")]
    _no_picks(store)


def test_a_player_missing_from_the_newest_pull_has_no_pick(store: Store) -> None:
    # Every row the player page loads is from the same older pull.
    store.lines = [_line(1, "0.5", fetched_at=OLDER), _line(5, "0.5", player_id=8, player_name="Player B")]

    assert [pick.provider_prop_id for pick in _game_picks()] == ["p5"]
    assert _player_picks() == []


def test_a_reissued_rung_carries_the_pick_on_the_id_on_offer(store: Store) -> None:
    store.lines = [_line(1, "0.5", fetched_at=OLDER), _line(2, "0.5")]

    assert [pick.provider_prop_id for pick in _game_picks()] == ["p2"]
    props = asyncio.run(build_player_props(DB, 7, DAY, DAY, as_of=NOW))
    assert props is not None
    assert [(line.fetched_at, line.adopted_pick is not None) for line in props.markets[0].lines] == [(OLDER, False), (FETCH, True)]


def test_a_player_line_from_another_game_is_never_a_pick(store: Store) -> None:
    store.lines = [_line(1, "0.5"), _line(2, "0.5", game_id=2)]

    assert [pick.provider_prop_id for pick in _player_picks()] == ["p1"]


@pytest.mark.parametrize("newest_pull", [None, NOW - dt.timedelta(hours=24)])
def test_no_pull_or_a_day_old_pull_serves_the_lines_without_picks(store: Store, newest_pull: dt.datetime | None) -> None:
    store.newest_pull = newest_pull
    _no_picks(store)


@pytest.mark.parametrize("overrides", [{"status": "postponed"}, {"game_type": "PST", "week": None}])
def test_games_the_check_would_not_grade_have_no_picks(store: Store, overrides: dict[str, object]) -> None:
    store.game = _game(**overrides)
    _no_picks(store)


@pytest.mark.parametrize("start", [NOW, NOW - dt.timedelta(days=300), None])
def test_a_game_that_cannot_have_a_pick_does_not_read_the_check(store: Store, start: dt.datetime | None) -> None:
    store.game = _game(start_utc=start)
    _no_picks(store)

    assert "get_snapshot" not in store.reads


@pytest.mark.parametrize("check", [None, {}, _payload(season=2025)])
def test_a_missing_or_untrusted_check_leaves_both_pages_gray(store: Store, check: JsonObject | None) -> None:
    store.check = check
    _no_picks(store)


@pytest.mark.parametrize(("build", "expected"), [
    (_game_picks, ["get_game", "get_snapshot", "get_newest_prop_pull", "get_line_only_lines", "get_injury_snapshots"]),
    # The game is only known from the lines, so the pull comes first.
    (_player_picks, ["get_newest_prop_pull", "get_player_lines", "get_game", "get_snapshot", "get_injury_snapshots"]),
])
def test_the_pull_is_read_before_the_lines_and_both_before_the_context(store: Store, build: object, expected: list[str]) -> None:
    assert callable(build) and build()

    assert [read for read in store.reads if read in expected] == expected


def test_a_failed_context_read_on_the_game_page_keeps_the_picks(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail(*_: object, **__: object) -> None:
        raise HTTPException(503, "unavailable")

    monkeypatch.setattr(context_repo, "get_injury_snapshots", fail)

    assert [pick.provider_prop_id for pick in _game_picks()] == ["p1"]


def test_both_routes_serve_the_pick_in_camel_case(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz: dt.tzinfo | None = None) -> dt.datetime:
            return NOW

    # The router's own name only: replacing the module's class would change the clock for everything.
    monkeypatch.setattr(nhl_router, "dt", SimpleNamespace(date=dt.date, datetime=Clock, timezone=dt.timezone))
    app = FastAPI()
    app.include_router(nhl_router.router, prefix="/nhl")
    app.dependency_overrides[get_db] = lambda: None
    client = TestClient(app)
    keys = {"providerPropId", "side", "probability", "breakEven", "margin"}

    game = client.get("/nhl/games/1/line-only-props").json()
    assert [set(pick) for pick in game["adoptedPicks"]] == [keys]
    assert "lineId" not in game["lines"][0]
    [line] = client.get(f"/nhl/players/7/props?date={DAY}").json()["markets"][0]["lines"]
    assert set(cast("dict[str, object]", line["adoptedPick"])) == keys
