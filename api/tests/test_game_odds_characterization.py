"""Characterization of the four team-sport game-odds ingests (shared game-odds fix, Step 1).

Pins every stored column, the returned counts and each request's scope for
fixed inputs, so moving the ingests onto shared runners can change only what
the spec's table of named changes lists. Only seams that survive that move are
patched: the httpx transport, the session factory, the repositories' game
loaders and odds writers, and the API keys. Game times are in 2030 (future) or
2020 (started), so nothing depends on the clock.

Regenerate the golden file on purpose only:
    GAME_ODDS_GOLDEN_UPDATE=1 python -m pytest tests/test_game_odds_characterization.py
"""
from __future__ import annotations

import asyncio
import copy
import json
import logging
import os
import traceback
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.config import settings
from app.repositories import nba as nba_repo
from app.repositories import nfl as nfl_repo
from app.repositories import nhl as nhl_repo
from app.repositories import sport_game_odds

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = FIXTURES / "game_odds_characterization.json"
SECRET = "SECRET-KEY-123"
URL_LOGGERS = ("httpx", "httpcore", "urllib3")

# Every module that imports `SessionLocal` for a game-odds run; Steps 3 and 4 add the runners.
SESSION_MODULES = (
    "app.ingest.nfl_odds", "app.ingest.nba_odds", "app.ingest.nfl_odds_io", "app.ingest.nhl_odds_io",
    "app.ingest.game_odds_io", "app.ingest.game_odds_the_odds_api",
)

THE_ODDS_API = json.loads((FIXTURES / "the_odds_api_game_events.json").read_text(encoding="utf-8"))


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def _io_event(name: str, event_id: int, when: str, **changes: object) -> dict[str, object]:
    event = copy.deepcopy(json.loads((FIXTURES / name).read_text(encoding="utf-8")))
    event.pop("fixture_note", None)
    return {**event, "id": event_id, "date": when, **changes}


NFL_GAMES = [
    {"game_id": 11, "game_date": date(2030, 10, 6), "start_utc": _at("2030-10-06T17:00:00"), "home_team": "DAL", "away_team": "CHI"},
    {"game_id": 12, "game_date": date(2030, 10, 6), "start_utc": _at("2030-10-07T00:20:00"), "home_team": "DET", "away_team": "GB"},
    {"game_id": 13, "game_date": date(2020, 10, 4), "start_utc": _at("2020-10-04T17:00:00"), "home_team": "MIA", "away_team": "BUF"},
]
NBA_GAMES = [
    {"game_id": 21, "start_utc": _at("2030-10-20T23:10:00"), "home_team": "DET", "away_team": "BOS"},
    {"game_id": 22, "start_utc": _at("2030-10-21T02:00:00"), "home_team": "LAL", "away_team": "GS"},
    {"game_id": 23, "start_utc": _at("2020-10-20T23:40:00"), "home_team": "MIA", "away_team": "ORL"},
]
NFL_IO_GAMES = [
    {"game_id": 31, "game_date": date(2030, 10, 8), "start_utc": _at("2030-10-09T00:15:00"), "home_team": "DAL", "away_team": "TB"},
    {"game_id": 32, "game_date": date(2020, 10, 8), "start_utc": _at("2020-10-09T00:15:00"), "home_team": "DAL", "away_team": "TB"},
]
NFL_IO_EVENTS = [
    _io_event("odds_api_io_nfl_event.json", 71515872, "2030-10-09T00:15:00Z"),
    _io_event("odds_api_io_nfl_event.json", 71515873, "2020-10-09T00:15:00Z"),
    _io_event("odds_api_io_nfl_event.json", 71515874, "2030-10-09T00:15:00Z", home="Miami Dolphins"),
]
NHL_GAMES = [
    {"game_id": 41, "start_utc": _at("2030-10-24T00:00:00"), "home_team": "MTL", "away_team": "CHI"},
    {"game_id": 42, "start_utc": _at("2020-10-24T00:00:00"), "home_team": "MTL", "away_team": "CHI"},
]
NHL_EVENTS = [
    _io_event("odds_api_io_nhl_event.json", 1001, "2030-10-24T00:00:00Z"),
    _io_event("odds_api_io_nhl_event.json", 1002, "2020-10-24T00:00:00Z"),
]


