"""Soccer slate and match-page contracts (23d): stored Pinnacle prices, no model."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class _CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class SoccerThreeWaySchema(_CamelModel):
    home_odds: int
    draw_odds: int
    away_odds: int
    home_probability: float = Field(ge=0, le=1)
    draw_probability: float = Field(ge=0, le=1)
    away_probability: float = Field(ge=0, le=1)


class SoccerMarketSchema(SoccerThreeWaySchema):
    book: Literal["pinnacle"]
    fetched_at: AwareDatetime


class SoccerPriceStepSchema(SoccerThreeWaySchema):
    fetched_at: AwareDatetime


class SoccerRecordSchema(_CamelModel):
    """W-D-L in the match's own competition and season."""

    wins: int
    draws: int
    losses: int


class SoccerSlateGameSchema(_CamelModel):
    game_id: int
    competition: str
    season: int
    week: int | None
    game_date: dt.date
    start_utc: AwareDatetime | None
    status: str
    home_team: str
    home_team_name: str
    away_team: str
    away_team_name: str
    home_score: int | None
    away_score: int | None
    home_record: SoccerRecordSchema
    away_record: SoccerRecordSchema
    market: SoccerMarketSchema | None


class SoccerSlateResponse(_CamelModel):
    date: dt.date
    previous_date: dt.date | None
    next_date: dt.date | None
    prices_shown: bool
    games: list[SoccerSlateGameSchema]


class SoccerMatchDetailResponse(SoccerSlateGameSchema):
    prices_shown: bool
    price_history: list[SoccerPriceStepSchema] = Field(default_factory=list)
