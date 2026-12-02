from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.soccer_market import price_history_steps
from app.repositories import soccer_slate
from app.schemas.soccer import SoccerMatchDetailResponse, SoccerSlateGameSchema
from app.services.soccer.slate import assemble_games


def match_detail(
    game: SoccerSlateGameSchema, history_rows: Sequence[Mapping[str, object]], *, show_prices: bool,
) -> SoccerMatchDetailResponse:
    if not show_prices:
        return SoccerMatchDetailResponse.model_validate({
            **game.model_dump(), "market": None, "prices_shown": False, "price_history": [],
        })
    steps = [{**asdict(step.prices), "fetched_at": step.fetched_at} for step in price_history_steps(history_rows)]
    return SoccerMatchDetailResponse.model_validate({**game.model_dump(), "prices_shown": True, "price_history": steps})


async def build_match_detail(db: AsyncSession, game_id: int, *, show_prices: bool) -> SoccerMatchDetailResponse | None:
    game = await soccer_slate.get_game(db, game_id)
    if game is None:
        return None
    (assembled,) = await assemble_games(db, [game])
    history = await soccer_slate.get_three_way_history(db, game_id) if show_prices else []
    return match_detail(assembled, history, show_prices=show_prices)
