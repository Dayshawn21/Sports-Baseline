import pytest

from app.core.game_odds import GameMarket, credit_gate
from app.core.nfl_odds import parse_game_markets
from app.core.nfl_odds_io import parse_io_game_markets
from app.core.nhl_odds import parse_nhl_game_markets


def test_credit_gate_never_spends_on_an_unknown_or_low_balance() -> None:
    assert credit_gate(None, 100) is False
    assert credit_gate(99, 100) is False
    assert credit_gate(100, 100) is True


def test_every_game_market_parser_returns_the_shared_type() -> None:
    the_odds_api = parse_game_markets(
        [{"key": "h2h", "outcomes": [{"name": "Dallas Cowboys", "price": -130}, {"name": "Chicago Bears", "price": 110}]}],
        True, "Dallas Cowboys", "Chicago Bears",
    )
    odds_api_io = parse_io_game_markets([{"name": "ML", "odds": [{"home": "1.60", "away": "2.39"}]}], True)
    nhl = parse_nhl_game_markets([{"name": "ML", "odds": [{"home": "1.60", "away": "2.39"}]}], True)
    for rows in (the_odds_api, odds_api_io, nhl):
        assert rows and all(type(row) is GameMarket for row in rows)


def test_a_three_way_moneyline_carries_the_draw() -> None:
    market = GameMarket("moneyline_3way", None, "home", "away", 150, 190, 0.382, 0.329, {}, 230, 0.289)
    assert (market.draw_odds, market.draw_market_prob) == (230, 0.289)


def test_two_way_markets_still_construct_without_a_draw() -> None:
    market = GameMarket("moneyline", None, "home", "away", -130, 110, 0.55, 0.45, {})
    assert (market.draw_odds, market.draw_market_prob) == (None, None)


@pytest.mark.parametrize(("market", "line", "draw_odds", "draw_prob"), [
    ("moneyline_3way", None, None, None),
    ("moneyline_3way", None, 230, None),
    ("moneyline_3way", 0.5, 230, 0.289),
    ("moneyline", None, 230, 0.289),
    ("total", 5.5, None, 0.289),
])
def test_draw_fields_belong_only_to_the_three_way_moneyline(market: str, line: float | None, draw_odds: int | None, draw_prob: float | None) -> None:
    with pytest.raises(ValueError):
        GameMarket(market, line, "home", "away", 150, 190, 0.382, 0.329, {}, draw_odds, draw_prob)
