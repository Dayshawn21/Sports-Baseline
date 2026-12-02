"""Soccer slate and match-page reads (23d).

Kept apart from `soccer.py`, which the ingest items own.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.odds_providers import PINNODDS
from app.core.soccer_records import SoccerResult


async def get_game_dates(db: AsyncSession) -> list[date]:
    rows = await db.execute(text("""
        SELECT DISTINCT g.game_date FROM sport_games g
        WHERE g.sport = 'soccer' AND g.game_type = 'REG'
        ORDER BY g.game_date
    """))
    return list(rows.scalars())


async def _served_games(db: AsyncSession, condition: str, params: dict[str, object]) -> list[dict[str, object]]:
    rows = await db.execute(text(f"""
        SELECT g.id AS game_id, g.competition, g.season, g.week, g.game_date, g.start_utc,
               g.status, g.home_score, g.away_score,
               home.team_code AS home_team, home.name AS home_team_name,
               away.team_code AS away_team, away.name AS away_team_name
        FROM sport_games g
        JOIN sport_teams home ON home.sport = 'soccer' AND home.id = g.home_team_id
        JOIN sport_teams away ON away.sport = 'soccer' AND away.id = g.away_team_id
        WHERE g.sport = 'soccer' AND g.game_type = 'REG' AND {condition}
        ORDER BY g.start_utc NULLS LAST, g.id
    """), params)
    return [dict(row) for row in rows.mappings()]


async def get_games_on(db: AsyncSession, game_date: date) -> list[dict[str, object]]:
    return await _served_games(db, "g.game_date = :game_date", {"game_date": game_date})


async def get_game(db: AsyncSession, game_id: int) -> dict[str, object] | None:
    games = await _served_games(db, "g.id = :game_id", {"game_id": game_id})
    return games[0] if games else None


async def get_final_results(db: AsyncSession, seasons: Sequence[int]) -> list[SoccerResult]:
    if not seasons:
        return []
    statement = text("""
        SELECT g.season, g.competition, g.game_type, g.game_date, g.status,
               home.team_code, away.team_code, g.home_score, g.away_score
        FROM sport_games g
        JOIN sport_teams home ON home.sport = 'soccer' AND home.id = g.home_team_id
        JOIN sport_teams away ON away.sport = 'soccer' AND away.id = g.away_team_id
        WHERE g.sport = 'soccer' AND g.game_type = 'REG' AND g.status = 'final' AND g.season IN :seasons
    """).bindparams(bindparam("seasons", expanding=True))
    rows = await db.execute(statement, {"seasons": list(seasons)})
    return [SoccerResult(*row) for row in rows.fetchall()]


# Pinnacle via pinnodds is soccer's only price source (23a). Only pre-kick-off rows count.
_THREE_WAY = """
    WITH three_way AS (
        SELECT o.id, o.game_id, o.book, o.market, o.first_side,
               o.first_odds, o.draw_odds, o.second_odds,
               o.first_market_prob, o.draw_market_prob, o.second_market_prob, o.fetched_at
        FROM sport_game_odds o
        JOIN sport_games g ON g.sport = 'soccer' AND g.id = o.game_id
        WHERE o.sport = 'soccer' AND o.provider = :provider AND o.book = 'pinnacle'
          AND o.market = 'moneyline_3way' AND o.game_id IN :game_ids
          AND g.game_type = 'REG' AND g.start_utc IS NOT NULL AND o.fetched_at < g.start_utc
    )
"""


async def _three_way_read(db: AsyncSession, game_ids: Sequence[int], suffix: str) -> list[dict[str, object]]:
    if not game_ids:
        return []
    statement = text(_THREE_WAY + suffix).bindparams(bindparam("game_ids", expanding=True))
    rows = await db.execute(statement, {"game_ids": list(game_ids), "provider": PINNODDS})
    return [dict(row) for row in rows.mappings()]


async def get_latest_three_way(db: AsyncSession, game_ids: Sequence[int]) -> list[dict[str, object]]:
    return await _three_way_read(db, game_ids, """
        , ranked AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY game_id ORDER BY fetched_at DESC, id DESC) AS recency
            FROM three_way
        )
        SELECT * FROM ranked WHERE recency = 1 ORDER BY game_id
    """)


async def get_three_way_history(db: AsyncSession, game_id: int) -> list[dict[str, object]]:
    return await _three_way_read(db, [game_id], "SELECT * FROM three_way ORDER BY fetched_at, id")
