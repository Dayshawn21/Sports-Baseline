from datetime import datetime, timedelta, timezone

import pytest

from app.core.game_odds import THREE_WAY_MONEYLINE
from app.core.pinnodds_soccer import (
    BoardMatch, match_soccer_game, parse_board, three_way_market,
)

KICKOFF = datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)


def _event(**overrides: object) -> dict[str, object]:
    event: dict[str, object] = {
        "event_id": 1001, "league_id": 1980, "parent_id": None, "event_type": "prematch",
        "home": "Man United", "away": "Nottingham Forest", "starts": "2026-12-05T15:00:00Z",
        "periods": {
            "num_0": {"description": "Game", "money_line": {"home": 2.0, "draw": 3.5, "away": 4.0}},
            "num_1": {"money_line": {"home": 2.8, "draw": 2.1, "away": 4.5}},
        },
    }
    event.update(overrides)
    return event


def _match(**overrides: object) -> BoardMatch:
    values: dict[str, object] = {
        "event_id": 1001, "league_id": 1980, "competition": "eng.1", "home": "Man United",
        "away": "Nottingham Forest", "start": KICKOFF, "home_price": 2.0, "draw_price": 3.5, "away_price": 4.0,
    }
    values.update(overrides)
    return BoardMatch(**values)


def _game(game_id: int = 7, **overrides: object) -> dict[str, object]:
    game: dict[str, object] = {
        "game_id": game_id, "competition": "eng.1", "start_utc": KICKOFF,
        "home_team": "360", "away_team": "393",
    }
    game.update(overrides)
    return game


def test_parent_event_in_a_top_five_league_becomes_a_match() -> None:
    matches, skips = parse_board({"events": [_event()]})
    assert matches == [_match()]
    assert not skips


@pytest.mark.parametrize(("event", "reason"), [
    (_event(league_id=5487), "other_league"),
    (_event(parent_id=1001), "child_event"),
    (_event(event_type="live"), "not_prematch"),
    (_event(event_id="x"), "malformed_event"),
    (_event(home=None), "malformed_event"),
    (_event(starts="2026-12-05 15:00"), "malformed_event"),
    (_event(periods={"num_0": {"money_line": {"home": 2.0, "draw": None, "away": 4.0}}}), "no_three_way"),
    (_event(periods={"num_0": {"money_line": {"home": 2.0, "draw": 1.0, "away": 4.0}}}), "no_three_way"),
    (_event(periods={"num_0": {"money_line": {"home": True, "draw": 3.5, "away": 4.0}}}), "no_three_way"),
    (_event(periods={}), "no_three_way"),
])
def test_skipped_events_are_counted(event: dict[str, object], reason: str) -> None:
    matches, skips = parse_board({"events": [event]})
    assert matches == []
    assert skips == {reason: 1}


@pytest.mark.parametrize("payload", [None, [], {"events": None}, {"events": "x"}])
def test_a_malformed_board_parses_to_nothing(payload: object) -> None:
    assert parse_board(payload) == ([], {})


def test_three_way_market_devigs_home_draw_away() -> None:
    market = three_way_market(_match())
    assert market.market == THREE_WAY_MONEYLINE
    assert market.line is None
    assert (market.first_side, market.second_side) == ("home", "away")
    assert (market.first_odds, market.draw_odds, market.second_odds) == (100, 250, 300)
    total = 1 / 2.0 + 1 / 3.5 + 1 / 4.0
    assert market.first_market_prob == pytest.approx((1 / 2.0) / total)
    assert market.draw_market_prob == pytest.approx((1 / 3.5) / total)
    assert market.first_market_prob + market.draw_market_prob + market.second_market_prob == pytest.approx(1.0)
    assert market.raw_market == {
        "period": "num_0", "league_id": 1980, "money_line": {"home": 2.0, "draw": 3.5, "away": 4.0},
    }


def test_match_finds_the_one_stored_game() -> None:
    assert match_soccer_game(_match(), [_game(), _game(8, home_team="382")]) == (7, "matched")


def test_match_allows_a_kickoff_inside_the_window() -> None:
    game = _game(start_utc=KICKOFF + timedelta(hours=5, minutes=59))
    assert match_soccer_game(_match(), [game]) == (7, "matched")


@pytest.mark.parametrize(("match", "games", "reason"), [
    (_match(home="Real Mallorca B"), [_game()], "unmapped_team"),
    (_match(), [_game(home_team="393", away_team="360")], "home_away_reversed"),
    (_match(), [_game(competition="esp.1")], "no_stored_game"),
    (_match(), [_game(start_utc=KICKOFF + timedelta(hours=7))], "no_stored_game"),
    (_match(), [_game(7), _game(8)], "ambiguous_game"),
    (_match(), [], "no_stored_game"),
])
def test_match_reasons(match: BoardMatch, games: list[dict[str, object]], reason: str) -> None:
    assert match_soccer_game(match, games) == (None, reason)
