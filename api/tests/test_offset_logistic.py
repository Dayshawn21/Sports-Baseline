"""The offset logistic solver, on synthetic data only (75)."""
from __future__ import annotations

import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression

from app.core.offset_logistic import fit, predict

TRUE_BETA = np.array([0.8, -0.05, 0.0])
# Inputs on very different scales, as Elo points and win rates are.
INPUT_SCALES = np.array([1.0, 20.0, 0.1])


def _sample(n: int, seed: int = 75) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 3)) * INPUT_SCALES
    offset = rng.normal(scale=0.9, size=n)
    p = 1 / (1 + np.exp(-(offset + x @ TRUE_BETA)))
    return x, (rng.random(n) < p).astype(float), offset


def test_recovers_known_coefficients_past_the_offset() -> None:
    x, y, offset = _sample(60_000)
    beta = fit(x, y, offset, c=1000.0)
    assert beta * INPUT_SCALES == pytest.approx(TRUE_BETA * INPUT_SCALES, abs=0.04)


def test_a_very_small_c_returns_the_offset_probability() -> None:
    x, y, offset = _sample(2_000)
    p = predict(x, fit(x, y, offset, c=1e-12), offset)
    assert p == pytest.approx(1 / (1 + np.exp(-offset)), abs=1e-6)


def test_swapping_the_players_gives_the_complement() -> None:
    x, y, offset = _sample(2_000)
    beta = fit(x, y, offset, c=0.1)
    assert predict(-x, beta, -offset) == pytest.approx(1 - predict(x, beta, offset), abs=1e-9)


def test_the_fit_does_not_depend_on_which_player_is_listed_first() -> None:
    x, y, offset = _sample(2_000)
    flip = np.random.default_rng(1).random(len(y)) < 0.5
    sign = np.where(flip, -1.0, 1.0)
    flipped = fit(x * sign[:, None], np.where(flip, 1 - y, y), offset * sign, c=0.1)
    assert flipped == pytest.approx(fit(x, y, offset, c=0.1), abs=1e-9)


@pytest.mark.parametrize("c", [0.001, 0.1, 1.0])
def test_a_zero_offset_fit_matches_scikit_learn(c: float) -> None:
    x, y, _ = _sample(3_000)
    scale = np.sqrt(np.mean(x**2, axis=0))
    reference = LogisticRegression(C=c, fit_intercept=False, tol=1e-10, max_iter=10_000).fit(x / scale, y)
    ours = fit(x, y, np.zeros(len(y)), c)
    assert ours * scale == pytest.approx(reference.coef_[0], abs=1e-4)


def test_rescaling_an_input_does_not_change_the_forecast() -> None:
    x, y, offset = _sample(2_000)
    wide = x * np.array([1.0, 1000.0, 1.0])
    p = predict(x, fit(x, y, offset, c=0.01), offset)
    assert predict(wide, fit(wide, y, offset, c=0.01), offset) == pytest.approx(p, abs=1e-9)


def test_an_all_zero_input_gets_no_weight() -> None:
    x, y, offset = _sample(500)
    x[:, 2] = 0.0
    assert fit(x, y, offset, c=1.0)[2] == 0.0


def test_perfectly_separated_results_still_converge() -> None:
    x = np.array([[-2.0], [-1.0], [1.0], [2.0]])
    beta = fit(x, np.array([0.0, 0.0, 1.0, 1.0]), np.zeros(4), c=1e4)
    assert np.isfinite(beta).all() and beta[0] > 0


def test_extreme_offsets_stay_finite() -> None:
    x, y, _ = _sample(200)
    offset = np.where(y > 0, -800.0, 800.0)
    beta = fit(x, y, offset, c=0.1)
    assert np.isfinite(beta).all()
    assert np.isfinite(predict(x, beta, offset)).all()


@pytest.mark.parametrize(("change", "message"), [
    ({"c": 0.0}, "c must be positive"),
    ({"y": np.array([0.0, 0.5])}, "0 or 1"),
    ({"x": np.array([[1.0], [np.nan]])}, "finite"),
    ({"offset": np.zeros(3)}, "one row per match"),
    ({"x": np.empty((0, 1)), "y": np.empty(0), "offset": np.empty(0)}, "one row per match"),
])
def test_bad_input_is_refused(change: dict[str, np.ndarray | float], message: str) -> None:
    inputs = {"x": np.array([[1.0], [2.0]]), "y": np.array([0.0, 1.0]), "offset": np.zeros(2), "c": 1.0}
    with pytest.raises(ValueError, match=message):
        fit(**{**inputs, **change})  # type: ignore[arg-type]
