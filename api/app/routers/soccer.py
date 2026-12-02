from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.pool import get_db
from app.schemas.soccer import SoccerMatchDetailResponse, SoccerSlateResponse
from app.services.soccer.match_detail import build_match_detail
from app.services.soccer.slate import cached_slate, prices_shown

router = APIRouter()
EASTERN = ZoneInfo("America/New_York")


@router.get("/slate", response_model=SoccerSlateResponse)
async def get_slate(date: dt.date | None = None, db: AsyncSession = Depends(get_db)) -> SoccerSlateResponse:
    today = dt.datetime.now(dt.timezone.utc).astimezone(EASTERN).date()
    show = prices_shown(settings.api_env, settings.soccer_prices_public)
    return await cached_slate(db, date, today, show_prices=show)


@router.get("/matches/{game_id}", response_model=SoccerMatchDetailResponse)
async def get_match(game_id: int, db: AsyncSession = Depends(get_db)) -> SoccerMatchDetailResponse:
    show = prices_shown(settings.api_env, settings.soccer_prices_public)
    detail = await build_match_detail(db, game_id, show_prices=show)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Soccer match {game_id} not found")
    return detail
