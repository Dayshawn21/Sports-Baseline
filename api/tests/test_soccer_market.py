from datetime import datetime, timedelta, timezone

import pytest

from app.core.soccer_market import ThreeWayPrices, price_history_steps, three_way_prices

T0 = datetime(2026, 11, 28, 6, 0, tzinfo=timezone.utc)


def _row(first_side: str = "home", **overrides: object) -> dict[str, object]:
    return {
        "market": "moneyline_3way", "first_side": first_side,
        "first_odds": 120, "draw_odds": 250, "second_odds": 210,
        "first_market_prob": 0.44, "draw_market_prob": 0.27, "second_market_prob": 0.29,
        "fetched_at": T0, **overrides,
    }


def test_a_home_first_row_keeps_its_order() -> None:
    assert three_way_prices(_row()) == ThreeWayPrices(120, 250, 210, 0.44, 0.27, 0.29)


def test_an_away_first_row_is_swapped_to_home_draw_away() -> None:
    assert three_way_prices(_row("away")) == ThreeWayPrices(210, 250, 120, 0.29, 0.27, 0.44)


def test_oriented_probabilities_still_sum_to_one() -> None:
    prices = three_way_prices(_row("away"))
    assert prices.home_probability + prices.draw_probability + prices.away_probability == pytest.approx(1.0)


def test_a_two_way_row_is_a_data_error() -> None:
    with pytest.raises(ValueError):
        three_way_prices(_row(market="moneyline"))


@pytest.mark.parametrize("column", ["draw_odds", "draw_market_prob"])
def test_a_missing_draw_is_a_data_error(column: str) -> None:
    with pytest.raises(ValueError):
        three_way_prices(_row(**{column: None}))


def test_an_unknown_first_side_is_a_data_error() -> None:
    with pytest.raises(ValueError):
        three_way_prices(_row("over"))


def test_unchanged_snapshots_collapse_to_the_first() -> None:
    rows = [_row(fetched_at=T0 + timedelta(hours=6 * hour)) for hour in range(3)]
    steps = price_history_steps(rows)
    assert len(steps) == 1
    assert steps[0].fetched_at == T0


def test_a_change_in_any_price_starts_a_step() -> None:
    rows = [
        _row(),
        _row(fetched_at=T0 + timedelta(hours=6)),
        _row(fetched_at=T0 + timedelta(hours=12), draw_odds=240),
        _row(fetched_at=T0 + timedelta(hours=18), draw_odds=240),
        _row("away", fetched_at=T0 + timedelta(hours=24), first_odds=200, draw_odds=240, second_odds=125),
    ]
    steps = price_history_steps(rows)
    assert [step.fetched_at for step in steps] == [T0, T0 + timedelta(hours=12), T0 + timedelta(hours=24)]
    assert [step.prices.draw_odds for step in steps] == [250, 240, 240]
    assert steps[-1].prices.home_odds == 125


def test_an_empty_history_has_no_steps() -> None:
    assert price_history_steps([]) == []
