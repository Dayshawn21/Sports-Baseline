"""Each NBA, NHL and shared prop read puts every selected column in the field that carries its name."""
import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import nba, nhl, sport_props
from tests.helpers.select_rows import SelectSession

OPENED = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
FETCHED = datetime(2026, 12, 21, 23, 0, tzinfo=UTC)

Read = Callable[[AsyncSession], Awaitable[object]]


def _read(call: Read, *responses: list[dict[str, object]]) -> object:
    async def run() -> object:
        return await call(cast(AsyncSession, SelectSession(*responses)))

    return asyncio.run(run())


@pytest.mark.parametrize("read", [nba.get_player_candidates, nhl.get_player_candidates], ids=["nba", "nhl"])
def test_player_candidates(read: Read) -> None:
    row = {"p.id": 7, "p.name": "Sam Example", "t.team_code": "BOS", "p.position": "C"}

    assert _read(read, [row]) == [(7, "Sam Example", "BOS", "C")]


def test_nba_player() -> None:
    row = {"p.id": 7, "p.name": "Sam Example", "p.position": "C", "t.team_code": "BOS"}

    assert _read(lambda db: nba.get_player(db, 7), [row]) == {
        "player_id": 7, "name": "Sam Example", "position": "C", "team": "BOS",
    }
    assert _read(lambda db: nba.get_player(db, 7), []) is None


def test_nba_line_history() -> None:
    row = {"p.market": "total", "p.book": "fanduel", "p.line": Decimal("228.5"), "p.fetched_at": FETCHED}

    assert _read(lambda db: nba.get_game_line_history(db, 52), [row]) == [
        {"market": "total", "book": "fanduel", "line": 228.5, "fetched_at": FETCHED},
    ]


def test_nba_line_movement_keeps_open_and_current_apart() -> None:
    row = {
        "game_id": 52, "market": "spread", "book": "draftkings",
        "MAX(line) FILTER (WHERE from_open = 1)": Decimal("-2.5"),
        "MAX(fetched_at) FILTER (WHERE from_open = 1)": OPENED,
        "MAX(line) FILTER (WHERE from_current = 1)": Decimal("-4.5"),
        "MAX(fetched_at) FILTER (WHERE from_current = 1)": FETCHED,
    }

    assert _read(lambda db: nba.get_line_movement(db, [52]), [row]) == [{
        "game_id": 52, "market": "spread", "book": "draftkings", "open_line": -2.5, "open_fetched_at": OPENED,
        "current_line": -4.5, "current_fetched_at": FETCHED,
    }]


def test_nba_prop_line_counts() -> None:
    row = {"l.game_id": 52, "COUNT(DISTINCT (l.provider, l.provider_prop_id))": 140}

    assert _read(lambda db: nba.get_prop_line_counts(db, [52]), [row]) == {52: 140}


def test_nba_teammate_rows() -> None:
    row = {"s.player_id": 7, "first_date": date(2026, 10, 22), "played": [52, 53]}

    assert _read(lambda db: nba.get_teammate_rows(db, [7], "BOS", [52, 53], date(2026, 12, 21)), [row]) == {
        7: (date(2026, 10, 22), {52, 53}),
    }


def test_nba_week_game_ids() -> None:
    assert _read(lambda db: nba.get_week_game_ids(db, 2026, [9]), [{"id": 52, "week": 9}]) == {52: 9}


def test_nba_week_progress_is_scheduled_then_completed() -> None:
    row = {"week": 9, "COUNT(*)": 50, "COUNT(*) FILTER (WHERE status = 'completed')": 31}

    assert _read(lambda db: nba.get_week_progress(db, 2026, [9]), [row]) == {9: (50, 31)}


def test_lines_for_relink_keep_the_stored_and_provider_odds_types_apart() -> None:
    row = {
        "id": 900, "raw_json ->> 'player_name'": "Sam Example", "raw_json ->> 'player_team'": "BOS",
        "raw_json ->> 'player_position'": "C", "start_time": FETCHED, "player_id": 7, "game_id": 52,
        "odds_type": None, "raw_json -> 'source' -> 'attributes' ->> 'odds_type'": "demon",
    }

    assert _read(lambda db: sport_props.get_lines_for_relink(db, "nba"), [row]) == [{
        "id": 900, "player_name": "Sam Example", "player_team": "BOS", "player_position": "C", "start_time": FETCHED,
        "player_id": 7, "game_id": 52, "odds_type": None, "provider_odds_type": "demon",
    }]
