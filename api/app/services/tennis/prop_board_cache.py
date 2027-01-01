"""The two tennis prop boards, each built at most once a minute and kept as its JSON body."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.props import get_today_match_odds_as_props, get_today_props
from app.schemas.props import PropsResponse
from app.services.serial_build_cache import SerialBuildCache
from app.services.tennis import prop_adoption
from app.services.tennis.prop_enrichment import enrich_props

# Short, because an adopted pick must leave the board soon after its match starts.
CACHE_TTL_SECONDS = 60
FAILURE_TTL_SECONDS = 10
MAX_ENTRIES = 2

_BOARDS: SerialBuildCache[bytes] = SerialBuildCache(CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS, MAX_ENTRIES)


async def build_prizepicks_board(db: AsyncSession) -> PropsResponse:
    now = datetime.now(UTC)
    props = await get_today_props(db, source="prizepicks")
    enriched = await enrich_props(db, props, now=now)
    adopted = await prop_adoption.load_adopted(db)
    return PropsResponse(
        source="prizepicks", count=len(props), props=prop_adoption.apply_adoption(props, enriched, adopted, now),
    )


async def build_dk_board(db: AsyncSession) -> PropsResponse:
    props = await get_today_props(db, source="draftkings")
    props = [*props, *await get_today_match_odds_as_props(db, books=["draftkings"])]
    enriched = await enrich_props(db, props, now=datetime.now(UTC))
    return PropsResponse(source="draftkings", count=len(props), props=enriched)


async def cached_prizepicks_json(db: AsyncSession) -> bytes | None:
    """The PrizePicks board as JSON, or None when its build failed."""
    async def build() -> bytes:
        return (await build_prizepicks_board(db)).model_dump_json(by_alias=True).encode()

    return await _BOARDS.get("prizepicks", build)


async def cached_dk_json(db: AsyncSession) -> bytes | None:
    """The DraftKings board as JSON, or None when its build failed."""
    async def build() -> bytes:
        return (await build_dk_board(db)).model_dump_json(by_alias=True).encode()

    return await _BOARDS.get("draftkings", build)
