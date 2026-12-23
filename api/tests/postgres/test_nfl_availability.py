"""NFL depth and injury SQL: who counts as out ahead, and which report a QB's status comes from."""
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nfl_qb_change import QbInjury
from app.repositories import nfl
from tests.postgres.seed import START, add_team

pytestmark = pytest.mark.anyio


async def _player(db: AsyncSession, name: str, position: str) -> int:
    row = await db.execute(text("""
        INSERT INTO sport_players (sport, source_player_id, name, position)
        VALUES ('nfl', :name, :name, :position) RETURNING id
    """), {"name": name, "position": position})
    return row.scalar_one()


async def _chart(db: AsyncSession, player: int, team: int, position: str, rank: int) -> None:
    await db.execute(text("""
        INSERT INTO nfl_player_depth_charts (player_id, season, week, team_id, position, depth_rank, snapshot_at)
        VALUES (:player, 2026, 2, :team, :position, :rank, :at)
    """), {"player": player, "team": team, "position": position, "rank": rank, "at": START})


async def _report(db: AsyncSession, player: int, team: int, status: str, *, season: int = 2026, week: int = 2) -> None:
    await db.execute(text("""
        INSERT INTO nfl_player_injuries (player_id, season, week, team_id, report_status)
        VALUES (:player, :season, :week, :team, :status)
    """), {"player": player, "season": season, "week": week, "team": team, "status": status})


async def test_only_out_teammates_ahead_at_the_position_move_a_player_up(db: AsyncSession) -> None:
    team, other = await add_team(db, "nfl", "HOM"), await add_team(db, "nfl", "AWY")
    chart = (("wr1", team, "WR", 1, "Out"), ("wr2", team, "WR", 2, "Questionable"), ("wr3", team, "WR", 3, "Out"),
             ("wr4", team, "WR", 4, None), ("te2", team, "TE", 2, None), ("rival", other, "WR", 2, None))
    for name, side, position, rank, status in chart:
        player = await _player(db, name, position)
        await _chart(db, player, side, position, rank)
        if status:
            await _report(db, player, side, status)

    rows = await nfl.get_week_depth_rows(db, 2026, 2)

    assert {row["player_name"]: (row["active_depth_rank"], row["out_ahead"]) for row in rows} == {
        "wr1": (None, []), "wr2": (1, ["wr1"]), "wr3": (None, ["wr1"]), "wr4": (2, ["wr1", "wr3"]),
        "te2": (2, []), "rival": (2, []),
    }


async def test_a_qb_status_comes_from_the_teams_latest_report_so_far(db: AsyncSession) -> None:
    team = await add_team(db, "nfl", "HOM")
    starter, backup, wideout = [await _player(db, name, position) for name, position in (
        ("starter", "QB"), ("backup", "QB"), ("wideout", "WR"),
    )]
    await _report(db, starter, team, "Out", week=1)
    await _report(db, backup, team, "Questionable", week=2)
    await _report(db, wideout, team, "Out", week=2)
    await _report(db, starter, team, "Out", week=3)
    await _report(db, starter, team, "Out", season=2025, week=2)

    assert await nfl.get_week_team_qb_injuries(db, 2026, 2) == {team: {backup: QbInjury(week=2, status="Questionable")}}
