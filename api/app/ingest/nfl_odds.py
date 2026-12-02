"""Ingest NFL game odds from The Odds API without using the tennis provider."""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from app.ingest import game_odds_the_odds_api
from app.ingest.game_odds_the_odds_api import FetchFailure
from app.ingest.log_config import configure_ingest_logging
from app.services.nfl.odds_source import NflTheOddsApiSource

logger = logging.getLogger("nfl_odds_ingest")
configure_ingest_logging()

DEFAULT_MIN_REQUESTS_REMAINING = 5
SOURCE = NflTheOddsApiSource()


async def run(days_ahead: int = 14, min_requests_remaining: int = DEFAULT_MIN_REQUESTS_REMAINING, dry_run: bool = False, pinnacle: bool = False) -> dict[str, int]:
    """Refresh matched NFL markets from one bounded The Odds API request: the us region, or Pinnacle alone."""
    counts = await game_odds_the_odds_api.run(SOURCE, days_ahead, min_requests_remaining, dry_run, logger, pinnacle)
    return {"matched": counts["matched"], "skipped": counts["unmatched"] + counts["started"], "stored": counts["stored"]}


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Ingest NFL game odds from The Odds API")
    parser.add_argument("--days-ahead", type=int, default=14)
    parser.add_argument("--min-requests-remaining", type=int, default=DEFAULT_MIN_REQUESTS_REMAINING)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--pinnacle", action="store_true", help="fetch Pinnacle alone (the fair-price reference), stored as the_odds_api_eu")
    args = parser.parse_args()
    try:
        await run(args.days_ahead, args.min_requests_remaining, args.dry_run, args.pinnacle)
    except FetchFailure as exc:
        logger.error("NFL odds request failed: %s", exc)
        raise SystemExit(1) from None


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