class _Session:
    async def __aenter__(self) -> _Session:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def commit(self) -> None:
        return None


class Provider:
    """A fake provider host: routes by path, records each request's scope without the key."""

    def __init__(self, routes: Mapping[str, Callable[[httpx.Request], httpx.Response]], fail_path: str | None = None) -> None:
        self.routes = routes
        self.fail_path = fail_path
        self.requests: list[dict[str, object]] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        params = {key: value for key, value in sorted(request.url.params.items()) if key != "apiKey"}
        self.requests.append({"path": request.url.path, "params": params})
        if self.fail_path is not None and request.url.path.endswith(self.fail_path):
            return httpx.Response(500, json={"message": "upstream error"})
        for suffix, route in self.routes.items():
            if request.url.path.endswith(suffix):
                return route(request)
        return httpx.Response(404)


def _the_odds_api_routes(events: list[dict[str, object]]) -> dict[str, Callable[[httpx.Request], httpx.Response]]:
    return {
        "/sports": lambda _: httpx.Response(200, json=[], headers={"x-requests-remaining": "480"}),
        "/odds/": lambda _: httpx.Response(200, json=events, headers={"x-requests-remaining": "477"}),
    }


def _odds_api_io_routes(events: list[dict[str, object]]) -> dict[str, Callable[[httpx.Request], httpx.Response]]:
    def multi(request: httpx.Request) -> httpx.Response:
        wanted = {int(value) for value in request.url.params["eventIds"].split(",")}
        return httpx.Response(200, json=[event for event in events if event["id"] in wanted], headers={"x-ratelimit-remaining": "98"})

    summaries = [{key: value for key, value in event.items() if key != "bookmakers"} for event in events]
    return {
        "/events": lambda _: httpx.Response(200, json=summaries, headers={"x-ratelimit-remaining": "99"}),
        "/odds/multi": multi,
    }


def _row(sport: str, provider: str, game_id: int, book: str, market: object, raw: object) -> dict[str, object]:
    fields = ("market", "line", "first_side", "second_side", "first_odds", "second_odds", "first_market_prob", "second_market_prob")
    return {"sport": sport, "provider": provider, "game_id": game_id, "book": book,
            **{name: getattr(market, name) for name in fields}, "raw_json": raw}


def _record_writes(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    """Patch the game-odds writer to record a sport-neutral row; the one write seam later steps re-point."""
    rows: list[dict[str, object]] = []

    async def write(_db, sport, game_id, provider, book, market, *, game_types, event_id=None, books=None):
        raw = market.raw_market if event_id is None else {**market.raw_market, "event_id": event_id}
        rows.append(_row(sport, provider, game_id, book, market, raw))
        return len(rows)

    monkeypatch.setattr(sport_game_odds, "insert_snapshot", write)
    return rows


def _patch_world(monkeypatch: pytest.MonkeyPatch, provider: Provider, loaders: Mapping[str, list[dict[str, object]]]) -> list[dict[str, object]]:
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda *args, **kwargs: original(*args, transport=httpx.MockTransport(provider.handle), **kwargs))
    for module in SESSION_MODULES:
        monkeypatch.setattr(f"{module}.SessionLocal", _Session, raising=False)
    for repo, name in ((nfl_repo, "get_upcoming_games"), (nba_repo, "get_upcoming_odds_games"), (nhl_repo, "get_upcoming_games")):
        games = loaders.get(f"{repo.__name__.rsplit('.', 1)[1]}.{name}", [])

        async def load(*_args: object, _games: list[dict[str, object]] = games, **_kwargs: object) -> list[dict[str, object]]:
            return copy.deepcopy(_games)
        monkeypatch.setattr(repo, name, load)
    monkeypatch.setattr(settings, "the_odds_api_key", SECRET)
    monkeypatch.setattr(settings, "odds_api_key", SECRET)
    return _record_writes(monkeypatch)


