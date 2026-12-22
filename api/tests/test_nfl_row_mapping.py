"""Each NFL read puts every selected column in the field that carries its name."""
import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nfl_best_line import Quote
from app.core.nfl_prop_market import SettledPropRow
from app.core.nfl_qb_change import Qb, QbGame, QbInjury
from app.repositories import nfl
from tests.helpers.select_rows import SelectSession

GAME_DATE = date(2026, 10, 18)
KICKOFF = datetime(2026, 10, 18, 17, 0, tzinfo=UTC)
OPENED = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)
FETCHED = datetime(2026, 10, 18, 9, 0, tzinfo=UTC)
FORECAST = datetime(2026, 10, 18, 18, 0, tzinfo=UTC)

Read = Callable[[AsyncSession], Awaitable[object]]


def _read(call: Read, *responses: list[dict[str, object]]) -> object:
    async def run() -> object:
        return await call(cast(AsyncSession, SelectSession(*responses)))

    return asyncio.run(run())


def test_player_candidates() -> None:
    row = {"p.id": 7, "p.name": "Jalen Hurts", "t.team_code": "PHI", "p.position": "QB"}

    assert _read(nfl.get_player_candidates, [row]) == [(7, "Jalen Hurts", "PHI", "QB")]


@pytest.mark.parametrize("read", [
    lambda db: nfl.get_upcoming_games(db, 7),
    lambda db: nfl.get_upcoming_games_needing_weather(db, 7),
], ids=["odds", "weather"])
def test_upcoming_games(read: Read) -> None:
    row = {"g.id": 52, "g.game_date": GAME_DATE, "g.start_utc": KICKOFF, "home.team_code": "PHI", "away.team_code": "DAL"}

    assert _read(read, [row]) == [
        {"game_id": 52, "game_date": GAME_DATE, "start_utc": KICKOFF, "home_team": "PHI", "away_team": "DAL"},
    ]


GAME_ROW = {
    "g.id": 52, "g.season": 2026, "g.week": 7, "g.game_date": GAME_DATE, "g.start_utc": KICKOFF,
    "away.team_code": "DAL", "home.team_code": "PHI", "g.status": "scheduled",
}
GAME = {
    "game_id": 52, "season": 2026, "week": 7, "game_date": GAME_DATE, "start_utc": KICKOFF,
    "away_team": "DAL", "home_team": "PHI", "status": "scheduled",
}


def test_games_and_one_game_share_a_shape() -> None:
    assert _read(lambda db: nfl.get_games(db, 2026, 7), [GAME_ROW]) == [GAME]
    assert _read(lambda db: nfl.get_game(db, 52), [GAME_ROW]) == GAME
    assert _read(lambda db: nfl.get_game(db, 52), []) is None


def test_slate_games() -> None:
    row = {key: value for key, value in GAME_ROW.items() if key not in ("g.season", "g.week")}
    game = {key: value for key, value in GAME.items() if key not in ("season", "week")}

    assert _read(lambda db: nfl.get_slate_games(db, 2026, 7), [row]) == [game]


