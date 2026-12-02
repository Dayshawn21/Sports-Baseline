"""One stored soccer date across the five leagues, shared by the slate and the match page."""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import cast

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.production_settings import is_production
from app.core.slate_dates import adjacent_dates, slate_date
from app.core.soccer_market import three_way_prices
from app.core.soccer_records import SoccerRecord, SoccerResult, team_records
from app.repositories import soccer_slate
from app.schemas.soccer import SoccerSlateGameSchema, SoccerSlateResponse
from app.services.serial_build_cache import SerialBuildCache

# Matches the web's 5-minute staleTime for slate data.
CACHE_TTL_SECONDS = 5 * 60
FAILURE_TTL_SECONDS = 10
MAX_ENTRIES = 5

_SLATES: SerialBuildCache[SoccerSlateResponse] = SerialBuildCache(
    CACHE_TTL_SECONDS, FAILURE_TTL_SECONDS, MAX_ENTRIES, reraise=(HTTPException,),
)


def prices_shown(api_env: str, prices_public: bool) -> bool:
    """pinnodds' terms (23a): production shows prices only once the owner has their written OK."""
    return prices_public or not is_production(api_env)


def _market(row: Mapping[str, object] | None) -> dict[str, object] | None:
    if row is None:
        return None
    return {**asdict(three_way_prices(row)), "book": row["book"], "fetched_at": row["fetched_at"]}


def records_by_game(
    games: Sequence[Mapping[str, object]], results: Sequence[SoccerResult],
) -> dict[int, dict[str, SoccerRecord]]:
    """Each match's records going into its own date, in its own competition and season."""
    by_key: dict[tuple[int, str, dt.date], dict[str, SoccerRecord]] = {}
    by_game: dict[int, dict[str, SoccerRecord]] = {}
    for game in games:
        key = (int(str(game["season"])), str(game["competition"]), cast(dt.date, game["game_date"]))
        if key not in by_key:
            by_key[key] = team_records(results, *key)
        by_game[int(str(game["game_id"]))] = by_key[key]
    return by_game


def slate_games(
    games: Sequence[Mapping[str, object]], market_rows: Sequence[Mapping[str, object]],
    records: Mapping[int, Mapping[str, SoccerRecord]],
) -> list[SoccerSlateGameSchema]:
    latest = {int(str(row["game_id"])): row for row in market_rows}
    assembled = []
    for game in games:
        game_id = int(str(game["game_id"]))
        game_records = records.get(game_id, {})
        assembled.append(SoccerSlateGameSchema.model_validate({
            **game,
            "home_record": asdict(game_records.get(str(game["home_team"]), SoccerRecord())),
            "away_record": asdict(game_records.get(str(game["away_team"]), SoccerRecord())),
            "market": _market(latest.get(game_id)),
        }))
    return assembled


async def assemble_games(db: AsyncSession, games: Sequence[Mapping[str, object]]) -> list[SoccerSlateGameSchema]:
    if not games:
        return []
    game_ids = [int(str(game["game_id"])) for game in games]
    results = await soccer_slate.get_final_results(db, sorted({int(str(game["season"])) for game in games}))
    return slate_games(games, await soccer_slate.get_latest_three_way(db, game_ids), records_by_game(games, results))


async def build_slate(db: AsyncSession, requested: dt.date | None, today: dt.date) -> SoccerSlateResponse:
    dates = await soccer_slate.get_game_dates(db)
    selected = slate_date(requested, today, dates)
    previous_date, next_date = adjacent_dates(selected, dates)
    return SoccerSlateResponse(
        date=selected, previous_date=previous_date, next_date=next_date, prices_shown=True,
        games=await assemble_games(db, await soccer_slate.get_games_on(db, selected)),
    )


def without_prices(slate: SoccerSlateResponse) -> SoccerSlateResponse:
    games = [game.model_copy(update={"market": None}) for game in slate.games]
    return slate.model_copy(update={"prices_shown": False, "games": games})


async def cached_slate(
    db: AsyncSession, requested: dt.date | None, today: dt.date, *, show_prices: bool,
) -> SoccerSlateResponse:
    """The gate is applied after the cache, so one cached build serves both answers."""

    async def build() -> SoccerSlateResponse:
        return await build_slate(db, requested, today)

    slate = await _SLATES.get((requested, today), build)
    if slate is None:
        raise HTTPException(status_code=503, detail="The soccer slate is unavailable; try again shortly")
    return slate if show_prices else without_prices(slate)
