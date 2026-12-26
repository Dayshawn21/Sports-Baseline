"""Pre-registered rules for the offline tennis model comparison (75).

Study A asks what LightGBM adds to the no-price forecast and whether a logistic
regression matches it; Study B asks whether a model that starts from the market
beats the close. Frozen by the commit that adds this module, before any arm was
fitted or scored: editing a constant invalidates the verdicts. Pure math, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.core.tennis_grading import PairedDifference

A_DEV_FIT_END = date(2024, 12, 31)
A_DEV_START = date(2025, 1, 1)
A_DEV_END = date(2025, 12, 31)
A_FINAL_FIT_END = date(2025, 12, 31)
A_VERDICT_START = date(2026, 1, 1)
A_LOGISTIC_C_GRID = (0.01, 0.1, 1.0)
A_EARLY_STOP_DAYS = 120
A_STANDARD_ERRORS = 2.0
# About a quarter of v6's measured log-loss gap to the market (26a).
A_AS_GOOD_MARGIN = 0.005


@dataclass(frozen=True)
class Fold:
    fit: tuple[int, ...]
    predict: int


B_FOLDS = (
    Fold(fit=(2022,), predict=2023),
    Fold(fit=(2022, 2023), predict=2024),
    Fold(fit=(2022, 2023, 2024), predict=2025),
)
B_FINAL_FIT_SEASONS = (2022, 2023, 2024, 2025)
B_VERDICT_SEASON = 2026
B_LOGISTIC_C_GRID = (0.001, 0.01, 0.1)
B_LGBM_LEAVES_GRID = (4, 8)
B_LGBM_ROUNDS_GRID = (25, 50, 100, 200)
B_LGBM_LEARNING_RATE = 0.03
B_LGBM_MIN_LEAF_ROWS = 200
# Wider than 2 because two arms get a try at the same season.
B_STANDARD_ERRORS = 2.24

CloseVerdict = Literal["beats the close", "worse than the close", "not shown to beat the close"]
NoPriceFollowUp = Literal[
    "remove LightGBM", "replace LightGBM with logistic", "inconclusive, keep v6", "keep v6",
]


def _standard_error(difference: PairedDifference) -> float:
    if difference.standard_error is None:
        raise ValueError("a verdict needs a standard error (at least two matches)")
    return difference.standard_error


def helps(difference: PairedDifference) -> bool:
    """A1 and A2: the candidate beats computed ELO alone."""
    return difference.mean + A_STANDARD_ERRORS * _standard_error(difference) < 0


def as_good(difference: PairedDifference) -> bool:
    """A3: the logistic blend is not worse than the LightGBM blend by the margin."""
    return difference.mean + A_STANDARD_ERRORS * _standard_error(difference) < A_AS_GOOD_MARGIN


def passes_development_gate(difference: PairedDifference) -> bool:
    """Study B: only an arm ahead of the close on the pooled folds is scored on 2026."""
    return difference.mean < 0


def verdict_vs_close(difference: PairedDifference) -> CloseVerdict:
    margin = B_STANDARD_ERRORS * _standard_error(difference)
    if difference.mean + margin < 0:
        return "beats the close"
    if difference.mean - margin > 0:
        return "worse than the close"
    return "not shown to beat the close"


@dataclass(frozen=True)
class FollowUp:
    """What to recommend. Each part still needs its own spec and approval."""
    no_price: NoPriceFollowUp
    shadow_on_2027: bool


def follow_up(
    lightgbm_helps: bool, logistic_helps: bool, logistic_as_good: bool, *, beats_close: bool,
) -> FollowUp:
    no_price: NoPriceFollowUp
    if logistic_helps and logistic_as_good:
        no_price = "replace LightGBM with logistic"
    elif lightgbm_helps:
        no_price = "keep v6"
    elif logistic_helps:
        no_price = "inconclusive, keep v6"
    else:
        no_price = "remove LightGBM"
    return FollowUp(no_price=no_price, shadow_on_2027=beats_close)
