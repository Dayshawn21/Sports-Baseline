from math import log

import pytest

from app.core import soccer_rating_backtest as rule
from app.core.soccer_rating_backtest import (
    RatingParams,
    development_gate,
    paired_three_way_difference,
    rating_grid,
    soccer_adoption_verdict,
    three_way_log_loss,
)
from app.core.tennis_grading import PairedDifference


def test_pinned_constants():
    assert rule.SOCCER_RATING_VERSION == "soccer-rating-v1"
    assert rule.SOCCER_RATING_FIRST_SEASON == 2021
    assert rule.WARM_UP_SEASON == 2021
    assert rule.DEVELOPMENT_SEASONS == (2022, 2023)
    assert rule.HOLDOUT_SEASON == 2024
    assert rule.COMPETITIONS == ("eng.1", "esp.1", "ger.1", "ita.1", "fra.1")
    assert rule.OUTCOMES == ("home", "draw", "away")
    assert rule.STARTING_HOME_GOALS == 1.5
    assert rule.STARTING_AWAY_GOALS == 1.2
    assert rule.MIN_COMPETITION_MATCHES == 50
    assert rule.MAX_GOALS == 10
    assert rule.MIN_HOLDOUT_MATCHES == 1000
    assert rule.GATE_SE == 2.0


def test_grid_values_and_order():
    assert rule.GRID_K == (0.02, 0.04, 0.06, 0.08)
    assert rule.GRID_CARRY == (0.6, 0.8, 1.0)
    assert rule.GRID_PROMOTED_OFFSET == (0.0, 0.15, 0.30)
    assert rule.GRID_RHO == (0.0, -0.05, -0.10)
    grid = rating_grid()
    assert len(grid) == 108
    assert len(set(grid)) == 108
    assert grid[0] == RatingParams(k=0.02, carry=0.6, promoted_offset=0.0, rho=0.0)
    assert grid[1] == RatingParams(k=0.02, carry=0.6, promoted_offset=0.0, rho=-0.05)
    assert grid[3] == RatingParams(k=0.02, carry=0.6, promoted_offset=0.15, rho=0.0)
    assert grid[27] == RatingParams(k=0.04, carry=0.6, promoted_offset=0.0, rho=0.0)
    assert grid[-1] == RatingParams(k=0.08, carry=1.0, promoted_offset=0.30, rho=-0.10)


def test_seasons_stay_apart():
    assert rule.WARM_UP_SEASON >= rule.SOCCER_RATING_FIRST_SEASON
    assert rule.WARM_UP_SEASON not in rule.DEVELOPMENT_SEASONS
    assert rule.HOLDOUT_SEASON not in rule.DEVELOPMENT_SEASONS
    assert rule.HOLDOUT_SEASON > max(rule.DEVELOPMENT_SEASONS)


def test_three_way_log_loss_reads_the_actual_outcome():
    probs = (0.5, 0.3, 0.2)
    assert three_way_log_loss(probs, 0) == pytest.approx(-log(0.5))
    assert three_way_log_loss(probs, 1) == pytest.approx(-log(0.3))
    assert three_way_log_loss(probs, 2) == pytest.approx(-log(0.2))


def test_three_way_log_loss_floors_a_zero_probability():
    assert three_way_log_loss((1.0, 0.0, 0.0), 1) == pytest.approx(-log(1e-6))


@pytest.mark.parametrize("outcome", [-1, 3])
def test_three_way_log_loss_refuses_an_unknown_outcome(outcome):
    with pytest.raises(ValueError):
        three_way_log_loss((0.5, 0.3, 0.2), outcome)


def test_three_way_log_loss_refuses_a_two_way_vector():
    with pytest.raises(ValueError):
        three_way_log_loss((0.5, 0.5), 0)


def test_paired_difference_mean_and_standard_error():
    candidate = [(0.6, 0.2, 0.2), (0.2, 0.5, 0.3), (0.3, 0.3, 0.4)]
    baseline = [(0.5, 0.3, 0.2), (0.3, 0.4, 0.3), (0.3, 0.3, 0.4)]
    outcomes = [0, 1, 2]
    diff = paired_three_way_difference(candidate, baseline, outcomes)
    diffs = [log(0.5) - log(0.6), log(0.4) - log(0.5), 0.0]
    mean = sum(diffs) / 3
    variance = sum((d - mean) ** 2 for d in diffs) / 2
    assert diff.n == 3
    assert diff.mean == pytest.approx(mean)
    assert diff.standard_error == pytest.approx((variance / 3) ** 0.5)


def test_paired_difference_refuses_unequal_or_empty_inputs():
    with pytest.raises(ValueError):
        paired_three_way_difference([], [], [])
    with pytest.raises(ValueError):
        paired_three_way_difference([(0.5, 0.3, 0.2)], [], [0])


def test_development_gate_needs_the_weight_above_two_standard_errors():
    assert development_gate(0.21, 0.1)
    assert not development_gate(0.2, 0.1)
    assert not development_gate(0.19, 0.1)
    assert not development_gate(-0.1, 0.01)


def _diff(n: int, mean: float, se: float) -> PairedDifference:
    return PairedDifference(n, mean, se)


def test_no_candidate_when_the_development_gate_fails():
    assert soccer_adoption_verdict(False, 0, None) == "no candidate"
    assert soccer_adoption_verdict(False, 1500, _diff(1500, -1.0, 0.01)) == "no candidate"


def test_insufficient_below_the_holdout_floor():
    assert soccer_adoption_verdict(True, 999, None) == "insufficient"


def test_adopt_and_reject_at_the_floor():
    assert soccer_adoption_verdict(True, 1000, _diff(1000, -0.003, 0.001)) == "adopt"
    assert soccer_adoption_verdict(True, 1000, _diff(1000, -0.002, 0.001)) == "reject"
    assert soccer_adoption_verdict(True, 1000, _diff(1000, -0.001, 0.001)) == "reject"
    assert soccer_adoption_verdict(True, 1000, _diff(1000, 0.002, 0.001)) == "reject"


def test_a_scored_verdict_needs_its_difference():
    with pytest.raises(ValueError):
        soccer_adoption_verdict(True, 1000, None)
    with pytest.raises(ValueError):
        soccer_adoption_verdict(True, 1000, _diff(1200, -0.003, 0.001))
    with pytest.raises(ValueError):
        soccer_adoption_verdict(True, 1000, PairedDifference(1000, -0.003, None))
