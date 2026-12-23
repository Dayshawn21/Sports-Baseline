"""NFL matchup context SQL: who counts as having played, and when a team total is trustworthy."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import nfl
from tests.postgres.seed import START, add_game, add_team

pytestmark = pytest.mark.anyio


@dataclass(frozen=True)
class Week:
    game: nfl.NflContextGame
    played_game: int
    players: dict[str, int]


async def _player(db: AsyncSession, name: str, position: str) -> int:
    row = await db.execute(text("""
        INSERT INTO sport_players (sport, source_player_id, name, position)
        VALUES ('nfl', :name, :name, :position) RETURNING id
    """), {"name": name, "position": position})
    return row.scalar_one()


async def _stats(
    db: AsyncSession, player: int, game: int, team: int, *, targets: int, carries: int = 0, yards: int = 0,
) -> None:
    await db.execute(text("""
        INSERT INTO nfl_player_weekly_stats
            (player_id, game_id, team_id, season, week, targets, rushing_attempts, receptions, receiving_yards)
        VALUES (:player, :game, :team, 2026, 1, :targets, :carries, :targets, :yards)
    """), {"player": player, "game": game, "team": team, "targets": targets, "carries": carries, "yards": yards})


async def _snaps(db: AsyncSession, player: int, game: int, team: int, snaps: int, pct: float) -> None:
    await db.execute(text("""
        INSERT INTO nfl_player_snap_counts (player_id, game_id, team_id, season, week, offense_snaps, offense_pct)
        VALUES (:player, :game, :team, 2026, 1, :snaps, :pct)
    """), {"player": player, "game": game, "team": team, "snaps": snaps, "pct": pct})


@pytest.fixture
async def week(db: AsyncSession) -> Week:
    home, away = await add_team(db, "nfl", "HOM"), await add_team(db, "nfl", "AWY")
    played = await add_game(db, "nfl", "1", home, away, start=START, status="completed")
    players = {name: await _player(db, name, position) for name, position in (
        ("back", "RB"), ("wideout", "WR"), ("benched", "WR"), ("traded", "QB"),
        ("tight end", "TE"), ("blocker", "TE"),
    )}
    await _stats(db, players["back"], played, home, targets=2, carries=10)
    await _snaps(db, players["back"], played, home, 30, 0.5)
    await _stats(db, players["wideout"], played, home, targets=8, yards=90)
    await _stats(db, players["benched"], played, home, targets=3, yards=40)
    await _snaps(db, players["benched"], played, home, 0, 0.0)
    # Stats and snaps disagree on the team, so neither team can claim the game.
    await _stats(db, players["traded"], played, home, targets=5, carries=1)
    await _snaps(db, players["traded"], played, away, 10, 0.25)
    await _stats(db, players["tight end"], played, away, targets=4, yards=50)
    await _snaps(db, players["blocker"], played, away, 20, 0.75)
    game = nfl.NflContextGame(
        game_id=played + 1, season=2026, week=2, start_utc=START + timedelta(days=7),
        away_team_id=away, away_team="AWY", home_team_id=home, home_team="HOM",
    )
    return Week(game, played, players)


async def test_history_shares_use_everyone_who_played(db: AsyncSession, week: Week) -> None:
    rows = await nfl.get_context_player_history(db, week.game, list(week.players.values()))

    names = {player_id: name for name, player_id in week.players.items()}
    usage = {names[row.player_id]: row.usage for row in rows}
    assert {name: (row.team, row.targets, row.carries, row.team_targets, row.team_carries, row.offense_pct)
            for name, row in usage.items()} == {
        "back": ("HOM", 2, 10, 15, 11, 0.5),
        "wideout": ("HOM", 8, 0, 15, 11, None),
        # The blocker has no stat line, so the away totals are unknown rather than short.
        "tight end": ("AWY", 4, 0, None, None, None),
        "blocker": ("AWY", None, None, None, None, 0.75),
    }


async def test_team_totals_do_not_depend_on_which_players_are_asked_for(db: AsyncSession, week: Week) -> None:
    [row] = await nfl.get_context_player_history(db, week.game, [week.players["back"]])

    assert (row.usage.team_targets, row.usage.team_carries) == (15, 11)


async def test_allowed_sums_skip_the_benched_and_the_incomplete(db: AsyncSession, week: Week) -> None:
    rows = await nfl.get_context_allowed_games(db, 2026, 2, week.game.start_utc)

    allowed = {row.team_id: row for row in rows}
    assert [row.game.game_id for row in rows] == [week.played_game] * 2
    faced_home, faced_away = allowed[week.game.away_team_id], allowed[week.game.home_team_id]
    assert (faced_home.rb_carries, faced_home.wr_receptions, faced_home.wr_rec_yards) == (10, 8, 90)
    assert (faced_home.te_receptions, faced_away.te_receptions, faced_away.te_rec_yards) == (None, None, None)


async def test_the_week_being_previewed_is_not_history(db: AsyncSession, week: Week) -> None:
    assert await nfl.get_context_allowed_games(db, 2026, 1, week.game.start_utc) == []