@pytest.mark.parametrize(("points", "expected"), [(Decimal("17.9"), 17.9), (None, None)])
def test_historical_baselines(points: Decimal | None, expected: float | None) -> None:
    row = {
        "sp.game_id": 52, "sp.player_id": 7, "sp.player_name": "Saquon Barkley", "sp.position": "RB", "COUNT(s.id)": 9,
        "COALESCE(AVG(s.passing_yards), 0)": Decimal("1.5"), "COALESCE(AVG(s.passing_attempts), 0)": Decimal("0.2"),
        "COALESCE(AVG(s.passing_completions), 0)": Decimal("0.1"), "COALESCE(AVG(s.rushing_yards), 0)": Decimal("88.5"),
        "COALESCE(AVG(s.rushing_attempts), 0)": Decimal("18.2"), "COALESCE(AVG(s.receiving_yards), 0)": Decimal("21.4"),
        "COALESCE(AVG(s.receptions), 0)": Decimal("2.7"), "COALESCE(AVG(s.touchdowns), 0)": Decimal("0.8"),
        "AVG(s.fantasy_points)": points,
    }
    td_season = {"s.player_id": 7, "s.season": 2026, "COUNT(*)": 6, "AVG(s.touchdowns)": Decimal("0.75")}
    td_position = {"p.position": "RB", "s.season": 2026, "AVG(s.touchdowns)": Decimal("0.4")}
    snaps = {"player_id": 7, "season": 2026, "COUNT(offense_pct)": 5, "AVG(offense_pct)": Decimal("0.71")}
    snap_position = {"p.position": "RB", "s.season": 2026, "AVG(s.offense_pct)": Decimal("0.35")}

    assert _read(
        lambda db: nfl.get_historical_player_baselines(db, 2026, 7),
        [row], [td_season], [td_position], [snaps], [snap_position],
    ) == [{
        "game_id": 52, "player_id": 7, "player_name": "Saquon Barkley", "position": "RB",
        "averages": {
            "games": 9, "passing_yards": 1.5, "passing_attempts": 0.2, "passing_completions": 0.1,
            "rushing_yards": 88.5, "rushing_attempts": 18.2, "receiving_yards": 21.4, "receptions": 2.7,
            "touchdowns": 0.8, "fantasy_points": expected,
        },
        "td_seasons": [{"season": 2026, "games": 6, "touchdowns": 0.75}], "position_td_rate": 0.4,
        "baseline_season": 2026,
        "snap_seasons": [{"season": 2026, "games": 5, "share": 0.71}], "position_snap_share": 0.35,
    }]


WEATHER_ROW = {
    "g.id": 52, "home.team_code": "PHI", "w.venue_type": "outdoor", "w.forecast_for": FORECAST,
    "w.temperature_f": Decimal("41.5"), "w.wind_mph": Decimal("12"), "w.wind_gust_mph": Decimal("23"),
    "w.precipitation_probability": Decimal("60"), "w.fetched_at": FETCHED,
}


def test_slate_weather() -> None:
    assert _read(lambda db: nfl.get_slate_weather(db, 2026, 7), [WEATHER_ROW]) == {52: {
        "home_team": "PHI", "venue_type": "outdoor", "forecast_for": FORECAST, "temperature_f": 41.5,
        "wind_mph": 12.0, "wind_gust_mph": 23.0, "precipitation_probability": 60.0, "fetched_at": FETCHED,
    }}


def test_a_game_without_a_forecast_keeps_its_place_with_empty_weather() -> None:
    empty = {key: None for key in WEATHER_ROW if key.startswith("w.")}

    weather = cast(dict, _read(lambda db: nfl.get_slate_weather(db, 2026, 7), [WEATHER_ROW | empty]))

    assert weather[52].pop("home_team") == "PHI"
    assert set(weather[52].values()) == {None}


@pytest.mark.parametrize(("column", "field"), [
    ("w.temperature_f", "temperature_f"), ("w.wind_mph", "wind_mph"), ("w.wind_gust_mph", "wind_gust_mph"),
    ("w.precipitation_probability", "precipitation_probability"),
])
def test_one_missing_reading_leaves_the_others(column: str, field: str) -> None:
    full = cast(dict, _read(lambda db: nfl.get_slate_weather(db, 2026, 7), [WEATHER_ROW]))[52]

    assert _read(lambda db: nfl.get_slate_weather(db, 2026, 7), [WEATHER_ROW | {column: None}]) == {52: full | {field: None}}


