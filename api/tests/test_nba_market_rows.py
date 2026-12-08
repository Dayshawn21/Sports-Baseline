"""Run NBA's latest-market read over fixed rows: the pre-tip cutoff applies before the book is chosen."""
import asyncio
from collections.abc import Iterator
from typing import cast

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import TextClause

from app.repositories import nba

TIP = "2026-11-21T00:00:00+00:00"
BEFORE = "2026-11-20T23:55:00+00:00"
AFTER = "2026-11-21T00:01:00+00:00"
EARLY = "2026-11-20T18:00:00+00:00"


class _Session:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    async def execute(self, statement: TextClause, params: dict[str, object] | None = None) -> CursorResult:
        return self.connection.execute(statement, params or {})


@pytest.fixture
def session() -> Iterator[_Session]:
    engine = create_engine("sqlite://")
    with engine.connect() as connection:
        connection.execute(text("CREATE TABLE sport_games (id INTEGER, sport TEXT, start_utc TEXT)"))
        connection.execute(text("""CREATE TABLE sport_game_odds (id INTEGER, sport TEXT, provider TEXT, game_id INTEGER,
            book TEXT, market TEXT, line NUMERIC, first_side TEXT, first_odds INTEGER, second_odds INTEGER,
            first_market_prob NUMERIC, fetched_at TEXT)"""))
        connection.execute(text("INSERT INTO sport_games VALUES (1, 'nba', :tip), (2, 'nba', NULL), (3, 'nhl', :tip)"), {"tip": TIP})
        yield _Session(connection)
    engine.dispose()


def _odds(session: _Session, row_id: int, **overrides: object) -> None:
    row = {
        "id": row_id, "sport": "nba", "provider": "the_odds_api_us", "game_id": 1, "book": "draftkings",
        "market": "moneyline", "line": None, "first_side": "home", "first_odds": -150, "second_odds": 130,
        "first_market_prob": 0.58, "fetched_at": BEFORE, **overrides,
    }
    session.connection.execute(text(
        f"INSERT INTO sport_game_odds ({', '.join(row)}) VALUES ({', '.join(':' + key for key in row)})"
    ), row)


def _latest(session: _Session, game_ids: list[int]) -> list[dict[str, object]]:
    return asyncio.run(nba.get_latest_market_rows(cast(AsyncSession, session), game_ids))


def test_a_post_tip_quote_does_not_hide_the_last_pre_tip_quote(session: _Session) -> None:
    _odds(session, 1, fetched_at=BEFORE, first_market_prob=0.58)
    _odds(session, 2, fetched_at=AFTER, first_market_prob=0.71)
    rows = _latest(session, [1])
    assert [(row["fetched_at"], float(cast(float, row["first_market_prob"]))) for row in rows] == [(BEFORE, 0.58)]


def test_a_post_tip_draftkings_quote_does_not_hide_another_books_pre_tip_quote(session: _Session) -> None:
    _odds(session, 1, fetched_at=AFTER)
    _odds(session, 2, book="fanduel", fetched_at=EARLY)
    assert [row["book"] for row in _latest(session, [1])] == ["fanduel"]


def test_draftkings_still_leads_among_pre_tip_quotes(session: _Session) -> None:
    _odds(session, 1, book="fanduel", fetched_at=BEFORE)
    _odds(session, 2, fetched_at=EARLY)
    assert [row["book"] for row in _latest(session, [1])] == ["draftkings"]


@pytest.mark.parametrize("bad", [
    {"fetched_at": TIP}, {"sport": "nhl"}, {"provider": "odds_api_io"}, {"book": "DraftKings"}, {"game_id": 3},
])
def test_ineligible_rows_are_left_out(session: _Session, bad: dict[str, object]) -> None:
    _odds(session, 1, **bad)
    assert _latest(session, [1, 3]) == []


def test_a_game_without_a_tip_time_keeps_its_latest_price(session: _Session) -> None:
    _odds(session, 1, game_id=2, fetched_at=AFTER)
    assert len(_latest(session, [2])) == 1


def test_no_game_ids_reads_nothing(session: _Session) -> None:
    assert _latest(session, []) == []
