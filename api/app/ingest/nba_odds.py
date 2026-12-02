"""Ingest NBA game odds from The Odds API into `sport_game_odds` (item 20d).

One paid `/odds` call (moneyline, spread and total in region `us`: 3 credits)
per run, made only after a free `/sports` call shows the shared plan above the
NBA credit floor.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from app.ingest import game_odds_the_odds_api
from app.ingest.game_odds_the_odds_api import FetchFailure
from app.ingest.log_config import configure_ingest_logging
from app.services.nba.odds_source import NbaOddsSource

logger = logging.getLogger("nba_odds_ingest")
configure_ingest_logging()

# NFL's anytime-TD runs stop at 50; stopping NBA at 100 leaves NFL room for its weekly runs.
DEFAULT_MIN_CREDITS = 100
SOURCE = NbaOddsSource()


async def run(days_ahead: int = 2, min_credits: int = DEFAULT_MIN_CREDITS, dry_run: bool = False) -> dict[str, int]:
    """Store every matched, unstarted NBA game's markets from one bounded The Odds API call."""
    return await game_odds_the_odds_api.run(SOURCE, days_ahead, min_credits, dry_run, logger)


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Ingest NBA game odds from The Odds API (3 credits a run)")
    parser.add_argument("--days-ahead", type=int, default=2)
    parser.add_argument("--min-credits", type=int, default=DEFAULT_MIN_CREDITS)
    parser.add_argument("--dry-run", action="store_true", help="still spends the 3 credits; writes nothing")
    args = parser.parse_args()
    try:
        await run(args.days_ahead, args.min_credits, args.dry_run)
    except FetchFailure as exc:
        logger.error("NBA odds request failed: %s", exc)
        raise SystemExit(1) from None


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