def test_depth_rows() -> None:
    row = {
        "wd.team_id": 21, "t.team_code": "PHI", "p.name": "A.J. Brown", "wd.position": "WR", "wd.depth_rank": 2,
        "pd.team_id": 10, "pd.position": "LWR", "pd.depth_rank": 3, "p.id": 7, "wd.active_depth_rank": 1,
        "wd.out_ahead": ("DeVonta Smith",),
    }

    assert _read(lambda db: nfl.get_week_depth_rows(db, 2026, 7), [row]) == [{
        "team_id": 21, "team": "PHI", "player_name": "A.J. Brown", "depth_team_id": 21, "depth_position": "WR",
        "depth_rank": 2, "previous_depth_team_id": 10, "previous_depth_position": "LWR", "previous_depth_rank": 3,
        "player_id": 7, "active_depth_rank": 1, "out_ahead": ["DeVonta Smith"],
    }]


def test_line_movement_keeps_open_and_current_apart() -> None:
    row = {
        "game_id": 52, "market": "spread", "book": "draftkings",
        "MAX(line) FILTER (WHERE from_open = 1)": Decimal("-2.5"),
        "MAX(fetched_at) FILTER (WHERE from_open = 1)": OPENED,
        "MAX(line) FILTER (WHERE from_current = 1)": Decimal("-4.5"),
        "MAX(fetched_at) FILTER (WHERE from_current = 1)": FETCHED,
    }

    assert _read(lambda db: nfl.get_week_line_movement(db, 2026, 7), [row]) == [{
        "game_id": 52, "market": "spread", "book": "draftkings", "open_line": -2.5, "open_fetched_at": OPENED,
        "current_line": -4.5, "current_fetched_at": FETCHED,
    }]


def test_line_history() -> None:
    row = {"p.market": "total", "p.book": "fanduel", "p.line": Decimal("47.5"), "p.fetched_at": FETCHED}

    assert _read(lambda db: nfl.get_game_line_history(db, 52), [row]) == [
        {"market": "total", "book": "fanduel", "line": 47.5, "fetched_at": FETCHED},
    ]


def test_game_rest_keeps_the_two_teams_apart() -> None:
    row = {
        "g.id": 52, "g.away_team_id": 10, "away.team_code": "DAL", "g.away_rest": 6, "g.home_team_id": 21,
        "home.team_code": "PHI", "g.home_rest": 11, "g.away_score": 17, "g.home_score": 24,
    }

    assert _read(lambda db: nfl.get_week_game_rest(db, 2026, 7), [row]) == {52: {
        "away_team_id": 10, "away_team": "DAL", "away_rest": 6, "home_team_id": 21, "home_team": "PHI",
        "home_rest": 11, "away_score": 17, "home_score": 24,
    }}


def test_recent_results_group_by_team_in_query_order() -> None:
    def row(team_id: int, week: int, opponent: str, is_home: bool, scored: int, allowed: int) -> dict[str, object]:
        return {"r.team_id": team_id, "r.week": week, "t.team_code": opponent, "r.is_home": is_home,
                "r.points_for": scored, "r.points_against": allowed}

    rows = [row(10, 6, "NYG", False, 20, 13), row(21, 6, "WAS", True, 31, 28), row(21, 5, "LA", False, 10, 27)]

    assert _read(lambda db: nfl.get_week_team_recent_results(db, 2026, 7), rows) == {
        10: [{"week": 6, "opponent": "NYG", "is_home": False, "points_for": 20, "points_against": 13}],
        21: [{"week": 6, "opponent": "WAS", "is_home": True, "points_for": 31, "points_against": 28},
             {"week": 5, "opponent": "LA", "is_home": False, "points_for": 10, "points_against": 27}],
    }


def test_team_qb_games() -> None:
    row = {"tg.team_id": 21, "tg.season": 2025, "tg.week": 18, "tg.recency": 3, "p.id": 7, "p.name": "Jalen Hurts",
           "s.passing_attempts": 29}

    assert _read(lambda db: nfl.get_week_team_qb_games(db, 2026, 1, 8), [row]) == {
        21: [QbGame(season=2025, week=18, recency=3, qb=Qb(player_id=7, name="Jalen Hurts"), attempts=29)],
    }


