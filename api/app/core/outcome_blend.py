"""Log-linear pooling of a market and a model over any number of outcomes.

The n-outcome form of the tennis 26d blend: with two outcomes and no intercept,
`p_i ∝ market_i ** a * model_i ** b` is exactly `logit p = a logit m + b logit q`.
Soccer fits its own weights on it; no clamp here, so callers decide any bounds.
"""
from __future__ import annotations

from collections.abc import Sequence
from math import exp, isfinite, log

_INPUT_FLOOR = 1e-6
_SUM_TOLERANCE = 1e-6


def _check(name: str, probs: Sequence[float]) -> None:
    if len(probs) < 2:
        raise ValueError(f"{name} needs at least two outcomes, got {len(probs)}")
    if not all(isfinite(p) and p >= 0 for p in probs):
        raise ValueError(f"{name} probabilities must be finite and non-negative")
    if abs(sum(probs) - 1.0) > _SUM_TOLERANCE:
        raise ValueError(f"{name} probabilities sum to {sum(probs)}, not 1")


def log_linear_pool(
    market: Sequence[float],
    model: Sequence[float] | None,
    market_weight: float,
    model_weight: float,
) -> tuple[float, ...]:
    """Pooled probabilities in the input's outcome order; the market alone when there is no model."""
    _check("market", market)
    if model is None:
        return tuple(market)
    _check("model", model)
    if len(model) != len(market):
        raise ValueError(f"market has {len(market)} outcomes but model has {len(model)}")
    scores = [
        market_weight * log(max(m, _INPUT_FLOOR)) + model_weight * log(max(q, _INPUT_FLOOR))
        for m, q in zip(market, model)
    ]
    top = max(scores)
    weights = [exp(score - top) for score in scores]
    total = sum(weights)
    return tuple(w / total for w in weights)
