"""The tennis prop lines by source, each built at most once a minute and kept as JSON.

The prop board page reads the PrizePicks build too, with the matches its lines name.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tennis_format import display_tour, infer_best_of
from app.repositories.props import get_board_matches, get_today_match_odds_as_props, get_today_props
from app.schemas.props import PropLine, PropsResponse, TennisBoardMatch, TennisPropBoardResponse
from app.services.serial_build_cache import SerialBuildCache
from app.services.tennis import prop_adoption
from app.services.tennis.prop_enrichment import enrich_props

CACHE_TTL_SECONDS = 60
FAILURE_TTL_SECONDS = 10
MAX_ENTRIES = 1


@dataclass(frozen=True)
class CachedBoard:
    board: PropsResponse
    matches: list[TennisBoardMatch]
    body: bytes
    page_body: bytes
    first_pick_start: datetime | None


_BOARDS: SerialBuildCache[CachedBoard] = SerialBuildCache(CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS, MAX_ENTRIES)
_DK: SerialBuildCache[bytes] = SerialBuildCache(CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS, MAX_ENTRIES)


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


async def board_matches(db: AsyncSession, match_ids: set[int]) -> list[TennisBoardMatch]:
    return [
        TennisBoardMatch(
            match_id=m.match_id, p1_id=m.p1_id, p1_name=m.p1_name, p2_id=m.p2_id, p2_name=m.p2_name,
            tour=m.tour, tour_label=display_tour(m.tour, m.p1_tour, m.p2_tour), tournament=m.tournament,
            surface=m.surface, best_of=infer_best_of(m.tour, m.tournament, m.round, m.best_of), start_utc=m.start_utc,
        )
        for m in await get_board_matches(db, sorted(match_ids))
    ]


def _json(board: PropsResponse | TennisPropBoardResponse) -> bytes:
    return board.model_dump_json(by_alias=True).encode()


def _without_started_pick(line: PropLine, now: datetime) -> PropLine:
    started = line.start_time is None or line.start_time <= now
    return line.model_copy(update={"adopted_pick": None}) if line.adopted_pick and started else line


async def _prizepicks(db: AsyncSession, now: datetime) -> CachedBoard | None:
    async def build() -> CachedBoard:
        board = await build_prizepicks_board(db, now)
        matches = await board_matches(db, {line.match_id for line in board.props if line.match_id is not None})
        starts = [line.start_time for line in board.props if line.adopted_pick and line.start_time]
        page = TennisPropBoardResponse(props=board.props, matches=matches)
        return CachedBoard(board, matches, _json(board), _json(page), min(starts, default=None))

    return await _BOARDS.get("prizepicks", build)


def _lines_after_a_start(cached: CachedBoard, now: datetime) -> list[PropLine] | None:
    """The lines without picks whose match has started, or None while every pick still stands.

    A pick leaves the cached board when its match starts, not when the entry expires.
    """
    if cached.first_pick_start is None or now < cached.first_pick_start:
        return None
    return [_without_started_pick(line, now) for line in cached.board.props]


async def cached_prizepicks_json(db: AsyncSession, now: datetime) -> bytes | None:
    """The PrizePicks lines as JSON, or None when the build failed."""
    cached = await _prizepicks(db, now)
    if cached is None:
        return None
    lines = _lines_after_a_start(cached, now)
    return cached.body if lines is None else _json(cached.board.model_copy(update={"props": lines}))


async def cached_prop_board_json(db: AsyncSession, now: datetime) -> bytes | None:
    """The prop board page as JSON, from the same build as the PrizePicks lines; None when it failed."""
    cached = await _prizepicks(db, now)
    if cached is None:
        return None
    lines = _lines_after_a_start(cached, now)
    return cached.page_body if lines is None else _json(TennisPropBoardResponse(props=lines, matches=cached.matches))


async def cached_dk_json(db: AsyncSession, now: datetime) -> bytes | None:
    """The DraftKings lines as JSON, or None when the build failed. None of them can carry a pick."""
    return await _DK.get("draftkings", lambda: _dk_json(db, now))


async def _dk_json(db: AsyncSession, now: datetime) -> bytes:
    return _json(await build_dk_board(db, now))
