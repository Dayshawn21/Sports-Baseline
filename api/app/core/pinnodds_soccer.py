"""Parse pinnodds' soccer prematch board into three-way prices and match them to stored games.

`periods.num_0` is the regulation-time market, the 90-minute result a league
match settles on. Child events (`parent_id` set) are Pinnacle specials with a
two-way price, never the match result.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.game_odds import THREE_WAY_MONEYLINE, GameMarket, event_start
from app.core.odds import decimal_to_american, devig_n_way
from app.core.soccer_names import soccer_team_id

SOCCER_LEAGUES = {1980: "eng.1", 2196: "esp.1", 1842: "ger.1", 2436: "ita.1", 2036: "fra.1"}
MATCH_WINDOW = timedelta(hours=6)
_SIDES = ("home", "draw", "away")


@dataclass(frozen=True)
class BoardMatch:
    event_id: int
    league_id: int
    competition: str
    home: str
    away: str
    start: datetime
    home_price: float
    draw_price: float
    away_price: float


def _int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _price(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if value > 1.0 else None


def _three_way(event: Mapping[str, object]) -> tuple[float, float, float] | None:
    periods = event.get("periods")
    period = periods.get("num_0") if isinstance(periods, Mapping) else None
    line = period.get("money_line") if isinstance(period, Mapping) else None
    if not isinstance(line, Mapping):
        return None
    home, draw, away = (_price(line.get(side)) for side in _SIDES)
    return None if home is None or draw is None or away is None else (home, draw, away)


def _parse_event(event: Mapping[str, object]) -> BoardMatch | str:
    league_id = _int(event.get("league_id"))
    if league_id not in SOCCER_LEAGUES:
        return "other_league"
    if event.get("parent_id") is not None:
        return "child_event"
    if event.get("event_type") != "prematch":
        return "not_prematch"
    event_id, start = _int(event.get("event_id")), event_start(event.get("starts"))
    home, away = event.get("home"), event.get("away")
    if event_id is None or start is None or not isinstance(home, str) or not isinstance(away, str):
        return "malformed_event"
    prices = _three_way(event)
    if prices is None:
        return "no_three_way"
    return BoardMatch(event_id, league_id, SOCCER_LEAGUES[league_id], home, away, start, *prices)


def parse_board(payload: object) -> tuple[list[BoardMatch], Counter[str]]:
    """Top-five league matches with a full three-way price from a `prematch/fixtures?sport_id=1` body."""
    raw = payload.get("events") if isinstance(payload, Mapping) else None
    matches: list[BoardMatch] = []
    skips: Counter[str] = Counter()
    if not isinstance(raw, list):
        return matches, skips
    for event in raw:
        parsed = _parse_event(event) if isinstance(event, Mapping) else "malformed_event"
        if isinstance(parsed, BoardMatch):
            matches.append(parsed)
        else:
            skips[parsed] += 1
    return matches, skips


def three_way_market(match: BoardMatch) -> GameMarket:
    prices = (match.home_price, match.draw_price, match.away_price)
    home_prob, draw_prob, away_prob = devig_n_way([1 / price for price in prices])
    return GameMarket(
        THREE_WAY_MONEYLINE, None, "home", "away",
        decimal_to_american(match.home_price), decimal_to_american(match.away_price),
        home_prob, away_prob,
        {"period": "num_0", "league_id": match.league_id, "money_line": dict(zip(_SIDES, prices))},
        draw_odds=decimal_to_american(match.draw_price), draw_market_prob=draw_prob,
    )


def match_soccer_game(match: BoardMatch, games: Sequence[Mapping[str, object]]) -> tuple[int | None, str]:
    """The one stored game for a board match, or None with the reason it was not matched.

    League play has no neutral venue, so a fixture with home and away reversed
    is a data error and is never stored flipped.
    """
    home, away = soccer_team_id(match.home), soccer_team_id(match.away)
    if home is None or away is None:
        return None, "unmapped_team"
    found: list[int] = []
    reversed_found = False
    for game in games:
        start, game_id = game.get("start_utc"), _int(game.get("game_id"))
        if game.get("competition") != match.competition or game_id is None:
            continue
        if not isinstance(start, datetime) or abs(start - match.start) > MATCH_WINDOW:
            continue
        teams = (game.get("home_team"), game.get("away_team"))
        if teams == (home, away):
            found.append(game_id)
        elif teams == (away, home):
            reversed_found = True
    if len(found) == 1:
        return found[0], "matched"
    if found:
        return None, "ambiguous_game"
    return None, "home_away_reversed" if reversed_found else "no_stored_game"
