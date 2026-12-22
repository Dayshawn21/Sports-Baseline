"""Shared caches for `/nfl/game-notes` and `/nfl/games/{id}/context`.

Both rebuilt on every request: about 1.3 s and 1.0 s on the hosted API, warm or
cold (2026-12-22). An expired copy is served for up to 30 minutes while one
background task rebuilds it, so each build opens its own session rather than
borrowing the request's.
"""
from __future__ import annotations

from datetime import UTC, datetime

from app.db.pool import SessionLocal
from app.schemas.nfl import NflGameContextResponse, NflGameNotesResponse
from app.services.nfl.game_notes import WeekNotes, build_week_notes
from app.services.nfl.matchup_context import build_game_context
from app.services.serial_build_cache import SerialBuildCache

# Matches the web's 5-minute staleTime for NFL data.
CACHE_TTL_SECONDS = 5 * 60
FAILURE_TTL_SECONDS = 10
MAX_STALE_SECONDS = 30 * 60
# The current week and its neighbours.
MAX_WEEKS = 3
# Two full weeks of games, about 2 KB each.
MAX_GAMES = 32


class NflGameNotFound(Exception):
    """No stored NFL game has this id; never cached, so a new game shows at once."""


_NOTES: SerialBuildCache[WeekNotes] = SerialBuildCache(
    CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS, MAX_WEEKS, max_stale_seconds=MAX_STALE_SECONDS,
)
_CONTEXTS: SerialBuildCache[NflGameContextResponse] = SerialBuildCache(
    CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS, MAX_GAMES,
    reraise=(NflGameNotFound,), max_stale_seconds=MAX_STALE_SECONDS,
)


def without_closed_prices(notes: WeekNotes, now: datetime) -> NflGameNotesResponse:
    """A copy cached before kickoff still holds a best price that has since closed."""
    games = [
        game.model_copy(update={"best_line": None})
        if (start := notes.kickoffs.get(game.game_id)) is not None and start <= now else game
        for game in notes.response.games
    ]
    return notes.response.model_copy(update={"games": games})


async def cached_game_notes(season: int, week: int) -> NflGameNotesResponse | None:
    """The week's notes, or None when their build failed."""
    async def build() -> WeekNotes:
        async with SessionLocal() as session:
            return await build_week_notes(session, season, week)

    notes = await _NOTES.get((season, week), build)
    return None if notes is None else without_closed_prices(notes, datetime.now(UTC))


async def cached_game_context(game_id: int) -> NflGameContextResponse | None:
    """The game's context, or None when its build failed. Raises NflGameNotFound."""
    async def build() -> NflGameContextResponse:
        async with SessionLocal() as session:
            context = await build_game_context(session, game_id)
        if context is None:
            raise NflGameNotFound(game_id)
        return context

    return await _CONTEXTS.get(game_id, build)
