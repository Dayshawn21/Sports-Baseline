"""The NFL notes and context caches: one build per window, an expired copy served
while it rebuilds, no price past kickoff, and an unknown game never cached."""
import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import nfl as nfl_router
from app.schemas.nfl import NflBestLineSchema, NflGameNotesResponse
from app.services.nfl import game_notes_cache as cache
from app.services.nfl.game_notes import WeekNotes, game_notes
from tests.helpers.nfl_game_notes_cache import Clock, install_caches

KICKOFF = datetime(2026, 12, 25, 18, tzinfo=UTC)
GAME = {"away_team_id": 1, "away_team": "A", "away_rest": 7, "home_team_id": 2, "home_team": "B", "home_rest": 7,
        "away_score": None, "home_score": None}


def _notes(kickoffs: dict[int, datetime | None]) -> WeekNotes:
    price = NflBestLineSchema(max_age_hours=36, markets=[])
    games = [game_notes(game_id, GAME, [], [], [], {}, {}, best_line=price) for game_id in (1, 2)]
    return WeekNotes(NflGameNotesResponse(season=2026, week=16, games=games), kickoffs)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    @asynccontextmanager
    async def session():
        yield object()

    monkeypatch.setattr(cache, "SessionLocal", session)
    return install_caches(monkeypatch)


@pytest.fixture
def builds(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> list[int]:
    """Weeks built; week 99 fails."""
    weeks: list[int] = []

    async def build(_db, _season, week):
        weeks.append(week)
        if week == 99:
            raise RuntimeError("build failed")
        return _notes({})

    monkeypatch.setattr(cache, "build_week_notes", build)
    return weeks


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(nfl_router.router, prefix="/nfl")
    return TestClient(app)


def test_a_started_game_loses_its_cached_price_and_the_cache_keeps_it():
    notes = _notes({1: KICKOFF, 2: KICKOFF + timedelta(hours=3)})

    before = cache.without_closed_prices(notes, KICKOFF - timedelta(seconds=1))
    at_kickoff = cache.without_closed_prices(notes, KICKOFF)

    assert [game.best_line is None for game in before.games] == [False, False]
    assert [game.best_line is None for game in at_kickoff.games] == [True, False]
    assert notes.response.games[0].best_line is not None


def test_a_game_without_a_known_kickoff_keeps_its_price():
    served = cache.without_closed_prices(_notes({1: None}), KICKOFF)

    assert all(game.best_line is not None for game in served.games)


def test_requests_in_the_window_share_one_build(builds):
    async def burst():
        return await asyncio.gather(*(cache.cached_game_notes(2026, 16) for _ in range(5)))

    assert all(notes is not None for notes in asyncio.run(burst()))
    assert builds == [16]


def test_an_expired_copy_is_served_while_one_rebuild_runs(builds, clock):
    async def scenario():
        await cache.cached_game_notes(2026, 16)
        clock.now = cache.CACHE_TTL_SECONDS + 1
        assert await cache.cached_game_notes(2026, 16) is not None
        assert builds == [16]
        await asyncio.sleep(0.01)
        assert builds == [16, 16]

    asyncio.run(scenario())


def test_a_failed_notes_build_is_a_503(builds):
    assert _client().get("/nfl/game-notes?season=2026&week=99").status_code == 503


def test_an_unknown_game_is_a_404_and_is_looked_up_again(monkeypatch, clock):
    lookups: list[int] = []

    async def missing(_db, game_id):
        lookups.append(game_id)

    monkeypatch.setattr(cache, "build_game_context", missing)
    api = _client()

    assert [api.get("/nfl/games/7/context").status_code for _ in range(2)] == [404, 404]
    assert lookups == [7, 7]


def test_a_failed_context_build_is_a_503(monkeypatch, clock):
    async def broken(_db, _game_id):
        raise RuntimeError("build failed")

    monkeypatch.setattr(cache, "build_game_context", broken)

    assert _client().get("/nfl/games/7/context").status_code == 503