def _run_nfl(pinnacle: bool) -> Callable[[], Any]:
    from app.ingest import nfl_odds
    return lambda: nfl_odds.run(days_ahead=14, pinnacle=pinnacle)


def _run_nba() -> Any:
    from app.ingest import nba_odds
    return nba_odds.run(days_ahead=2)


def _run_nfl_io() -> Any:
    from app.ingest import nfl_odds_io
    return nfl_odds_io.run()


def _run_nhl() -> Any:
    from app.ingest import nhl_odds_io
    return nhl_odds_io.run()


SCENARIOS: dict[str, tuple[Callable[[], Any], Callable[[], dict], dict[str, list[dict[str, object]]], str]] = {
    "nfl_the_odds_api_us": (_run_nfl(False), lambda: _the_odds_api_routes(THE_ODDS_API["nfl"]), {"nfl.get_upcoming_games": NFL_GAMES}, "/odds/"),
    "nfl_the_odds_api_pinnacle": (_run_nfl(True), lambda: _the_odds_api_routes(THE_ODDS_API["nfl"]), {"nfl.get_upcoming_games": NFL_GAMES}, "/odds/"),
    "nba_the_odds_api_us": (_run_nba, lambda: _the_odds_api_routes(THE_ODDS_API["nba"]), {"nba.get_upcoming_odds_games": NBA_GAMES}, "/odds/"),
    "nfl_odds_api_io": (_run_nfl_io, lambda: _odds_api_io_routes(NFL_IO_EVENTS), {"nfl.get_upcoming_games": NFL_IO_GAMES}, "/odds/multi"),
    "nhl_odds_api_io": (_run_nhl, lambda: _odds_api_io_routes(NHL_EVENTS), {"nhl.get_upcoming_games": NHL_GAMES}, "/odds/multi"),
}


def _capture(monkeypatch: pytest.MonkeyPatch, name: str) -> dict[str, object]:
    run, routes, loaders, _ = SCENARIOS[name]
    provider = Provider(routes())
    rows = _patch_world(monkeypatch, provider, loaders)
    counts = asyncio.run(run())
    return json.loads(json.dumps({"rows": rows, "counts": dict(counts), "requests": provider.requests}, default=str))


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_rows_counts_and_requests_match_the_golden_record(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    captured = _capture(monkeypatch, name)
    golden = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}
    if os.environ.get("GAME_ODDS_GOLDEN_UPDATE") == "1":
        golden[name] = captured
        GOLDEN.write_text(json.dumps(golden, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert captured == golden[name]


def test_every_scenario_writes_rows() -> None:
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert set(golden) == set(SCENARIOS)
    assert all(golden[name]["rows"] for name in SCENARIOS)


@pytest.mark.parametrize("name", ["nfl_the_odds_api_us", "nba_the_odds_api_us", "nfl_odds_api_io", "nhl_odds_api_io"])
def test_a_failed_odds_request_never_exposes_the_key(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, name: str) -> None:
    run, routes, loaders, fail_path = SCENARIOS[name]
    _patch_world(monkeypatch, Provider(routes(), fail_path=fail_path), loaders)
    caplog.set_level(logging.DEBUG)
    error_text = ""
    try:
        asyncio.run(run())
    except Exception as exc:  # the assertion is about what the failure exposes, not whether it raises
        error_text = "".join(traceback.format_exception(exc))
    logged = "\n".join(record.getMessage() for record in caplog.records if not record.name.startswith(URL_LOGGERS))
    assert SECRET not in logged
    assert SECRET not in error_text
