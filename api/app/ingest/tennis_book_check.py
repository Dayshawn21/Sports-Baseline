"""Test which second Odds-API.io book would price more tennis matches beside FanDuel.

The plan and its fixed rule are in docs/tennis-second-book-plan.md. Without
`--spend` it sends nothing and prints the slate size and any saved days. With it,
one day costs 4 requests from the shared quota, plus 1 on the first day to read
the account's selected books. It never changes that selection, writes nothing to
the database, and reads no result.

Run:
    python -m app.ingest.tennis_book_check
    python -m app.ingest.tennis_book_check --spend
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Sequence
from datetime import date, datetime, timezone
from pathlib import Path

import httpx

from app.core.odds_api_io_quota import TEAM_SPORT_REQUEST_FLOOR, can_request
from app.core.tennis_book_coverage import (
    BASELINE, CANDIDATES, MIN_CHALLENGER_MATCHES, TEST_DAYS, DayCoverage, choose_book, count_day, filter_ignored,
)
from app.core.tennis_odds_events import event_start, match_event
from app.ingest.log_config import configure_ingest_logging
from app.ingest.odds_api import BASE_URL, _fetch_events, _load_upcoming, _pre_match_singles

logger = logging.getLogger("tennis_book_check")

HOURS_AHEAD = 24
MATCH_LIMIT = 1000
MIN_REQUESTS_REMAINING = TEAM_SPORT_REQUEST_FLOOR
REFUSED_STATUSES = frozenset({400, 403, 404})
OUTPUT_DIR = Path(__file__).resolve().parents[2] / "data" / "tennis-second-book"


class BookCheckStopped(RuntimeError):
    """The day cannot be counted; nothing is saved."""


def linked_matches(rows: Sequence[dict], events: list[dict]) -> set[int]:
    """Stored matches with an unstarted singles event in the list."""
    singles = _pre_match_singles(events)
    return {
        row["match_id"] for row in rows
        if any(match_event(row["p1_name"], row["p2_name"], event.get("home", ""), event.get("away", ""),
                           match_start=row["start_utc"], event_start=event_start(event)) is not None
               for event in singles)
    }


def load_days(directory: Path) -> list[DayCoverage]:
    days = []
    for path in sorted(directory.glob("*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        days.append(DayCoverage(date.fromisoformat(path.stem), saved["stored"], saved["baseline"], saved["added"]))
    return days


async def _list_events(client: httpx.AsyncClient, api_key: str, book: str) -> list[dict] | None:
    """The events a book prices, or None when the provider refuses the book."""
    # The request URL carries the key, so the original errors are never chained or shown.
    try:
        events, quota = await _fetch_events(client, api_key, bookmaker=book)
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        if status in REFUSED_STATUSES:
            return None
        raise BookCheckStopped(f"{book}: HTTP {status}") from None
    except httpx.HTTPError as error:
        raise BookCheckStopped(f"{book}: {type(error).__name__}") from None
    if not can_request(quota.remaining, MIN_REQUESTS_REMAINING):
        raise BookCheckStopped(
            f"Odds-API.io balance {quota.remaining} is unknown or at the floor of {MIN_REQUESTS_REMAINING}")
    return events


async def _log_selected_books(client: httpx.AsyncClient, api_key: str) -> None:
    """Printed, never saved: it describes the account, and this repo is public."""
    try:
        response = await client.get(f"{BASE_URL}/bookmakers/selected", params={"apiKey": api_key}, timeout=30)
        logger.info("Selected books: HTTP %d %s", response.status_code, response.text[:500])
    except httpx.HTTPError as error:
        logger.warning("Selected books could not be read: %s", type(error).__name__)


def _check_can_run(rows: Sequence[dict], day: date, saved: Sequence[DayCoverage], min_challenger: int) -> None:
    if len(saved) >= TEST_DAYS:
        raise BookCheckStopped(f"{TEST_DAYS} days are already saved; the test is finished")
    if any(d.day == day for d in saved):
        raise BookCheckStopped(f"{day} is already saved; the second day must be a different one")
    challenger = sum(row["tour"] == "CHALLENGER" for row in rows)
    if challenger < min_challenger:
        raise BookCheckStopped(f"Only {challenger} Challenger matches start in {HOURS_AHEAD}h; the test needs {min_challenger}")


async def run_day(
    client: httpx.AsyncClient, api_key: str, rows: Sequence[dict], day: date, directory: Path,
    min_challenger: int = MIN_CHALLENGER_MATCHES,
) -> DayCoverage:
    saved = load_days(directory)
    _check_can_run(rows, day, saved, min_challenger)
    books = [BASELINE, *(b for b in CANDIDATES if all(b in d.added for d in saved))]
    listed: dict[str, set[int]] = {}
    event_ids: dict[str, set[int]] = {}
    for book in books:
        events = await _list_events(client, api_key, book)
        if book == BASELINE and not events:
            raise BookCheckStopped(f"{BASELINE}'s own list is empty or refused, so the filter does not work as documented")
        if events is None:
            logger.info("%s was refused and is out of the test", book)
            continue
        listed[book] = linked_matches(rows, events)
        event_ids[book] = {event["id"] for event in events if "id" in event}
        logger.info("%s lists %d events, %d of them stored matches", book, len(events), len(listed[book]))
    if filter_ignored(event_ids):
        raise BookCheckStopped("Every book returned the same events, so the filter looks ignored")
    if not saved:
        await _log_selected_books(client, api_key)
    result = count_day(day, len(rows), listed)
    directory.mkdir(parents=True, exist_ok=True)
    body = {"stored": result.stored, "baseline": result.baseline, "added": dict(result.added)}
    (directory / f"{day}.json").write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
    return result


def _print_days(days: Sequence[DayCoverage]) -> None:
    for d in days:
        added = ", ".join(f"{book} +{n}" for book, n in d.added.items())
        print(f"{d.day}: {d.stored} stored matches, {BASELINE} lists {d.baseline}; {added}")
    if len(days) == TEST_DAYS:
        print(f"Choice: {choose_book(days) or f'stay on {BASELINE} alone'}")
    else:
        print(f"{len(days)} of {TEST_DAYS} days saved")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Test which second book would price more tennis matches")
    parser.add_argument("--spend", action="store_true",
                        help="send the day's 4 requests (5 on the first day) from the shared Odds-API.io quota")
    return parser.parse_args(argv)


async def main(spend: bool) -> None:
    from app.config import settings
    from app.db.pool import SessionLocal

    async with SessionLocal() as db:
        rows = await _load_upcoming(db, HOURS_AHEAD, MATCH_LIMIT)
    challenger = sum(row["tour"] == "CHALLENGER" for row in rows)
    print(f"Next {HOURS_AHEAD}h: {len(rows)} stored matches, {challenger} Challenger (needs {MIN_CHALLENGER_MATCHES})")
    if spend:
        api_key = settings.odds_api_key.strip()
        if not api_key:
            raise BookCheckStopped("ODDS_API_KEY is not set")
        async with httpx.AsyncClient() as client:
            await run_day(client, api_key, rows, datetime.now(timezone.utc).date(), OUTPUT_DIR)
    _print_days(load_days(OUTPUT_DIR))


if __name__ == "__main__":
    configure_ingest_logging()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        asyncio.run(main(parse_args().spend))
    except BookCheckStopped as stopped:
        sys.exit(f"Stopped: {stopped}")
