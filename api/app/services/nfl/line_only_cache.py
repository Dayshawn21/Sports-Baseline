"""The week's NFL line-only board, each week built at most once a minute and kept as its JSON body."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.nfl.line_only_props import build_week_line_only_props
from app.services.serial_build_cache import SerialBuildCache

CACHE_TTL_SECONDS = 60
FAILURE_TTL_SECONDS = 10
MAX_ENTRIES = 3

_BOARDS: SerialBuildCache[bytes] = SerialBuildCache(CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS, MAX_ENTRIES)


async def cached_week_line_only_json(db: AsyncSession, season: int, week: int) -> bytes | None:
    """The board as JSON, or None when its build failed."""
    async def build() -> bytes:
        return (await build_week_line_only_props(db, season, week)).model_dump_json(by_alias=True).encode()

    return await _BOARDS.get((season, week), build)
