"""Each tennis read puts every selected column in the field that carries its name."""
import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tennis_player import ServeReturnStats
from app.repositories import matches, players
from app.repositories.matches import PreStartMarketMatch
from app.repositories.players import LeagueRateRow, SurfaceServeReturnRow
from tests.helpers.select_rows import SelectSession

START = datetime(2026, 9, 25, 15, 0, tzinfo=UTC)
FETCHED = datetime(2026, 9, 25, 9, 0, tzinfo=UTC)

Read = Callable[[AsyncSession], Awaitable[object]]


def _read(call: Read, *responses: list[dict[str, object]]) -> object:
    async def run() -> object:
        return await call(cast(AsyncSession, SelectSession(*responses)))

    return asyncio.run(run())


ODDS_ROW = {"book": "pinnacle", "p1_odds": -150, "p2_odds": 130, "line": 22.5, "fetched_at": FETCHED}


def test_latest_odds() -> None:
    assert _read(lambda db: matches.get_latest_odds(db, 1), [ODDS_ROW]) == ODDS_ROW
    assert _read(lambda db: matches.get_latest_odds(db, 1), []) is None


def test_all_market_odds_nest_by_match_then_market() -> None:
    other = {"book": "fanduel", "p1_odds": -115, "p2_odds": -105, "line": 3.5, "fetched_at": START}
    rows = [
        {"match_id": 1, "market": "moneyline"} | ODDS_ROW,
        {"match_id": 1, "market": "spread"} | other,
        {"match_id": 2, "market": "moneyline"} | other,
    ]

    assert _read(lambda db: matches.get_all_market_odds_batch(db, [1, 2]), rows) == {
        1: {"moneyline": ODDS_ROW, "spread": other}, 2: {"moneyline": other},
    }


@pytest.mark.parametrize(("stored", "expected"), [
    ((10, 20), {"p1_wins": 3, "p2_wins": 1}),
    ((20, 10), {"p1_wins": 1, "p2_wins": 3}),
])
def test_head_to_head_follows_the_requested_player_order(stored: tuple[int, int], expected: dict[str, int]) -> None:
    row = {"p1_id": stored[0], "p2_id": stored[1], "p1_wins": 3, "p2_wins": 1}

    assert _read(lambda db: matches.get_h2h(db, 10, 20), [row]) == expected


def test_match_history_counts_streaks_and_players_without_matches() -> None:
    def totals(player_id: int, last: date, total: int, ten: int, thirty: int) -> dict[str, object]:
        return {"player_id": player_id, "last_match_date": last, "total_matches": total, "m10d": ten, "m30d": thirty}

    def result(player_id: int, winner_id: int, surface: str) -> dict[str, object]:
        return {"player_id": player_id, "winner_id": winner_id, "surface": surface}

    history = _read(
        lambda db: matches.get_player_match_history_batch(db, [10, 20, 30], date(2026, 9, 25)),
        [totals(10, date(2026, 9, 22), 210, 4, 9), totals(20, date(2026, 9, 19), 150, 1, 5)],
        # Newest first: player 10 won two after a loss, player 20 lost their last one.
        [result(10, 10, "Hard"), result(10, 10, "Clay"), result(10, 99, "Clay"),
         result(20, 99, "Grass"), result(20, 20, "Hard")],
    )

    assert history == {
        10: {"rest_days": 3.0, "experience": 210.0, "matches_10d": 4.0, "matches_30d": 9.0, "streak": 2.0, "last_surface": "Hard"},
        20: {"rest_days": 6.0, "experience": 150.0, "matches_10d": 1.0, "matches_30d": 5.0, "streak": -1.0, "last_surface": "Grass"},
        30: {"rest_days": None, "experience": 0.0, "matches_10d": 0.0, "matches_30d": 0.0, "streak": 0.0, "last_surface": None},
    }


def test_pre_start_markets_keep_moneyline_and_total_prices_apart() -> None:
    row = {
        "m.id": 1, "m.tour": "ATP", "COALESCE(m.best_of, 3)": 5, "m.surface": "Hard", "m.start_utc": START,
        "m.p1_id": 10, "m.p2_id": 20, "m.score": "6-4 6-3 6-2", "ml.p1_odds": -150, "ml.p2_odds": 130,
        "tot.line": Decimal("38.5"), "tot.p1_odds": -112, "tot.p2_odds": -108,
    }

    read = _read(
        lambda db: matches.get_pre_start_market_matches(db, date(2026, 9, 1), date(2026, 10, 1), "Pinnacle"),
        [row, row | {"tot.p1_odds": None}, row | {"tot.p2_odds": None}],
    )

    expected = dict(
        match_id=1, tour="ATP", best_of=5, surface="Hard", start_utc=START, p1_id=10, p2_id=20, score="6-4 6-3 6-2",
        p1_odds=-150, p2_odds=130, total_line=38.5,
    )
    assert read == [
        PreStartMarketMatch(**expected, over_odds=-112, under_odds=-108),
        PreStartMarketMatch(**expected, over_odds=None, under_odds=-108),
        PreStartMarketMatch(**expected, over_odds=-112, under_odds=None),
    ]


def test_tour_serve_and_return_rows() -> None:
    row = {
        "r.player_id": 10, "r.surface": "Clay", "COALESCE(r.matches_count, 0)": 40, "r.hold_pct": Decimal("0.84"),
        "r.break_pct": Decimal("0.27"), "r.first_in_pct": Decimal("0.62"), "r.first_won_pct": Decimal("0.75"),
        "r.second_won_pct": Decimal("0.53"), "r.ret_pts_won": Decimal("0.39"), "r.aces_per_game": Decimal("0.07"),
        "r.df_per_game": None,
    }

    assert _read(lambda db: players.get_tour_serve_return_rows(db, "ATP"), [row]) == [
        SurfaceServeReturnRow(player_id=10, surface="Clay", matches=40, stats=ServeReturnStats(
            hold_pct=0.84, break_pct=0.27, first_in_pct=0.62, first_won_pct=0.75, second_won_pct=0.53,
            ret_pts_won=0.39, aces_per_game=0.07, df_per_game=None,
        )),
    ]


def test_league_rate_rows() -> None:
    row = {
        "p.tour": "WTA", "COALESCE(r.matches_count, 0)": 33, "r.allowed_aces_per_sp": Decimal("0.05"),
        "r.allowed_df_per_sp": Decimal("0.04"), "r.aces_per_game": Decimal("0.03"), "r.df_per_game": None,
    }

    assert _read(players.get_league_rate_rows, [row]) == [LeagueRateRow(
        tour="WTA", matches=33, allowed_aces_per_sp=0.05, allowed_df_per_sp=0.04, aces_per_sp=0.03, df_per_sp=None,
    )]
