"""The two tennis prop boards, each built at most once a minute and kept as its JSON body."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.props import get_today_match_odds_as_props, get_today_props
from app.schemas.props import PropLine, PropsResponse
from app.services.serial_build_cache import SerialBuildCache
from app.services.tennis import prop_adoption
from app.services.tennis.prop_enrichment import enrich_props

CACHE_TTL_SECONDS = 60
FAILURE_TTL_SECONDS = 10
MAX_ENTRIES = 2


@dataclass(frozen=True)
class CachedBoard:
    board: PropsResponse
    body: bytes
    first_pick_start: datetime | None


_BOARDS: SerialBuildCache[CachedBoard] = SerialBuildCache(CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS, MAX_ENTRIES)


async def build_prizepicks_board(db: AsyncSession, now: datetime) -> PropsResponse:
    props = await get_today_props(db, source="prizepicks")
    enriched = await enrich_props(db, props, now=now)
    adopted = await prop_adoption.load_adopted(db)
    return PropsResponse(
        source="prizepicks", count=len(props), props=prop_adoption.apply_adoption(props, enriched, adopted, now),
    )


async def build_dk_board(db: AsyncSession, now: datetime) -> PropsResponse:
    props = await get_today_props(db, source="draftkings")
    props = [*props, *await get_today_match_odds_as_props(db, books=["draftkings"])]
    enriched = await enrich_props(db, props, now=now)
    return PropsResponse(source="draftkings", count=len(props), props=enriched)


def _json(board: PropsResponse) -> bytes:
    return board.model_dump_json(by_alias=True).encode()


def _without_started_pick(line: PropLine, now: datetime) -> PropLine:
    started = line.start_time is None or line.start_time <= now
    return line.model_copy(update={"adopted_pick": None}) if line.adopted_pick and started else line


async def _cached_json(source: str, now: datetime, build_board: Callable[[], Awaitable[PropsResponse]]) -> bytes | None:
    async def build() -> CachedBoard:
        board = await build_board()
        starts = [line.start_time for line in board.props if line.adopted_pick and line.start_time]
        return CachedBoard(board, _json(board), min(starts, default=None))

    cached = await _BOARDS.get(source, build)
    if cached is None:
        return None
    if cached.first_pick_start is None or now < cached.first_pick_start:
        return cached.body
    lines = [_without_started_pick(line, now) for line in cached.board.props]
    return _json(cached.board.model_copy(update={"props": lines}))


async def cached_prizepicks_json(db: AsyncSession, now: datetime) -> bytes | None:
    """The PrizePicks board as JSON, or None when its build failed.

    A pick leaves the cached board when its match starts, not when the entry expires.
    """
    return await _cached_json("prizepicks", now, lambda: build_prizepicks_board(db, now))


async def cached_dk_json(db: AsyncSession, now: datetime) -> bytes | None:
    """The DraftKings board as JSON, or None when its build failed."""
    return await _cached_json("draftkings", now, lambda: build_dk_board(db, now))
