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

import numpy as np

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
# Same floor as `outcome_blend.log_linear_pool`, so the fit and the served pool see the same inputs.
_POOL_INPUT_FLOOR = 1e-6
_NEWTON_TOLERANCE = 1e-10
_NEWTON_MAX_ITERATIONS = 50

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


@dataclass(frozen=True)
class PoolRow:
    market: tuple[float, float, float]
    model: tuple[float, float, float]
    outcome: int


@dataclass(frozen=True)
class PoolFit:
    n: int
    market_weight: float
    model_weight: float
    market_se: float
    model_se: float


def fit_pool_weights(rows: Sequence[PoolRow]) -> PoolFit:
    """Maximum-likelihood `a` and `b` for `log_linear_pool(market, model, a, b)`, by Newton's method.

    The pool is a conditional logit with features log market and log model per
    outcome, so the information matrix is the summed covariance of those features.
    """
    if len(rows) < 3:
        raise ValueError(f"too few rows to fit ({len(rows)})")
    if any(not 0 <= r.outcome < len(OUTCOMES) for r in rows):
        raise ValueError("every row needs an outcome index into OUTCOMES")
    features = np.log(np.maximum(np.array([[r.market, r.model] for r in rows], dtype=float), _POOL_INPUT_FLOOR))
    features = features.transpose(0, 2, 1)
    chosen = features[np.arange(len(rows)), [r.outcome for r in rows]]
    beta = np.array([1.0, 0.0])
    information = np.eye(2)
    for _ in range(_NEWTON_MAX_ITERATIONS):
        scores = features @ beta
        probs = np.exp(scores - scores.max(axis=1, keepdims=True))
        probs /= probs.sum(axis=1, keepdims=True)
        expected = np.einsum("no,nof->nf", probs, features)
        centered = features - expected[:, None, :]
        information = np.einsum("no,nof,nog->fg", probs, centered, centered)
        step = np.linalg.solve(information, (chosen - expected).sum(axis=0))
        beta = beta + step
        if np.max(np.abs(step)) < _NEWTON_TOLERANCE:
            break
    se = np.sqrt(np.diag(np.linalg.inv(information)))
    return PoolFit(len(rows), float(beta[0]), float(beta[1]), float(se[0]), float(se[1]))


# Frozen from Step 5's development run on 2026-12-02, in their own commit. The gate failed
# (b -0.1114, SE 0.1028), so the verdict is "no candidate" and the holdout is never read.
SOCCER_RATING_PARAMS: RatingParams | None = RatingParams(k=0.02, carry=1.0, promoted_offset=0.30, rho=-0.10)
SOCCER_POOL_WEIGHTS: tuple[float, float] | None = (1.1930, -0.1114)
SOCCER_POOL_FIT_N: int | None = 3573
SOCCER_DEVELOPMENT_GATE_PASSED: bool | None = False
# The date of the one holdout run; once set, the harness refuses `--holdout`.
HOLDOUT_SPENT: str | None = None
