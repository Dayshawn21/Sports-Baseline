"""L2-penalized logistic regression around a fixed starting forecast (75).

logit(p) = offset + x @ beta, with no intercept, so swapping the players (negating x
and the offset) gives exactly 1 - p. With beta at zero the forecast is the offset's.
Pure math, no I/O. scikit-learn has no offset and stays out of the hosted API.
"""
from __future__ import annotations

import numpy as np

_TOLERANCE = 1e-10
_MAX_ITERATIONS = 100
_MAX_HALVINGS = 40


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return np.exp(-np.logaddexp(0.0, -z))


def _scales(x: np.ndarray) -> np.ndarray:
    # Root mean square, not standard deviation: centering would depend on which
    # player is listed first.
    scale = np.sqrt(np.mean(x**2, axis=0))
    return np.where(scale > 0, scale, 1.0)


def _check(x: np.ndarray, y: np.ndarray, offset: np.ndarray, c: float) -> None:
    if x.ndim != 2 or not len(x) or y.shape != (len(x),) or offset.shape != (len(x),):
        raise ValueError("x, y and offset need one row per match, and at least one match")
    if not (np.isfinite(x).all() and np.isfinite(offset).all()):
        raise ValueError("x and offset must be finite")
    if not np.isin(y, (0.0, 1.0)).all():
        raise ValueError("y must be 0 or 1")
    if not c > 0:
        raise ValueError("c must be positive")


def fit(x: np.ndarray, y: np.ndarray, offset: np.ndarray, c: float) -> np.ndarray:
    """Coefficients on x's own scale. `c` is scikit-learn's C: smaller stays nearer the offset."""
    _check(x, y, offset, c)
    scale = _scales(x)
    z = x / scale

    def objective(b: np.ndarray) -> float:
        eta = offset + z @ b
        return float(c * np.sum(np.logaddexp(0.0, eta) - y * eta) + 0.5 * b @ b)

    beta = np.zeros(z.shape[1])
    current = objective(beta)
    for _ in range(_MAX_ITERATIONS):
        p = _sigmoid(offset + z @ beta)
        gradient = c * z.T @ (p - y) + beta
        hessian = c * z.T @ (z * (p * (1 - p))[:, None]) + np.eye(len(beta))
        step = np.linalg.solve(hessian, gradient)
        if np.max(np.abs(step)) < _TOLERANCE:
            return (beta - step) / scale
        # A full Newton step can overshoot when the offsets are extreme.
        for _ in range(_MAX_HALVINGS):
            candidate = objective(beta - step)
            if candidate <= current + 1e-12 * abs(current):
                break
            step = step / 2
        beta = beta - step
        current = objective(beta)
    raise RuntimeError("logistic fit did not converge")


def predict(x: np.ndarray, beta: np.ndarray, offset: np.ndarray) -> np.ndarray:
    return _sigmoid(offset + x @ beta)