def test_qb1_charts_pair_the_latest_with_the_previous() -> None:
    def row(team_id: int, recency: int, player_id: int, name: str) -> dict[str, object]:
        return {"c.team_id": team_id, "c.chart_recency": recency, "p.id": player_id, "p.name": name}

    rows = [row(10, 1, 4, "Dak Prescott"), row(21, 1, 8, "Tanner McKee"), row(21, 2, 7, "Jalen Hurts")]

    assert _read(lambda db: nfl.get_week_team_qb1_charts(db, 2026, 7), rows) == {
        10: (Qb(4, "Dak Prescott"), None),
        21: (Qb(8, "Tanner McKee"), Qb(7, "Jalen Hurts")),
    }


def test_team_qb_injuries() -> None:
    rows = [
        {"i.team_id": 21, "i.player_id": 7, "i.week": 6, "i.report_status": "Out"},
        {"i.team_id": 21, "i.player_id": 8, "i.week": 6, "i.report_status": None},
    ]

    assert _read(lambda db: nfl.get_week_team_qb_injuries(db, 2026, 7), rows) == {
        21: {7: QbInjury(week=6, status="Out"), 8: QbInjury(week=6, status=None)},
    }


def test_game_quotes_keep_home_prices_first_and_allow_a_moneyline_without_a_line() -> None:
    spread = {
        "o.game_id": 52, "g.start_utc": KICKOFF, "o.book": "fanduel", "o.provider": "odds_api_io", "o.market": "spread",
        "o.line": Decimal("-3.5"), "o.first_odds": -108, "o.second_odds": -112, "o.first_market_prob": 0.49,
        "o.fetched_at": FETCHED,
    }
    moneyline = spread | {"o.market": "moneyline", "o.line": None, "o.first_odds": -180, "o.second_odds": 155}

    assert _read(lambda db: nfl.get_week_game_quotes(db, 2026, 7), [spread, moneyline]) == {52: (KICKOFF, [
        Quote("fanduel", "odds_api_io", "spread", -3.5, -108, -112, 0.49, FETCHED),
        Quote("fanduel", "odds_api_io", "moneyline", None, -180, 155, 0.49, FETCHED),
    ])}


def test_market_probabilities_keep_games_without_odds() -> None:
    rows = [
        {"g.id": 52, "o.first_market_prob": Decimal("0.61"), "o.fetched_at": FETCHED},
        {"g.id": 53, "o.first_market_prob": None, "o.fetched_at": None},
    ]

    assert _read(lambda db: nfl.get_slate_market_probabilities(db, 2026, 7), rows) == {52: (0.61, FETCHED), 53: (None, None)}


MATCHUP_ROW = {
    "g.id": 52, "ml.book": "draftkings", "ml.first_odds": -180, "ml.second_odds": 155,
    "sp.line": Decimal("-3.5"), "tot.line": Decimal("47.5"),
    "aw.games": 6, "aw.wins": 2, "aw.losses": 4,
    "aw.points_for_per_game": Decimal("19.5"), "aw.points_allowed_per_game": Decimal("24.0"),
    "hm.games": 5, "hm.wins": 3, "hm.losses": 1,
    "hm.points_for_per_game": Decimal("28.2"), "hm.points_allowed_per_game": Decimal("17.6"),
}


def test_matchup_context_keeps_home_and_away_apart() -> None:
    assert _read(lambda db: nfl.get_slate_matchup_context(db, 2026, 7), [MATCHUP_ROW]) == {52: {
        "odds": {"book": "draftkings", "home_moneyline": -180, "away_moneyline": 155, "home_spread": -3.5, "total": 47.5},
        "away_context": {"games": 6, "wins": 2, "losses": 4, "points_for_per_game": 19.5, "points_allowed_per_game": 24.0},
        "home_context": {"games": 5, "wins": 3, "losses": 1, "points_for_per_game": 28.2, "points_allowed_per_game": 17.6},
    }}


