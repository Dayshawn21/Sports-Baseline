"""Pre-registered rule for the soccer team-strength backtest (item 23e).

Everything here was fixed in its own commit before any loader, rating replay or
score existed, so a later reader can show the rule preceded the data. Changing a
value is a new version with a new pre-registration, never an edit.

Pure: no DB, no I/O.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import product
from math import log, sqrt
from typing import Literal

from app.core.tennis_grading import PairedDifference

SOCCER_RATING_VERSION = "soccer-rating-v1"
# Every results read starts here, so a later backfill of older seasons cannot move the rating.
SOCCER_RATING_FIRST_SEASON = 2021

# `sport_games.season` is the start year. Full Pinnacle closing prices exist only for
# 2022-23 to 2024-25 (23a Step 3); 2025-26 is reserved and 2026-27 is live, both unread here.
WARM_UP_SEASON = 2021
DEVELOPMENT_SEASONS: tuple[int, ...] = (2022, 2023)
HOLDOUT_SEASON = 2024

COMPETITIONS: tuple[str, ...] = ("eng.1", "esp.1", "ger.1", "ita.1", "fra.1")
OUTCOMES: tuple[str, ...] = ("home", "draw", "away")

# Starting values, not tuned: used until a competition has enough stored matches of its own.
STARTING_HOME_GOALS = 1.5
STARTING_AWAY_GOALS = 1.2
MIN_COMPETITION_MATCHES = 50
MAX_GOALS = 10

GRID_K: tuple[float, ...] = (0.02, 0.04, 0.06, 0.08)
GRID_CARRY: tuple[float, ...] = (0.6, 0.8, 1.0)
GRID_PROMOTED_OFFSET: tuple[float, ...] = (0.0, 0.15, 0.30)
GRID_RHO: tuple[float, ...] = (0.0, -0.05, -0.10)

MIN_HOLDOUT_MATCHES = 1000
# One candidate and one pooled verdict, so 2 SE (40a used 2.5 for two candidates).
GATE_SE = 2.0

_PROBABILITY_FLOOR = 1e-6

SoccerVerdict = Literal["no candidate", "insufficient", "adopt", "reject"]


@dataclass(frozen=True)
class RatingParams:
    k: float
    carry: float
    promoted_offset: float
    rho: float


def rating_grid() -> tuple[RatingParams, ...]:
    """The 108 grid points in pick order; a development tie goes to the earlier point."""
    return tuple(
        RatingParams(k, carry, offset, rho)
        for k, carry, offset, rho in product(GRID_K, GRID_CARRY, GRID_PROMOTED_OFFSET, GRID_RHO)
    )


def three_way_log_loss(probs: Sequence[float], outcome: int) -> float:
    """`-log p(actual)`, with `outcome` an index into OUTCOMES."""
    if len(probs) != len(OUTCOMES):
        raise ValueError(f"expected {len(OUTCOMES)} probabilities, got {len(probs)}")
    if not 0 <= outcome < len(OUTCOMES):
        raise ValueError(f"unknown outcome index {outcome}")
    return -log(max(probs[outcome], _PROBABILITY_FLOOR))


def paired_three_way_difference(
    candidate: Sequence[Sequence[float]],
    baseline: Sequence[Sequence[float]],
    outcomes: Sequence[int],
) -> PairedDifference:
    """Mean per-match (candidate minus baseline) log loss and its standard error; negative favors the candidate."""
    if not outcomes or not (len(candidate) == len(baseline) == len(outcomes)):
        raise ValueError("paired_three_way_difference needs equal, non-empty inputs")
    diffs = [
        three_way_log_loss(c, o) - three_way_log_loss(b, o)
        for c, b, o in zip(candidate, baseline, outcomes)
    ]
    n = len(diffs)
    mean = sum(diffs) / n
    if n < 2:
        return PairedDifference(n, mean, None)
    variance = sum((d - mean) ** 2 for d in diffs) / (n - 1)
    return PairedDifference(n, mean, sqrt(variance / n))


def development_gate(model_weight: float, model_weight_se: float) -> bool:
    """The holdout is read only when the development fit gives the model a weight clearly above zero."""
    return model_weight - GATE_SE * model_weight_se > 0


def soccer_adoption_verdict(
    gate_passed: bool, holdout_matches: int, diff: PairedDifference | None,
) -> SoccerVerdict:
    """Below the floor no loss is computed, so `diff` may be None there and only there."""
    if not gate_passed:
        return "no candidate"
    if holdout_matches < MIN_HOLDOUT_MATCHES:
        return "insufficient"
    if diff is None or diff.n != holdout_matches or diff.standard_error is None:
        raise ValueError("a scored holdout verdict needs its paired difference over every holdout match")
    return "adopt" if diff.mean + GATE_SE * diff.standard_error < 0 else "reject"
