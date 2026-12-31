"""Rows the SQL tests start from, written with explicit times so ordering is never luck."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import matches, players

START = datetime(2026, 5, 20, 12, tzinfo=timezone.utc)
DAY = START.date()


def before_start(**delta: float) -> datetime:
    return START - timedelta(**delta)


async def add_player(db: AsyncSession, name: str, tour: str = "ATP") -> int:
    return await players.upsert_player(db, name, tour)


async def add_match(
    db: AsyncSession, key: str, p1: int, p2: int, *, day: date = DAY, start: datetime | None = START,
    status: str = "scheduled", winner: int | None = None, score: str | None = None,
    surface: str | None = "hard", best_of: int | None = 3, tour: str = "ATP",
) -> int:
    return await matches.upsert_match(
        db, key, day, tour, p1, p2, surface=surface, best_of=best_of, status=status,
        start_utc=start, winner_id=winner, score=score,
    )


async def add_odds(
    db: AsyncSession, match_id: int, book: str, p1_odds: int | None, p2_odds: int | None,
    fetched_at: datetime, *, market: str = "moneyline", line: float | None = None,
) -> None:
    await db.execute(
        text("""
            INSERT INTO match_odds (match_id, book, market, p1_odds, p2_odds, line, fetched_at)
            VALUES (:match_id, :book, :market, :p1, :p2, :line, :fetched_at)
        """),
        {"match_id": match_id, "book": book, "market": market, "p1": p1_odds, "p2": p2_odds,
         "line": line, "fetched_at": fetched_at},
    )


async def add_prediction(
    db: AsyncSession, match_id: int, prob: float, generated_at: datetime, version: str = "v4",
    *, market: float | None = None,
) -> int:
    row = await db.execute(
        text("""
            INSERT INTO predictions (match_id, model_version, p1_ensemble_prob, p1_market_prob, generated_at)
            VALUES (:match_id, :version, :prob, :market, :generated_at) RETURNING id
        """),
        {"match_id": match_id, "version": version, "prob": prob, "market": market, "generated_at": generated_at},
    )
    return row.scalar_one()


async def add_prop(
    db: AsyncSession, player_id: int | None, match_id: int | None, fetched_at: datetime, *,
    line: float = 5.5, stat: str = "Aces", start: datetime | None = START,
    source: str = "prizepicks", odds_type: str | None = "standard", raw: dict[str, object] | None = None,
) -> int:
    row = await db.execute(
        text("""
            INSERT INTO props (player_id, match_id, source, stat_type, line, odds_type, start_time, raw_json, fetched_at)
            VALUES (:player_id, :match_id, :source, :stat, :line, :odds_type, :start, CAST(:raw AS jsonb), :fetched_at)
            RETURNING id
        """),
        {"player_id": player_id, "match_id": match_id, "source": source, "stat": stat, "line": line,
         "odds_type": odds_type, "start": start, "raw": json.dumps(raw or {}), "fetched_at": fetched_at},
    )
    return row.scalar_one()


async def add_team(db: AsyncSession, sport: str, code: str) -> int:
    row = await db.execute(
        text("INSERT INTO sport_teams (sport, team_code, name) VALUES (:sport, :code, :name) RETURNING id"),
        {"sport": sport, "code": code, "name": code},
    )
    return row.scalar_one()


async def add_game(
    db: AsyncSession, sport: str, source_id: str, home: int, away: int, *,
    start: datetime | None, status: str = "scheduled", game_type: str = "REG", day: date = DAY,
    season: int = 2026, week: int | None = 1,
) -> int:
    row = await db.execute(
        text("""
            INSERT INTO sport_games (sport, source_game_id, season, week, game_type, game_date, start_utc,
                                     home_team_id, away_team_id, status, competition)
            VALUES (:sport, :source_id, :season, :week, :game_type, :day, :start, :home, :away, :status, :competition)
            RETURNING id
        """),
        {"sport": sport, "source_id": source_id, "game_type": game_type, "day": day, "start": start,
         "season": season, "week": week,
         "home": home, "away": away, "status": status, "competition": "epl" if sport == "soccer" else None},
    )
    return row.scalar_one()


async def count(db: AsyncSession, table: str) -> int:
    return (await db.execute(text(f"SELECT COUNT(*) FROM {table}"))).scalar_one()
