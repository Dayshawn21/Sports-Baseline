"""Newest write time per ingest feed, and each sport's game starts near now. Read-only."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.data_freshness import FeedObservation, preseason_key
from app.core.odds_providers import ODDS_API_IO
from app.repositories.tennis_elo import SOURCE


def _team(table: str, column: str, sport: str) -> str:
    return f"SELECT max({column}) FROM {table} WHERE sport = '{sport}'"


def _tennis_book(book: str) -> str:
    return f"SELECT max(fetched_at) FROM match_odds WHERE book = '{book}'"


def _team_book(sport: str, book: str) -> str:
    return f"{_team('sport_game_odds', 'fetched_at', sport)} AND provider = '{ODDS_API_IO}' AND book = '{book}'"


def _report(prefix: str) -> str:
    return f"SELECT max(computed_at) FROM report_snapshots WHERE starts_with(report, '{prefix}')"


# Each column moves on every successful run of its writer (an upsert setting now(),
# or a fresh snapshot row), so a quiet day with no changed rows still reads as fresh.
# ELO is the exception: it reads the ratings' own date.
FEED_QUERIES: dict[str, str] = {
    "tennis matches": "SELECT max(updated_at) FROM matches",
    "tennis odds": "SELECT max(fetched_at) FROM match_odds",
    "tennis draftkings book": _tennis_book("draftkings"),
    "tennis fanduel book": _tennis_book("fanduel"),
    "tennis prop lines": "SELECT max(fetched_at) FROM props",
    "tennis predictions": "SELECT max(generated_at) FROM predictions",
    "tennis challenger elo": f"""
        SELECT max(as_of_date)::timestamp AT TIME ZONE 'UTC' FROM tennis_elo_snapshots
        WHERE source = '{SOURCE}' AND provider_namespace = 'ATP'
    """,
    "nba games": _team("sport_games", "updated_at", "nba"),
    "nba odds": _team("sport_game_odds", "fetched_at", "nba"),
    "nba prop lines": _team("sport_prop_lines", "fetched_at", "nba"),
    "nba injuries": "SELECT max(fetched_at) FROM nba_injury_snapshots",
    "nba ranking snapshot": _report("nba_model_ranking"),
    "nhl games": _team("sport_games", "updated_at", "nhl"),
    "nhl odds": _team("sport_game_odds", "fetched_at", "nhl"),
    "nhl draftkings book": _team_book("nhl", "draftkings"),
    "nhl fanduel book": _team_book("nhl", "fanduel"),
    "nhl prop lines": _team("sport_prop_lines", "fetched_at", "nhl"),
    "nhl context": "SELECT max(fetched_at) FROM nhl_context_snapshots",
    "nhl ranking snapshot": _report("nhl_model_ranking"),
    "nfl games": _team("sport_games", "updated_at", "nfl"),
    "nfl odds": _team("sport_game_odds", "fetched_at", "nfl"),
    "nfl draftkings book": _team_book("nfl", "draftkings"),
    "nfl fanduel book": _team_book("nfl", "fanduel"),
    "nfl prop lines": _team("sport_prop_lines", "fetched_at", "nfl"),
    "nfl slate snapshot": _report("nfl_slate_home_"),
    "nfl ranking snapshot": _report("nfl_model_ranking_"),
    "nfl line grading snapshot": _report("nfl_line_grading"),
    "soccer games": _team("sport_games", "updated_at", "soccer"),
    "soccer odds": _team("sport_game_odds", "fetched_at", "soccer"),
}


async def set_read_only(db: AsyncSession) -> None:
    """Make the session's transaction refuse writes, so the check can never change data."""
    await db.execute(text("SET TRANSACTION READ ONLY"))


async def newest_writes(db: AsyncSession, names: list[str]) -> list[FeedObservation]:
    return [
        FeedObservation(name, (await db.execute(text(FEED_QUERIES[name]))).scalar_one())
        for name in names
    ]


async def game_starts(db: AsyncSession, now: datetime, window: timedelta) -> dict[str, list[datetime]]:
    rows = await db.execute(text("""
        SELECT sport, game_type = 'PRE', COALESCE(start_utc, game_date::timestamptz) FROM sport_games
        WHERE COALESCE(start_utc, game_date::timestamptz) BETWEEN :start AND :end
        UNION ALL
        SELECT 'tennis', FALSE, COALESCE(start_utc, match_date::timestamptz) FROM matches
        WHERE COALESCE(start_utc, match_date::timestamptz) BETWEEN :start AND :end
    """), {"start": now - window, "end": now + window})
    starts: dict[str, list[datetime]] = {}
    for sport, preseason, start in rows.all():
        starts.setdefault(preseason_key(sport) if preseason else sport, []).append(start)
    return starts
