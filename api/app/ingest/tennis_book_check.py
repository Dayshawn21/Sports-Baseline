"""Test which second Odds-API.io book would price more tennis matches beside FanDuel.

The plan and its fixed rule are in docs/tennis-second-book-plan.md. Without
`--spend` it sends nothing and prints the slate size and any saved days. With it,
one day costs up to 4 requests from the shared quota, plus 1 on the first day to
read the account's selected books. It never changes that selection, writes nothing to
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
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.core.odds_api_io_quota import TEAM_SPORT_REQUEST_FLOOR, can_request, remaining_requests
from app.core.tennis_book_coverage import (
    BASELINE, CANDIDATES, MIN_CHALLENGER_MATCHES, TEST_DAYS, WINDOW, DayCoverage, choose_book, count_day, filter_ignored,
)
from app.core.tennis_odds_events import event_start, match_event
from app.ingest.log_config import configure_ingest_logging
from app.ingest.odds_api import BASE_URL, _fetch_events, _load_upcoming, _pre_match_singles

logger = logging.getLogger("tennis_book_check")

HOURS_AHEAD = int(WINDOW.total_seconds() // 3600)
MATCH_LIMIT = 1000
MIN_REQUESTS_REMAINING = TEAM_SPORT_REQUEST_FLOOR
REFUSED_STATUSES = frozenset({400, 403, 404})
KNOWN_BOOKS = (BASELINE, "DraftKings", "Bet365", *CANDIDATES)
LOCK_NAME = "running.lock"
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
        days.append(DayCoverage(datetime.fromisoformat(saved["start"]), datetime.fromisoformat(saved["end"]),
                                saved["stored"], saved["baseline"], saved["added"]))
    return days


@contextmanager
def _only_run(directory: Path) -> Iterator[None]:
    """Two runs at once would both pass the saved-day check and both spend."""
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / LOCK_NAME
    try:
        lock.touch(exist_ok=False)
    except FileExistsError:
        raise BookCheckStopped(f"Another run looks to be running; if none is, delete {lock}") from None
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


async def _list_events(client: httpx.AsyncClient, api_key: str, book: str) -> tuple[list[dict], int | None]:
    """The events a book prices (none when the provider refuses the book) and the requests left."""
    # The request URL carries the key, so the original errors are never chained or shown.
    try:
        events, quota = await _fetch_events(client, api_key, bookmaker=book)
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        if status in REFUSED_STATUSES:
            return [], remaining_requests(error.response.headers)
        raise BookCheckStopped(f"{book}: HTTP {status}") from None
    except httpx.HTTPError as error:
        raise BookCheckStopped(f"{book}: {type(error).__name__}") from None
    return events, quota.remaining


def _selected_summary(body: object) -> str:
    """Only names from our own list, so nothing else the provider sends can reach a log."""
    if isinstance(body, dict):
        body = body.get("bookmakers") or body.get("selected") or body.get("data")
    if not isinstance(body, list):
        return "unrecognized response"
    names = {str(item.get("name") if isinstance(item, dict) else item) for item in body}
    known = [book for book in KNOWN_BOOKS if book in names]
    return f"{', '.join(known) or 'none we know'}; {len(names) - len(known)} other"


async def _log_selected_books(client: httpx.AsyncClient, api_key: str) -> None:
    try:
        response = await client.get(f"{BASE_URL}/bookmakers/selected", params={"apiKey": api_key}, timeout=30)
        summary = _selected_summary(response.json()) if response.is_success else f"HTTP {response.status_code}"
    except (httpx.HTTPError, ValueError) as error:
        summary = f"could not be read ({type(error).__name__})"
    logger.info("Selected books: %s", summary)


def _check_can_run(rows: Sequence[dict], now: datetime, saved: Sequence[DayCoverage], min_challenger: int) -> None:
    if len(saved) >= TEST_DAYS:
        raise BookCheckStopped(f"{TEST_DAYS} days are already saved; the test is finished")
    if saved and now < saved[-1].end:
        raise BookCheckStopped(f"This window would overlap the first; run it after {saved[-1].end:%Y-%m-%d %H:%M} UTC")
    challenger = sum(row["tour"] == "CHALLENGER" for row in rows)
    if challenger < min_challenger:
        raise BookCheckStopped(f"Only {challenger} Challenger matches start in {HOURS_AHEAD}h; the test needs {min_challenger}")


async def _list_books(
    client: httpx.AsyncClient, api_key: str, rows: Sequence[dict], saved: Sequence[DayCoverage],
) -> tuple[dict[str, set[int]], int | None]:
    """The stored matches each usable book lists, and the requests left."""
    listed: dict[str, set[int]] = {}
    event_ids: dict[str, set[int]] = {}
    remaining: int | None = None
    for book in (BASELINE, *(b for b in CANDIDATES if all(b in d.added for d in saved))):
        # The first balance arrives with the first answer, so only later requests can be checked.
        if book != BASELINE and not can_request(remaining, MIN_REQUESTS_REMAINING):
            raise BookCheckStopped(
                f"Odds-API.io balance {remaining} is unknown or at the floor of {MIN_REQUESTS_REMAINING}")
        events, remaining = await _list_events(client, api_key, book)
        if not events:
            if book == BASELINE:
                raise BookCheckStopped(f"{BASELINE}'s own list is empty or refused, so the filter does not work as documented")
            logger.info("%s was refused or listed nothing, and is out of the test", book)
            continue
        listed[book] = linked_matches(rows, events)
        event_ids[book] = {event["id"] for event in events if "id" in event}
        logger.info("%s lists %d events, %d of them stored matches", book, len(events), len(listed[book]))
    if len(listed) == 1:
        raise BookCheckStopped("No candidate listed anything, so the test is inconclusive")
    if filter_ignored(event_ids):
        raise BookCheckStopped("Every book returned the same events, so the filter looks ignored")
    return listed, remaining


async def run_day(
    client: httpx.AsyncClient, api_key: str, rows: Sequence[dict], now: datetime, directory: Path,
    min_challenger: int = MIN_CHALLENGER_MATCHES,
) -> DayCoverage:
    with _only_run(directory):
        saved = load_days(directory)
        end = now + WINDOW
        rows = [row for row in rows if now <= row["start_utc"] < end]
        _check_can_run(rows, now, saved, min_challenger)
        listed, remaining = await _list_books(client, api_key, rows, saved)
        if not saved:
            if can_request(remaining, MIN_REQUESTS_REMAINING):
                await _log_selected_books(client, api_key)
            else:
                logger.info("Selected books: not read, to stay above the quota floor")
        result = count_day(now, end, len(rows), listed)
        body = {"start": now.isoformat(), "end": end.isoformat(), "stored": result.stored,
                "baseline": result.baseline, "added": dict(result.added)}
        (directory / f"{now.date()}.json").write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
        return result


def _print_days(days: Sequence[DayCoverage]) -> None:
    for d in days:
        added = ", ".join(f"{book} +{n}" for book, n in d.added.items())
        print(f"{d.start:%Y-%m-%d %H:%M} UTC: {d.stored} stored matches, {BASELINE} lists {d.baseline}; {added}")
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

    now = datetime.now(timezone.utc)
    async with SessionLocal() as db:
        rows = await _load_upcoming(db, HOURS_AHEAD, MATCH_LIMIT)
    challenger = sum(row["tour"] == "CHALLENGER" for row in rows)
    print(f"Next {HOURS_AHEAD}h: {len(rows)} stored matches, {challenger} Challenger (needs {MIN_CHALLENGER_MATCHES})")
    if spend:
        api_key = settings.odds_api_key.strip()
        if not api_key:
            raise BookCheckStopped("ODDS_API_KEY is not set")
        async with httpx.AsyncClient() as client:
            await run_day(client, api_key, rows, now, OUTPUT_DIR)
    _print_days(load_days(OUTPUT_DIR))


if __name__ == "__main__":
    configure_ingest_logging()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        asyncio.run(main(parse_args().spend))
    except BookCheckStopped as stopped:
        sys.exit(f"Stopped: {stopped}")
