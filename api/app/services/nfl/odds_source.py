"""NFL's side of the shared game-odds runners: Odds-API.io (36a) and The Odds API (19f)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_odds import GameMarket
from app.core.nfl_odds import match_scheduled_game, provider_team_code
from app.core.nfl_odds_io import parse_io_game_markets
from app.repositories import nfl

# The upcoming-game reads serve regular-season games only, so odds are written for no other type.
GAME_TYPES = ("REG",)


class NflOddsIoSource:
    sport = "nfl"
    io_sport = "american-football"
    league_slug = "usa-nfl"
    bookmakers = {"DraftKings": "draftkings", "FanDuel": "fanduel"}
    game_types = GAME_TYPES
    allowed_books = None

    async def load_games(self, db: AsyncSession, days_ahead: int) -> list[dict[str, object]]:
        return await nfl.get_upcoming_games(db, days_ahead)

    def match(self, event: Mapping[str, object], games: Sequence[Mapping[str, object]]) -> tuple[int, bool] | None:
        league = event.get("league")
        if not isinstance(league, Mapping) or league.get("slug") != self.league_slug:
            return None
        return match_scheduled_game(
            {"home_team": event.get("home"), "away_team": event.get("away"), "commence_time": event.get("date")},
            list(games),
        )

    def team_code(self, name: object) -> str | None:
        return provider_team_code(name)

    def parse(self, markets: Sequence[object], homes_agree: bool) -> list[GameMarket]:
        return parse_io_game_markets([market for market in markets if isinstance(market, Mapping)], homes_agree)


class NflTheOddsApiSource:
    sport = "nfl"
    sport_key = "americanfootball_nfl"
    game_types = GAME_TYPES

    async def load_games(self, db: AsyncSession, days_ahead: int) -> list[dict[str, object]]:
        return await nfl.get_upcoming_games(db, days_ahead)

    def match(self, event: Mapping[str, object], games: Sequence[Mapping[str, object]]) -> tuple[int, bool] | None:
        return match_scheduled_game(event, list(games))
