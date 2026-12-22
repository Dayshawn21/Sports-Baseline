"""Bounded NHL Odds-API.io snapshots using the request quota shared with tennis/NFL."""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime

from sqlalchemy.exc import SQLAlchemyError

from app.core.odds_api_io_quota import TEAM_SPORT_REQUEST_FLOOR
from app.ingest import game_odds_io
from app.ingest.game_odds_io import SelectedEvent
from app.ingest.log_config import configure_ingest_logging
from app.services.nhl.odds_source import NhlOddsSource

logger = logging.getLogger("nhl_odds_io_ingest")
configure_ingest_logging()

DEFAULT_DAYS_AHEAD = 2
DEFAULT_MIN_REQUESTS_REMAINING = TEAM_SPORT_REQUEST_FLOOR
SOURCE = NhlOddsSource()


def select_events(
    events: Sequence[object], games: Sequence[Mapping[str, object]], now: datetime,
) -> tuple[dict[int, SelectedEvent], Counter[str]]:
    return game_odds_io.select_events(SOURCE, events, games, now)


async def run(
    days_ahead: int = DEFAULT_DAYS_AHEAD,
    min_requests_remaining: int = DEFAULT_MIN_REQUESTS_REMAINING, dry_run: bool = False,
) -> dict[str, int]:
    return await game_odds_io.run(SOURCE, days_ahead, min_requests_remaining, dry_run, logger)


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Ingest NHL DraftKings/FanDuel full-game odds from Odds-API.io")
    parser.add_argument("--days-ahead", type=int, default=DEFAULT_DAYS_AHEAD)
    parser.add_argument("--min-requests-remaining", type=int, default=DEFAULT_MIN_REQUESTS_REMAINING)
    parser.add_argument("--dry-run", action="store_true", help="Fetch and parse quota-spending data without writes")
    args = parser.parse_args()
    try:
        counts = await run(args.days_ahead, args.min_requests_remaining, args.dry_run)
    except ValueError as exc:
        parser.error(str(exc))
    except SQLAlchemyError:
        logger.error("NHL odds database operation failed")
        raise SystemExit(1) from None
    if counts.get("failed"):
        raise SystemExit(1)
    if counts.get("stopped_at_floor"):
        raise SystemExit(75)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
