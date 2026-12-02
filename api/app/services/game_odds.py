"""What a sport supplies to the shared game-odds runners (`app/ingest/game_odds_io.py`, `game_odds_the_odds_api.py`)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_odds import GameMarket


class OddsApiIoSource(Protocol):
    """One sport's Odds-API.io game odds: where to look, how to match, how to parse."""

    sport: str
    io_sport: str
    league_slug: str
    bookmakers: Mapping[str, str]
    game_types: tuple[str, ...]
    allowed_books: tuple[str, ...] | None

    async def load_games(self, db: AsyncSession, days_ahead: int) -> list[dict[str, object]]: ...

    def match(self, event: Mapping[str, object], games: Sequence[Mapping[str, object]]) -> tuple[int, bool] | None: ...

    def team_code(self, name: object) -> str | None: ...

    def parse(self, markets: Sequence[object], homes_agree: bool) -> list[GameMarket]: ...


class TheOddsApiSource(Protocol):
    """One sport's The Odds API game odds; every sport shares The Odds API's market parser."""

    sport: str
    sport_key: str
    game_types: tuple[str, ...]

    async def load_games(self, db: AsyncSession, days_ahead: int) -> list[dict[str, object]]: ...

    def match(self, event: Mapping[str, object], games: Sequence[Mapping[str, object]]) -> tuple[int, bool] | None: ...
