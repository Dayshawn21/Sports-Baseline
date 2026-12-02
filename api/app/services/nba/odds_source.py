"""NBA's side of the shared The Odds API game-odds runner (20d)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nba_odds import match_nba_game
from app.repositories import nba


class NbaOddsSource:
    sport = "nba"
    sport_key = "basketball_nba"
    game_types = ("REG", "PIN", "PST")

    async def load_games(self, db: AsyncSession, days_ahead: int) -> list[dict[str, object]]:
        return await nba.get_upcoming_odds_games(db, days_ahead)

    def match(self, event: Mapping[str, object], games: Sequence[Mapping[str, object]]) -> tuple[int, bool] | None:
        return match_nba_game(event, games)
