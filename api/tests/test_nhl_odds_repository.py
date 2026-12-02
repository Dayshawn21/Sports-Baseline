import asyncio
from datetime import UTC, datetime, timedelta, timezone
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import TextClause

from app.repositories.nhl import get_upcoming_games

NOW = datetime(2026, 10, 23, 20, tzinfo=UTC)


class _Result:
    def __init__(self, rows: list[dict[str, object]], result_id: int | None) -> None:
        self.rows = rows
        self.result_id = result_id

    def mappings(self) -> list[dict[str, object]]:
        return self.rows

    def scalar_one_or_none(self) -> int | None:
        return self.result_id


class _RecordingSession:
    def __init__(self, rows: list[dict[str, object]] | None = None, result_id: int | None = None) -> None:
        self.rows = rows or []
        self.result_id = result_id
        self.statement = ""
        self.params: dict[str, object] = {}

    async def execute(self, statement: TextClause, params: dict[str, object]) -> _Result:
        self.statement = " ".join(str(statement).split())
        self.params = params
        return _Result(self.rows, self.result_id)


def test_upcoming_games_use_aware_utc_bounds_and_nhl_scheduled_reg_pst_only() -> None:
    rows = [{"game_id": 7, "start_utc": NOW + timedelta(hours=4), "home_team": "MTL", "away_team": "CHI"}]
    session = _RecordingSession(rows)
    local_now = NOW.astimezone(timezone(timedelta(hours=-5)))

    assert asyncio.run(get_upcoming_games(cast(AsyncSession, session), now=local_now)) == rows

    assert session.params == {"now": NOW, "until": NOW + timedelta(days=2)}
    assert session.params["now"].tzinfo is UTC
    for guard in (
        "g.sport = 'nhl'", "home.sport = 'nhl'", "away.sport = 'nhl'",
        "g.game_type IN ('REG', 'PST')", "g.status = 'scheduled'",
        "g.start_utc > :now", "g.start_utc <= :until", "ORDER BY g.start_utc, g.id",
    ):
        assert guard in session.statement


@pytest.mark.parametrize("days", [0, -1, 15, True, 1.5])
def test_invalid_window_fails_before_querying(days: int) -> None:
    session = _RecordingSession()
    with pytest.raises(ValueError, match="days_ahead"):
        asyncio.run(get_upcoming_games(cast(AsyncSession, session), days, now=NOW))
    assert session.statement == ""


def test_naive_reference_fails_before_querying() -> None:
    session = _RecordingSession()
    with pytest.raises(ValueError, match="timezone-aware"):
        asyncio.run(get_upcoming_games(cast(AsyncSession, session), now=NOW.replace(tzinfo=None)))
    assert session.statement == ""


@pytest.mark.parametrize("days", [1, 14])
def test_window_boundaries_and_empty_results(days: int) -> None:
    session = _RecordingSession()
    assert asyncio.run(get_upcoming_games(cast(AsyncSession, session), days, now=NOW)) == []
    assert session.params["until"] == NOW + timedelta(days=days)
