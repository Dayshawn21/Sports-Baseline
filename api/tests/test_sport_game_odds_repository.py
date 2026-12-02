import asyncio
import json
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_odds import GameMarket
from app.repositories.sport_game_odds import insert_snapshot

MARKET = GameMarket("spread", -3.5, "home", "away", -110, -110, 0.5, 0.5, {"key": "spreads"})


class _Result:
    def __init__(self, result_id: int | None) -> None:
        self.result_id = result_id

    def scalar_one_or_none(self) -> int | None:
        return self.result_id


class _RecordingSession:
    def __init__(self, result_id: int | None = 501) -> None:
        self.result_id = result_id
        self.statement = ""
        self.params: dict[str, object] = {}

    async def execute(self, statement: object, params: dict[str, object]) -> _Result:
        self.statement = str(statement)
        self.params = params
        return _Result(self.result_id)


def _write(session: _RecordingSession, sport: str = "nba", game_types: tuple[str, ...] = ("REG", "PIN", "PST"), **kwargs: object) -> int | None:
    return asyncio.run(insert_snapshot(
        cast(AsyncSession, session), sport, 7, "the_odds_api_us", "draftkings", MARKET, game_types=game_types, **kwargs,
    ))


@pytest.mark.parametrize(("sport", "game_types"), [
    ("nfl", ("REG",)), ("nba", ("REG", "PIN", "PST")), ("nhl", ("REG", "PST")),
])
def test_every_sport_writes_through_the_same_eligibility_guard(sport: str, game_types: tuple[str, ...]) -> None:
    session = _RecordingSession()
    assert _write(session, sport, game_types) == 501
    assert session.params == {
        "sport": sport, "game_id": 7, "provider": "the_odds_api_us", "book": "draftkings",
        "game_types": list(game_types), "market": "spread", "line": -3.5,
        "first_side": "home", "second_side": "away", "first_odds": -110, "second_odds": -110,
        "first_market_prob": 0.5, "second_market_prob": 0.5,
        "draw_odds": None, "draw_market_prob": None,
        "raw_json": json.dumps({"key": "spreads"}, allow_nan=False),
    }
    sql = session.statement
    assert "INSERT INTO sport_game_odds (" in sql
    assert "FROM sport_games g" in sql
    assert "g.id = :game_id AND g.sport = :sport" in sql
    assert "g.game_type = ANY(:game_types) AND g.status = 'scheduled'" in sql
    assert "g.start_utc > statement_timestamp()" in sql
    assert "CAST(:raw_json AS jsonb), statement_timestamp()" in sql
    assert "UPDATE" not in sql and "DELETE" not in sql


def test_a_three_way_moneyline_writes_its_draw_columns() -> None:
    session = _RecordingSession()
    three_way = GameMarket("moneyline_3way", None, "home", "away", 150, 190, 0.382, 0.329, {"key": "h2h"}, 230, 0.289)
    asyncio.run(insert_snapshot(
        cast(AsyncSession, session), "nhl", 7, "the_odds_api_us", "draftkings", three_way, game_types=("REG",),
    ))
    assert (session.params["draw_odds"], session.params["draw_market_prob"]) == (230, 0.289)
    assert (session.params["market"], session.params["line"]) == ("moneyline_3way", None)
    assert ":draw_odds, :draw_market_prob" in session.statement


def test_a_game_no_longer_eligible_returns_none() -> None:
    assert _write(_RecordingSession(result_id=None)) is None


def test_event_id_joins_raw_json_without_changing_the_market() -> None:
    session = _RecordingSession()
    _write(session, "nhl", ("REG", "PST"), event_id=1001)
    assert json.loads(str(session.params["raw_json"])) == {"key": "spreads", "event_id": 1001}
    assert "event_id" not in MARKET.raw_market


@pytest.mark.parametrize("book", ["pinnacle", "Bet365", "", "draft_kings"])
def test_a_book_outside_the_allowed_set_never_reaches_the_database(book: str) -> None:
    session = _RecordingSession()
    with pytest.raises(ValueError, match="book"):
        asyncio.run(insert_snapshot(
            cast(AsyncSession, session), "nhl", 7, "odds_api_io", book, MARKET,
            game_types=("REG", "PST"), books=("draftkings", "fanduel", "bet365"),
        ))
    assert session.statement == ""


def test_an_unknown_provider_never_reaches_the_database() -> None:
    session = _RecordingSession()
    with pytest.raises(ValueError, match="provider"):
        asyncio.run(insert_snapshot(
            cast(AsyncSession, session), "nba", 7, "made_up", "draftkings", MARKET, game_types=("REG",),
        ))
    assert session.statement == ""