@pytest.mark.parametrize(("column", "field"), [("sp.line", "home_spread"), ("tot.line", "total")])
def test_a_missing_spread_or_total_leaves_the_other_odds(column: str, field: str) -> None:
    def odds(row: dict[str, object]) -> dict[str, object]:
        return cast(dict, _read(lambda db: nfl.get_slate_matchup_context(db, 2026, 7), [row]))[52]["odds"]

    assert odds(MATCHUP_ROW | {column: None}) == odds(MATCHUP_ROW) | {field: None}
    assert odds(MATCHUP_ROW | {"ml.second_odds": None}) == odds(MATCHUP_ROW) | {"away_moneyline": None}


def test_a_week_one_game_without_odds_has_no_context() -> None:
    row = {key: None for key in MATCHUP_ROW} | {"g.id": 52}

    assert _read(lambda db: nfl.get_slate_matchup_context(db, 2026, 1), [row]) == {
        52: {"odds": None, "away_context": None, "home_context": None},
    }


def test_unmatched_lines() -> None:
    row = {
        "l.id": 900, "l.raw_json ->> 'player_name'": "J. Hurts", "l.raw_json ->> 'player_team'": "PHI",
        "l.raw_json ->> 'player_position'": "QB", "l.market": "passing_yards", "l.segment": "full_game",
        "l.line": Decimal("224.5"), "l.provider": "prizepicks", "l.fetched_at": FETCHED, "l.odds_type": "goblin",
        "l.game_id": 52,
    }
    line = {
        "id": 900, "player_name": "J. Hurts", "provider_team": "PHI", "provider_position": "QB",
        "market": "passing_yards", "segment": "full_game", "line": 224.5, "provider": "prizepicks",
        "fetched_at": FETCHED, "odds_type": "goblin", "game_id": 52,
    }

    rows = [row, row | {"l.raw_json ->> 'player_name'": None}]
    assert _read(lambda db: nfl.get_unmatched_slate_lines(db, 2026, 7), rows) == [
        line, line | {"player_name": "Unknown player"},
    ]


def test_player_week_line_only_lines() -> None:
    row = {
        "l.market": "longest_reception", "l.odds_type": "demon", "l.line": Decimal("24.5"), "l.fetched_at": FETCHED,
        "l.game_id": 52, "l.raw_json ->> 'player_team'": "PHI", "home.team_code": "DAL", "away.team_code": "NYG",
    }

    assert _read(lambda db: nfl.get_player_week_line_only_lines(db, 7, 2026, 7), [row]) == [{
        "market": "longest_reception", "odds_type": "demon", "line": 24.5, "fetched_at": FETCHED, "game_id": 52,
        "team": "PHI", "home_team": "DAL", "away_team": "NYG",
    }]


PRICE_ROW = {
    "l.game_id": 52, "g.season": 2026, "g.week": 6, "l.player_id": 7, "l.provider_player_name": "Saquon Barkley",
    "l.market_prob": 0.50, "l.includes_margin": False, "bt.line": 46.5, "g.total_line": 48.0,
    "s.touchdowns": 2, "sc.offense_snaps": 55,
}


def test_settled_prices_collapse_to_one_consensus_per_player() -> None:
    second_book = PRICE_ROW | {"l.market_prob": 0.60, "l.includes_margin": True}

    assert _read(nfl.get_settled_prop_prices, [PRICE_ROW, second_book]) == [SettledPropRow(
        game_id=52, season=2026, week=6, player_id=7, provider_player_name="Saquon Barkley", book_probability=0.55,
        book_count=2, includes_margin=True, total_line=46.5, total_source="book", touchdowns=2, offense_snaps=55,
    )]


@pytest.mark.parametrize(("closing", "source"), [(48.0, "nflverse"), (None, None)])
def test_a_settled_price_without_a_book_total_falls_back_to_the_closing_line(
    closing: float | None, source: str | None,
) -> None:
    row = PRICE_ROW | {"bt.line": None, "g.total_line": closing}

    (settled,) = cast(list[SettledPropRow], _read(nfl.get_settled_prop_prices, [row]))

    assert (settled.total_line, settled.total_source) == (closing, source)
    assert settled.includes_margin is False
