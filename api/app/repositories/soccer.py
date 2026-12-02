"""Soccer persistence on the shared sport tables (item 23b)."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta, timezone

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ingest.espn_soccer import SoccerMatch

CHUNK_SIZE = 1000


def _chunks(rows: Sequence[dict[str, object]], size: int = CHUNK_SIZE) -> Iterable[Sequence[dict[str, object]]]:
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


async def upsert_team(db: AsyncSession, team_code: str, name: str) -> int:
    """`team_code` is the ESPN team id; ESPN abbreviations collide across leagues."""
    row = await db.execute(
        text("""
            INSERT INTO sport_teams (sport, team_code, name)
            VALUES ('soccer', :code, :name)
            ON CONFLICT (sport, team_code) DO UPDATE SET name = EXCLUDED.name
            RETURNING id
        """),
        {"code": team_code, "name": name},
    )
    return row.scalar_one()


async def upsert_games(db: AsyncSession, games: Sequence[SoccerMatch], team_ids: dict[str, int]) -> dict[str, int]:
    """Re-date postponed matches in place and return ESPN event id to stored game id."""
    params: list[dict[str, object]] = [
        {
            "game_id": game.event_id, "competition": game.competition, "season": game.season, "week": game.week,
            "game_date": game.game_date, "start_utc": game.start_utc,
            "home_team_id": team_ids[game.home_team], "away_team_id": team_ids[game.away_team],
            "home_score": game.home_score, "away_score": game.away_score, "status": game.status,
        }
        for game in games
    ]
    statement = text("""
        INSERT INTO sport_games (
            sport, source_game_id, competition, season, week, game_type, game_date, start_utc,
            home_team_id, away_team_id, home_score, away_score, status
        ) VALUES (
            'soccer', :game_id, :competition, :season, :week, 'REG', :game_date, :start_utc,
            :home_team_id, :away_team_id, :home_score, :away_score, :status
        )
        ON CONFLICT (sport, source_game_id) DO UPDATE SET
            competition = EXCLUDED.competition,
            season = EXCLUDED.season,
            week = EXCLUDED.week,
            game_date = EXCLUDED.game_date,
            start_utc = EXCLUDED.start_utc,
            home_team_id = EXCLUDED.home_team_id,
            away_team_id = EXCLUDED.away_team_id,
            home_score = EXCLUDED.home_score,
            away_score = EXCLUDED.away_score,
            status = EXCLUDED.status,
            updated_at = now()
    """)
    for chunk in _chunks(params):
        await db.execute(statement, chunk)
    if not games:
        return {}
    rows = await db.execute(
        text("SELECT source_game_id, id FROM sport_games WHERE sport = 'soccer' AND source_game_id IN :ids")
        .bindparams(bindparam("ids", expanding=True)),
        {"ids": sorted({game.event_id for game in games})},
    )
    return {source_id: row_id for source_id, row_id in rows.all()}


async def get_upcoming_games(
    db: AsyncSession, days_ahead: int = 7, *, now: datetime | None = None,
) -> list[dict[str, object]]:
    """Scheduled soccer league games in a rolling, aware UTC odds window (23c)."""
    reference = now if now is not None else datetime.now(timezone.utc)
    if reference.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if isinstance(days_ahead, bool) or not isinstance(days_ahead, int) or not 1 <= days_ahead <= 14:
        raise ValueError("days_ahead must be an integer from 1 to 14")
    reference = reference.astimezone(timezone.utc)
    rows = await db.execute(text("""
        SELECT g.id AS game_id, g.competition, g.start_utc,
               home.team_code AS home_team, away.team_code AS away_team
        FROM sport_games g
        JOIN sport_teams home ON home.sport = 'soccer' AND home.id = g.home_team_id
        JOIN sport_teams away ON away.sport = 'soccer' AND away.id = g.away_team_id
        WHERE g.sport = 'soccer' AND g.game_type = 'REG'
          AND g.status = 'scheduled'
          AND g.start_utc > :now AND g.start_utc <= :until
        ORDER BY g.start_utc, g.id
    """), {"now": reference, "until": reference + timedelta(days=days_ahead)})
    return [dict(row) for row in rows.mappings()]
