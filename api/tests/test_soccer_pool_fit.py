from math import log

import numpy as np
import pytest

from app.core.outcome_blend import log_linear_pool
from app.core.soccer_rating_backtest import PoolRow, fit_pool_weights


def _vector(rng: np.random.Generator) -> tuple[float, float, float]:
    raw = rng.dirichlet((4.0, 2.5, 3.0))
    return float(raw[0]), float(raw[1]), float(raw[2])


def _rows(n: int, market_weight: float, model_weight: float, seed: int) -> list[PoolRow]:
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n):
        market, model = _vector(rng), _vector(rng)
        pooled = log_linear_pool(market, model, market_weight, model_weight)
        rows.append(PoolRow(market, model, int(rng.choice(3, p=pooled))))
    return rows


def _log_likelihood(rows: list[PoolRow], a: float, b: float) -> float:
    return sum(log(log_linear_pool(r.market, r.model, a, b)[r.outcome]) for r in rows)


def test_recovers_known_weights():
    fit = fit_pool_weights(_rows(20000, 1.0, 0.4, seed=7))
    assert fit.n == 20000
    assert abs(fit.market_weight - 1.0) < 3 * fit.market_se
    assert abs(fit.model_weight - 0.4) < 3 * fit.model_se
    assert fit.model_se < 0.05


def test_a_noise_model_gets_a_weight_near_zero():
    fit = fit_pool_weights(_rows(20000, 1.0, 0.0, seed=11))
    assert abs(fit.model_weight) < 3 * fit.model_se


def test_returned_weights_maximize_the_log_linear_pool_likelihood():
    rows = _rows(3000, 0.9, 0.3, seed=3)
    fit = fit_pool_weights(rows)
    best = _log_likelihood(rows, fit.market_weight, fit.model_weight)
    for da, db in ((0.02, 0), (-0.02, 0), (0, 0.02), (0, -0.02)):
        assert best > _log_likelihood(rows, fit.market_weight + da, fit.model_weight + db)


def test_refuses_fewer_than_three_rows():
    rows = _rows(2, 1.0, 0.0, seed=1)
    with pytest.raises(ValueError):
        fit_pool_weights(rows)


def test_refuses_an_unknown_outcome():
    row = PoolRow((0.5, 0.3, 0.2), (0.4, 0.3, 0.3), 3)
    with pytest.raises(ValueError):
        fit_pool_weights([row, row, row])
