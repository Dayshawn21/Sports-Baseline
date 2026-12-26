"""The feature 75 pre-registered rules: each boundary, and one follow-up per outcome."""
from __future__ import annotations

from datetime import date, timedelta
from itertools import product

import pytest

from app.core import tennis_model_comparison as rules
from app.core.tennis_grading import PairedDifference


def _diff(mean: float, se: float | None) -> PairedDifference:
    return PairedDifference(n=1000, mean=mean, standard_error=se)


@pytest.mark.parametrize(("mean", "se", "expected"), [
    (-0.51, 0.25, True),
    (-0.50, 0.25, False),
    (-0.49, 0.25, False),
    (0.51, 0.25, False),
])
def test_helps_needs_more_than_two_standard_errors(mean: float, se: float, expected: bool) -> None:
    assert rules.helps(_diff(mean, se)) is expected


@pytest.mark.parametrize(("mean", "se", "expected"), [
    (0.0049, 0.0, True),
    (0.005, 0.0, False),
    (0.0051, 0.0, False),
    (0.002, 0.001, True),
    (0.002, 0.002, False),
    (-0.01, 0.001, True),
])
def test_as_good_needs_the_upper_bound_inside_the_margin(mean: float, se: float, expected: bool) -> None:
    assert rules.as_good(_diff(mean, se)) is expected


@pytest.mark.parametrize(("mean", "se", "expected"), [
    (-2.25, 1.0, "beats the close"),
    (-2.24, 1.0, "not shown to beat the close"),
    (-2.10, 1.0, "not shown to beat the close"),
    (0.0, 1.0, "not shown to beat the close"),
    (2.24, 1.0, "not shown to beat the close"),
    (2.25, 1.0, "worse than the close"),
])
def test_verdict_vs_close(mean: float, se: float, expected: str) -> None:
    assert rules.verdict_vs_close(_diff(mean, se)) == expected


@pytest.mark.parametrize(("mean", "expected"), [(-0.0001, True), (0.0, False), (0.0001, False)])
def test_development_gate_needs_a_gain_over_the_close(mean: float, expected: bool) -> None:
    assert rules.passes_development_gate(_diff(mean, 1.0)) is expected


@pytest.mark.parametrize("rule", [rules.helps, rules.as_good, rules.verdict_vs_close])
def test_no_rule_decides_without_a_standard_error(rule) -> None:
    with pytest.raises(ValueError, match="standard error"):
        rule(_diff(-1.0, None))


NO_PRICE_BY_RESULT = {
    # (A1 LightGBM helps, A2 logistic helps, A3 logistic as good)
    (False, False, False): "remove LightGBM",
    (False, False, True): "remove LightGBM",
    (False, True, False): "inconclusive, keep v6",
    (False, True, True): "replace LightGBM with logistic",
    (True, False, False): "keep v6",
    (True, False, True): "keep v6",
    (True, True, False): "keep v6",
    (True, True, True): "replace LightGBM with logistic",
}


@pytest.mark.parametrize("result", list(product((False, True), repeat=3)))
@pytest.mark.parametrize("beats_close", [False, True])
def test_every_outcome_has_one_follow_up(result: tuple[bool, bool, bool], beats_close: bool) -> None:
    follow_up = rules.follow_up(*result, beats_close=beats_close)
    assert follow_up.no_price == NO_PRICE_BY_RESULT[result]
    assert follow_up.shadow_on_2027 is beats_close


def test_study_a_windows_run_in_order_and_stop_before_the_verdict() -> None:
    assert rules.A_DEV_FIT_END + timedelta(days=1) == rules.A_DEV_START
    assert rules.A_DEV_START <= rules.A_DEV_END
    assert rules.A_DEV_END == rules.A_FINAL_FIT_END
    assert rules.A_FINAL_FIT_END + timedelta(days=1) == rules.A_VERDICT_START == date(2026, 1, 1)


def test_study_b_folds_fit_only_earlier_seasons_and_never_touch_the_verdict_season() -> None:
    assert [fold.predict for fold in rules.B_FOLDS] == [2023, 2024, 2025]
    for fold in rules.B_FOLDS:
        assert max(fold.fit) < fold.predict < rules.B_VERDICT_SEASON
    assert max(rules.B_FINAL_FIT_SEASONS) < rules.B_VERDICT_SEASON
