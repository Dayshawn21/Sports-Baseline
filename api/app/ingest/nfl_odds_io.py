"""Ingest NFL DraftKings and FanDuel game odds from Odds-API.io (item 36a).

The free plan allows two books across every sport (Bet365 went paid-only on
2026-10-26, so FanDuel replaced it) and 100 requests a window, shared with
tennis and NHL, so a refresh is one `/events` call plus one `/odds/multi` call
per 10 games, and stops before the balance runs low. Rows are
stored as provider `odds_api_io`, which no pre-36a reader sees.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from app.core.odds_api_io_quota import TEAM_SPORT_REQUEST_FLOOR
from app.ingest import game_odds_io
from app.ingest.log_config import configure_ingest_logging
from app.services.nfl.odds_source import NflOddsIoSource

logger = logging.getLogger("nfl_odds_io_ingest")
configure_ingest_logging()

DEFAULT_DAYS_AHEAD = 7
DEFAULT_MIN_REQUESTS_REMAINING = TEAM_SPORT_REQUEST_FLOOR
SOURCE = NflOddsIoSource()


async def run(
    days_ahead: int = DEFAULT_DAYS_AHEAD, min_requests_remaining: int = DEFAULT_MIN_REQUESTS_REMAINING, dry_run: bool = False,
) -> dict[str, int]:
    return await game_odds_io.run(SOURCE, days_ahead, min_requests_remaining, dry_run, logger)


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Ingest NFL DraftKings and FanDuel game odds from Odds-API.io")
    parser.add_argument("--days-ahead", type=int, default=DEFAULT_DAYS_AHEAD)
    parser.add_argument("--min-requests-remaining", type=int, default=DEFAULT_MIN_REQUESTS_REMAINING)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    counts = await run(args.days_ahead, args.min_requests_remaining, args.dry_run)
    # Exit codes predate the shared runner: only a failed discovery call fails the job.
    if counts.get("failed_at_events"):
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
