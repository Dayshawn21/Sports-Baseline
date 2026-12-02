"""Pinnacle three-way soccer prices from pinnodds into `sport_game_odds` (item 23c).

The trial key allows 100 requests a day, shared with tennis, and pinnodds
sends no remaining-count header. So a run makes exactly one board request,
never retries, and treats a 429 as a stop. Failures are reduced to a safe
category so the key, sent as a header, can never reach a log.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone

import httpx
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.core.game_odds import GameMarket
from app.core.odds_providers import PINNODDS
from app.core.pinnodds_soccer import BoardMatch, match_soccer_game, parse_board, three_way_market
from app.db.pool import SessionLocal
from app.ingest.log_config import configure_ingest_logging
from app.repositories import soccer, sport_game_odds

logger = logging.getLogger("pinnodds_soccer_ingest")
configure_ingest_logging()

BOARD_URL = "https://pinnodds.com/kit/v1/prematch/fixtures"
BOOK = "pinnacle"
# Pinnacle prices the next round about two weeks out. A shorter window would stop
# writes across an international break while the freshness check still counts
# soccer as active, and the check would fail on a healthy feed.
DEFAULT_DAYS_AHEAD = 14
EXIT_RATE_LIMITED = 75


class FetchFailure(Exception):
    """Carries only a safe category, never a request or response."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def fetch_board(client: httpx.AsyncClient, api_key: str) -> object:
    try:
        response = await client.get(
            BOARD_URL, params={"sport_id": "1"}, headers={"x-portal-apikey": api_key}, timeout=30,
        )
    except httpx.HTTPError:
        raise FetchFailure("network_error") from None
    if response.status_code == 429:
        raise FetchFailure("rate_limited")
    if response.status_code != 200:
        raise FetchFailure(f"http_{response.status_code}")
    try:
        payload = response.json()
    except ValueError:
        raise FetchFailure("invalid_json") from None
    if not isinstance(payload, Mapping) or not isinstance(payload.get("events"), list):
        raise FetchFailure("invalid_payload")
    return payload


def select_markets(
    board: object, games: Sequence[Mapping[str, object]], now: datetime, counts: Counter[str],
) -> list[tuple[int, int, GameMarket]]:
    """(stored game id, pinnodds event id, market) for each board match tied to one unstarted stored game."""
    matches, skips = parse_board(board)
    counts.update(skips)
    selected: list[tuple[int, int, GameMarket]] = []
    seen: set[int] = set()
    for match in matches:
        counts[f"board_{match.competition}"] += 1
        game_id, reason = match_soccer_game(match, games)
        if game_id is None:
            counts[reason] += 1
            if reason == "unmapped_team":
                _log_unmapped(match)
        elif match.start <= now:
            counts["started"] += 1
        elif game_id in seen:
            counts["duplicate_game"] += 1
        else:
            seen.add(game_id)
            selected.append((game_id, match.event_id, three_way_market(match)))
    counts["matched"] = len(selected)
    return selected


def _log_unmapped(match: BoardMatch) -> None:
    logger.warning("pinnodds %s names not mapped: %s v %s", match.competition, match.home, match.away)


async def load_games(days_ahead: int) -> list[dict[str, object]]:
    async with SessionLocal() as db:
        return await soccer.get_upcoming_games(db, days_ahead)


async def store(markets: Sequence[tuple[int, int, GameMarket]], counts: Counter[str]) -> None:
    async with SessionLocal() as db, db.begin():
        for game_id, event_id, market in markets:
            row_id = await sport_game_odds.insert_snapshot(
                db, "soccer", game_id, PINNODDS, BOOK, market,
                game_types=("REG",), event_id=event_id, books={BOOK},
            )
            counts["written" if row_id is not None else "ineligible_at_write"] += 1


async def run(
    days_ahead: int = DEFAULT_DAYS_AHEAD, dry_run: bool = False, client: httpx.AsyncClient | None = None,
) -> dict[str, int]:
    """One board request at most; a failed request writes nothing."""
    if isinstance(days_ahead, bool) or not isinstance(days_ahead, int) or not 1 <= days_ahead <= 14:
        raise ValueError("days_ahead must be an integer from 1 to 14")
    counts: Counter[str] = Counter(requests=0, matched=0, written=0)
    games = await load_games(days_ahead)
    counts["stored_games"] = len(games)
    if games:
        api_key = settings.pinnodds_api_key.strip()
        if not api_key:
            raise ValueError("PINNODDS_API_KEY is required to price stored soccer games")
        counts["requests"] = 1
        try:
            if client is None:
                async with httpx.AsyncClient() as owned:
                    board = await fetch_board(owned, api_key)
            else:
                board = await fetch_board(client, api_key)
        except FetchFailure as exc:
            counts["rate_limited" if str(exc) == "rate_limited" else "failed"] = 1
            logger.error("pinnodds soccer board request stopped without retry: %s", exc)
        else:
            markets = select_markets(board, games, _now(), counts)
            if not dry_run and markets:
                await store(markets, counts)
    logger.info("pinnodds soccer ingest: %s dry_run=%s", dict(sorted(counts.items())), dry_run)
    return dict(counts)


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Store Pinnacle three-way soccer prices from pinnodds")
    parser.add_argument("--days-ahead", type=int, default=DEFAULT_DAYS_AHEAD)
    parser.add_argument("--dry-run", action="store_true", help="Fetch and match (1 request) without writes")
    args = parser.parse_args()
    try:
        counts = await run(args.days_ahead, args.dry_run)
    except ValueError as exc:
        parser.error(str(exc))
    except SQLAlchemyError:
        logger.error("pinnodds soccer database operation failed")
        raise SystemExit(1) from None
    if counts.get("failed"):
        raise SystemExit(1)
    if counts.get("rate_limited"):
        raise SystemExit(EXIT_RATE_LIMITED)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
