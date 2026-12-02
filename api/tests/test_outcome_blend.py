"""The n-outcome pool soccer's ensemble will fit; with two outcomes it is the tennis 26d blend."""
import pytest

from app.core.outcome_blend import log_linear_pool
from app.core.tennis_market_blend import BlendCoefficients, market_anchored_prob

MARKET = (0.45, 0.28, 0.27)
MODEL = (0.40, 0.30, 0.30)


def test_the_pool_sums_to_one():
    assert sum(log_linear_pool(MARKET, MODEL, 1.1, 0.3)) == pytest.approx(1.0)


def test_no_model_leaves_the_market_alone():
    assert log_linear_pool(MARKET, None, 1.1, 0.3) == pytest.approx(MARKET)


def test_a_unit_market_weight_and_zero_model_weight_return_the_market():
    assert log_linear_pool(MARKET, MODEL, 1.0, 0.0) == pytest.approx(MARKET)


@pytest.mark.parametrize("market, model", [(0.62, 0.55), (0.30, 0.41), (0.5, 0.5)])
def test_two_outcomes_reproduce_the_tennis_log_odds_blend(market, model):
    coefs = BlendCoefficients(market=1.139189, elo=-0.078181)
    first, second = log_linear_pool((market, 1 - market), (model, 1 - model), coefs.market, coefs.elo)
    assert first == pytest.approx(market_anchored_prob(coefs, market, model))
    assert second == pytest.approx(1 - first)


def test_permuting_outcomes_permutes_the_result():
    home, draw, away = log_linear_pool(MARKET, MODEL, 1.1, 0.3)
    assert log_linear_pool(MARKET[::-1], MODEL[::-1], 1.1, 0.3) == pytest.approx((away, draw, home))


@pytest.mark.parametrize("market, model", [
    (MARKET, (0.5, 0.5)),
    ((1.0,), (1.0,)),
    ((0.5, 0.3, 0.1), MODEL),
    (MARKET, (0.5, 0.3, 0.3)),
])
def test_mismatched_short_or_unnormalised_vectors_raise(market, model):
    with pytest.raises(ValueError):
        log_linear_pool(market, model, 1.0, 0.5)


@pytest.mark.parametrize("bad", [
    (float("nan"), 0.5, 0.5),
    (float("inf"), 0.5, 0.5),
    (-0.2, 0.6, 0.6),
])
def test_non_finite_or_negative_entries_raise(bad):
    with pytest.raises(ValueError):
        log_linear_pool(bad, MODEL, 1.0, 0.5)
    with pytest.raises(ValueError):
        log_linear_pool(MARKET, bad, 1.0, 0.5)
