"""NHL's side of the shared Odds-API.io game-odds runner (45d)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_odds import GameMarket
from app.core.nhl_odds import NHL_ODDS_BOOKS, match_nhl_game, parse_nhl_game_markets, provider_team_code
from app.repositories import nhl


class NhlOddsSource:
    sport = "nhl"
    io_sport = "ice-hockey"
    league_slug = "usa-nhl"
    bookmakers = {"DraftKings": "draftkings", "FanDuel": "fanduel"}
    game_types = ("REG", "PST")
    allowed_books = NHL_ODDS_BOOKS

    async def load_games(self, db: AsyncSession, days_ahead: int) -> list[dict[str, object]]:
        return await nhl.get_upcoming_games(db, days_ahead)

    def match(self, event: Mapping[str, object], games: Sequence[Mapping[str, object]]) -> tuple[int, bool] | None:
        return match_nhl_game(event, games)

    def team_code(self, name: object) -> str | None:
        return provider_team_code(name)

    def parse(self, markets: Sequence[object], homes_agree: bool) -> list[GameMarket]:
        return parse_nhl_game_markets(markets, homes_agree)
