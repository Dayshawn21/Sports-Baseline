"""Odds-API.io game odds for any team sport, through a per-sport `OddsApiIoSource`.

The free plan's request allowance is shared with tennis, so a run is one
`/events` call plus one `/odds/multi` call per 10 matched games, is never
retried, and stops before the balance reaches the floor. The key travels as an
`apiKey` query parameter, so every failure is reduced to a safe category
before it can reach a log or a traceback.
"""
from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.game_odds import event_start
from app.core.odds_api_io_quota import can_request, remaining_requests
from app.core.odds_providers import ODDS_API_IO
from app.db.pool import SessionLocal
from app.repositories import sport_game_odds
from app.services.game_odds import OddsApiIoSource

BASE_URL = "https://api.odds-api.io/v3"
MAX_EVENTS_PER_REQUEST = 10
EXPECTED_MARKETS = frozenset({"moneyline", "spread", "total"})


@dataclass(frozen=True)
class SelectedEvent:
    game_id: int
    homes_agree: bool
    provider_start: datetime
    # NFL stores no start for a game whose kickoff time is not set yet; its odds are still stored.
    stored_start: datetime | None
    home: str | None
    away: str | None


class FetchFailure(Exception):
    """Contains only a safe category, never a credential-bearing HTTP error."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _event_id(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    try:
        number = int(value)
    except ValueError:
        return None
    return number if number > 0 else None


def _has_started(start: object, now: datetime) -> bool:
    return isinstance(start, datetime) and start <= now


def _unique_events(events: Sequence[object], counts: Counter[str]) -> dict[int, Mapping[str, object]]:
    unique: dict[int, Mapping[str, object]] = {}
    conflicts: set[int] = set()
    for event in events:
        event_id = _event_id(event.get("id")) if isinstance(event, Mapping) else None
        if event_id is None:
            counts["malformed_event"] += 1
        elif event_id in unique and unique[event_id] != event:
            conflicts.add(event_id)
        else:
            unique[event_id] = event
    counts["conflicting_event"] += len(conflicts)
    return {key: value for key, value in unique.items() if key not in conflicts}


def select_events(
    source: OddsApiIoSource, events: Sequence[object], games: Sequence[Mapping[str, object]], now: datetime,
) -> tuple[dict[int, SelectedEvent], Counter[str]]:
    """Pending events matched to one unstarted stored game each; two events for one game drop both."""
    counts: Counter[str] = Counter()
    selected: dict[int, SelectedEvent] = {}
    starts = {game["game_id"]: game["start_utc"] for game in games}
    for event_id, event in _unique_events(events, counts).items():
        match = source.match(event, games)
        start = event_start(event.get("date"))
        if match is None or start is None:
            counts["unmatched"] += 1
        elif event.get("status") != "pending":
            counts["not_pending"] += 1
        elif start <= now or _has_started(starts[match[0]], now):
            counts["started"] += 1
        else:
            selected[event_id] = SelectedEvent(
                *match, start, starts[match[0]],
                source.team_code(event.get("home")), source.team_code(event.get("away")),
            )
    game_counts = Counter(event.game_id for event in selected.values())
    conflicts = {key for key, event in selected.items() if game_counts[event.game_id] > 1}
    counts["conflicting_game"] += len(conflicts)
    return {key: value for key, value in selected.items() if key not in conflicts}, counts


async def _get(client: httpx.AsyncClient, path: str, params: dict[str, str]) -> tuple[list[object], int | None]:
    try:
        response = await client.get(
            f"{BASE_URL}{path}", params={**params, "apiKey": settings.odds_api_key.strip()}, timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPStatusError as exc:
        raise FetchFailure(f"http_{exc.response.status_code}") from None
    except httpx.HTTPError:
        raise FetchFailure("network_error") from None
    except ValueError:
        raise FetchFailure("invalid_json") from None
    if not isinstance(payload, list):
        raise FetchFailure("invalid_payload")
    return payload, remaining_requests(response.headers)


def _response_agrees(source: OddsApiIoSource, event: Mapping[str, object], selected: SelectedEvent) -> bool:
    for field, expected in (("home", selected.home), ("away", selected.away)):
        if field in event and source.team_code(event[field]) != expected:
            return False
    if "date" in event and event_start(event["date"]) != selected.provider_start:
        return False
    if "status" in event and event["status"] != "pending":
        return False
    league = event.get("league")
    return "league" not in event or isinstance(league, Mapping) and league.get("slug") == source.league_slug


async def _store_event(
    source: OddsApiIoSource, db: AsyncSession, event_id: int, books: Mapping[str, object],
    match: SelectedEvent, dry_run: bool, counts: Counter[str],
) -> None:
    for expected in source.bookmakers:
        if expected not in books:
            counts[f"missing_book_{source.bookmakers[expected]}"] += 1
    for book, markets in books.items():
        if book not in source.bookmakers or not isinstance(markets, list):
            counts["unsupported_or_malformed_book"] += 1
            continue
        stored_book = source.bookmakers[book]
        parsed = source.parse(markets, match.homes_agree)
        for missing in EXPECTED_MARKETS - {row.market for row in parsed}:
            counts[f"missing_{stored_book}_{missing}"] += 1
        for market in parsed:
            now = _now()
            if match.provider_start <= now or _has_started(match.stored_start, now):
                counts["started_before_write"] += 1
                continue
            counts["candidates"] += 1
            counts[f"candidate_{stored_book}_{market.market}"] += 1
            if not dry_run:
                row_id = await sport_game_odds.insert_snapshot(
                    db, source.sport, match.game_id, ODDS_API_IO, stored_book, market,
                    game_types=source.game_types, event_id=event_id, books=source.allowed_books,
                )
                counts["written" if row_id is not None else "ineligible_at_write"] += 1


async def _store_batch(
    source: OddsApiIoSource, db: AsyncSession, payload: Sequence[object],
    selected: Mapping[int, SelectedEvent], dry_run: bool, counts: Counter[str],
) -> None:
    events = _unique_events(payload, counts)
    counts["missing_event"] += len(set(selected) - events.keys())
    for event_id, event in events.items():
        match = selected.get(event_id)
        if match is None or not _response_agrees(source, event, match):
            counts["unrequested_or_changed_event"] += 1
            continue
        books = event.get("bookmakers")
        if not isinstance(books, Mapping):
            counts["malformed_books"] += 1
            continue
        await _store_event(source, db, event_id, books, match, dry_run, counts)


async def _refresh(
    source: OddsApiIoSource, db: AsyncSession, games: list[dict[str, object]],
    floor: int, dry_run: bool, counts: Counter[str],
) -> None:
    async with httpx.AsyncClient() as client:
        counts["requests"] += 1
        try:
            events, remaining = await _get(client, "/events", {"sport": source.io_sport})
        except FetchFailure:
            counts["failed_at_events"] = 1
            raise
        counts["requests_remaining"] = remaining if remaining is not None else -1
        selected, skips = select_events(source, events, games, _now())
        counts.update(skips)
        counts["matched"] = len(selected)
        event_ids = sorted(selected, key=lambda key: selected[key].stored_start or selected[key].provider_start)
        for offset in range(0, len(event_ids), MAX_EVENTS_PER_REQUEST):
            if not can_request(remaining, floor):
                counts["stopped_at_floor"] = 1
                break
            batch = event_ids[offset:offset + MAX_EVENTS_PER_REQUEST]
            counts["requests"] += 1
            payload, remaining = await _get(client, "/odds/multi", {
                "eventIds": ",".join(map(str, batch)), "bookmakers": ",".join(source.bookmakers),
            })
            counts["requests_remaining"] = remaining if remaining is not None else -1
            await _store_batch(source, db, payload, {key: selected[key] for key in batch}, dry_run, counts)


async def run(
    source: OddsApiIoSource, days_ahead: int, min_requests_remaining: int, dry_run: bool, logger: logging.Logger,
) -> dict[str, int]:
    """Refresh one sport's matched games; a failed request ends the run, keeping what was already stored."""
    if isinstance(days_ahead, bool) or not isinstance(days_ahead, int) or not 1 <= days_ahead <= 14:
        raise ValueError("days_ahead must be an integer from 1 to 14")
    if isinstance(min_requests_remaining, bool) or not isinstance(min_requests_remaining, int) or not 0 <= min_requests_remaining < 100:
        raise ValueError("min_requests_remaining must be an integer from 0 to 99")
    label = source.sport.upper()
    counts: Counter[str] = Counter(requests=0, matched=0, candidates=0, written=0)
    async with SessionLocal() as db:
        games = await source.load_games(db, days_ahead)
        if games:
            if not settings.odds_api_key.strip():
                raise ValueError(f"ODDS_API_KEY is required for {label} Odds-API.io ingest")
            try:
                await _refresh(source, db, games, min_requests_remaining, dry_run, counts)
            except FetchFailure as exc:
                counts["failed"] = 1
                counts["requests_remaining"] = -1
                logger.error("%s odds stopped without retry: %s", label, exc)
            if not dry_run and counts["written"]:
                await db.commit()
    logger.info("%s Odds-API.io ingest: %s dry_run=%s", label, dict(counts), dry_run)
    return dict(counts)
