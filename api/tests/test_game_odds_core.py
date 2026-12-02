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
