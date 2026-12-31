from dataclasses import replace
from datetime import date

import pytest

from app.backtest.tennis_hold_diagnosis import (
    VARIANTS, HoldSample, VariantRow, finding, played_counts, played_hold, simulate_variant, variant_row,
)
from app.core.box_score_join import BoxScoreCandidate
from app.core.tennis_match_chain import p_over_line


def _box(converted: int | None) -> BoxScoreCandidate:
    return BoxScoreCandidate(1, date(2026, 5, 1), "W", "B", "7-6 6-3", 5, 2, converted)


def test_played_counts_leave_the_tiebreak_out_of_service_games():
    counts = played_counts("7-6 6-3", [_box(3), _box(1)])

    assert (counts.games, counts.sets, counts.tie_breaks) == (22, 2, 1)
    assert (counts.breaks, counts.service_games) == (4, 21)


def test_played_counts_need_both_box_scores_for_breaks():
    assert played_counts("7-6 6-3", [_box(3), None]).breaks is None
    assert played_counts("7-6 6-3", [_box(3), _box(None)]).breaks is None


def test_played_hold_pools_service_games():
    counts = [played_counts("7-6 6-3", [_box(3), _box(1)]), played_counts("6-0 6-0", [_box(6), None])]

    assert played_hold(counts) == pytest.approx(1 - 4 / 21)


def _simulate(variant: str, played: float = 0.7):
    return simulate_variant(variant, win_prob=0.6, best_of=3, total_line=22.5, p_over=0.56, played_level=played, seed=4)


def test_base_and_even_price_solve_for_their_own_over_price():
    base, even = _simulate("Base"), _simulate("Even price")

    assert p_over_line(base.solution.distribution.total_games, 22.5) == pytest.approx(0.56, abs=0.002)
    assert p_over_line(even.solution.distribution.total_games, 22.5) == pytest.approx(0.50, abs=0.002)


def test_every_variant_keeps_the_win_chance():
    for variant in VARIANTS:
        assert _simulate(variant).solution.distribution.win_prob == pytest.approx(0.6, abs=0.002)


def test_played_level_ignores_the_total_and_averages_the_played_hold():
    solution = _simulate("Played level", played=0.72).solution

    assert (solution.hold_a + solution.hold_b) / 2 == pytest.approx(0.72, abs=1e-6)


def test_no_set_effect_differs_from_base_only_by_the_effect():
    base, flat = _simulate("Base"), _simulate("No set effect")

    assert flat.solution.hold_a != pytest.approx(base.solution.hold_a, abs=1e-3)
    assert _simulate("Unclamped").solution == base.solution


def _sample(hold: float, clamped: bool, games: float) -> HoldSample:
    return HoldSample("WTA", hold, clamped, games_bias=games, sets_bias=0.1, tie_break_bias=0.0, breaks_bias=None)


def test_unclamped_row_drops_clamped_matches_only():
    samples = [_sample(0.55, True, 1.0), _sample(0.65, False, 0.2)]

    everything, kept = (variant_row(v, "WTA", samples, 0.66) for v in ("Base", "Unclamped"))

    assert (everything.n, everything.solved_hold, everything.games_bias) == (2, pytest.approx(0.6), pytest.approx(0.6))
    assert everything.clamped_share == 0.5
    assert (kept.n, kept.solved_hold, kept.breaks_bias) == (1, pytest.approx(0.65), None)


BASE = VariantRow("Base", "WTA", 100, 0.56, 0.66, 0.8, 0.6, 0.05, 0.7, 0.0)


def _rows(**holds_and_bias: tuple[float, float]) -> list[VariantRow]:
    names = {"even": "Even price", "flat": "No set effect", "unclamped": "Unclamped", "played": "Played level"}
    rows = {name: replace(BASE, variant=name) for name in names.values()}
    for key, (hold, games) in holds_and_bias.items():
        rows[names[key]] = replace(BASE, variant=names[key], solved_hold=hold, games_bias=games)
    return [BASE, *rows.values()]


def test_a_cause_closes_half_the_gap_without_worse_games():
    assert finding(_rows(flat=(0.62, 0.3))) == "WTA: cause: No set effect"
    assert "cause: Even price, No set effect" in finding(_rows(flat=(0.62, 0.3), even=(0.615, -0.6)))


def test_closing_the_gap_with_worse_games_is_no_cause():
    assert finding(_rows(flat=(0.62, -0.7), played=(0.66, 0.9))) == (
        "WTA: no single cause; Played level misses total games by +0.90, so look at the simulated match structure"
    )


def test_played_level_landing_near_the_total_points_at_the_book_target():
    assert finding(_rows(played=(0.66, 0.2))).endswith("by +0.20, so look at the book-total target")


def test_holds_already_agreeing_are_not_the_problem():
    rows = [replace(row, played_hold=0.57) for row in _rows(flat=(0.57, 0.1))]

    assert finding(rows) == "WTA: solved and played holds agree within 0.02, so the holds are not the problem"
