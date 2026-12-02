"""The Odds API game odds for any team sport, through a per-sport `TheOddsApiSource`.

A run is one free `/sports` call that reads the credit balance, then, only at
or above the sport's floor, one paid `/odds` call (h2h, spreads and totals:
3 credits) for the `us` region or for Pinnacle alone. The key travels as an
`apiKey` query parameter, so a failed request is reduced to a safe category
before it can reach a log or a traceback.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime, timezone

import httpx

from app.config import settings
from app.core.game_odds import credit_gate
from app.core.nfl_odds import parse_game_markets
from app.core.odds_providers import THE_ODDS_API_EU, THE_ODDS_API_US
from app.db.pool import SessionLocal
from app.repositories import sport_game_odds
from app.services.game_odds import TheOddsApiSource

BASE_URL = "https://api.the-odds-api.com/v4"
MARKETS = "h2h,spreads,totals"
REGION = "us"
PINNACLE = "pinnacle"


class FetchFailure(Exception):
    """Contains only a safe category, never a credential-bearing HTTP error."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def provider_key() -> str:
    key = settings.the_odds_api_key.strip()
    if not key:
        raise RuntimeError("THE_ODDS_API_KEY is required - set it in api/app/.env")
    return key


def remaining_requests(headers: object) -> int | None:
    """Credits left this month from `x-requests-remaining`, or None when absent or unreadable."""
    getter = getattr(headers, "get", None)
    value = getter("x-requests-remaining") if callable(getter) else None
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def odds_params(api_key: str, pinnacle: bool = False) -> dict[str, str]:
    # `bookmakers` replaces `regions`: Pinnacle is in the eu region, and naming it alone costs one region.
    scope = {"bookmakers": PINNACLE} if pinnacle else {"regions": REGION}
    return {"apiKey": api_key, **scope, "markets": MARKETS, "oddsFormat": "american", "dateFormat": "iso"}


def bookmaker_sets(event: Mapping[str, object]) -> list[tuple[str, list[Mapping[str, object]]]]:
    bookmakers = event.get("bookmakers")
    if not isinstance(bookmakers, list):
        return []
    return [
        (str(bookmaker.get("key") or bookmaker.get("title") or ""), [market for market in bookmaker.get("markets", []) if isinstance(market, Mapping)])
        for bookmaker in bookmakers
        if isinstance(bookmaker, Mapping) and isinstance(bookmaker.get("markets"), list)
    ]


async def get(client: httpx.AsyncClient, path: str, params: dict[str, str]) -> tuple[object, int | None]:
    """One request; any failure becomes a `FetchFailure` naming only its category."""
    try:
        response = await client.get(f"{BASE_URL}{path}", params=params, timeout=30)
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPStatusError as exc:
        raise FetchFailure(f"http_{exc.response.status_code}") from None
    except httpx.HTTPError:
        raise FetchFailure("network_error") from None
    except ValueError:
        raise FetchFailure("invalid_json") from None
    return payload, remaining_requests(response.headers)


async def free_remaining(client: httpx.AsyncClient, api_key: str) -> int | None:
    _, remaining = await get(client, "/sports", {"apiKey": api_key})
    return remaining


async def fetch_odds(client: httpx.AsyncClient, api_key: str, sport_key: str, pinnacle: bool = False) -> tuple[list[dict[str, object]], int | None]:
    payload, remaining = await get(client, f"/sports/{sport_key}/odds/", odds_params(api_key, pinnacle))
    events = [event for event in payload if isinstance(event, dict)] if isinstance(payload, list) else []
    return events, remaining


async def run(
    source: TheOddsApiSource, days_ahead: int, min_credits: int, dry_run: bool,
    logger: logging.Logger, pinnacle: bool = False,
) -> dict[str, int]:
    """Store every matched, unstarted game's markets from one bounded paid call; raise `FetchFailure` on a failed request."""
    label = source.sport.upper()
    provider = THE_ODDS_API_EU if pinnacle else THE_ODDS_API_US
    counts = {"matched": 0, "unmatched": 0, "started": 0, "stored": 0}
    async with SessionLocal() as db, httpx.AsyncClient() as client:
        games = await source.load_games(db, days_ahead)
        if not games:
            logger.info("No scheduled %s games in the next %d days, no provider call made", label, days_ahead)
            return counts
        api_key = provider_key()
        remaining = await free_remaining(client, api_key)
        if not credit_gate(remaining, min_credits):
            logger.warning("The Odds API credits remaining %s, below the %s floor %d: skipping the paid call", remaining, label, min_credits)
            return counts
        events, remaining = await fetch_odds(client, api_key, source.sport_key, pinnacle)
        logger.info("The Odds API credits remaining after the %s call: %s", label, remaining)
        starts = {game["game_id"]: game.get("start_utc") for game in games}
        for event in events:
            matched = source.match(event, games)
            if matched is None:
                counts["unmatched"] += 1
                continue
            game_id, provider_home_is_stored_home = matched
            start = starts.get(game_id)
            # A game stays 'scheduled' until its results load, so the provider's in-play prices must not be stored as pre-game.
            if isinstance(start, datetime) and start <= _now():
                counts["started"] += 1
                continue
            counts["matched"] += 1
            for book, markets in bookmaker_sets(event):
                for market in parse_game_markets(markets, provider_home_is_stored_home, str(event["home_team"]), str(event["away_team"])):
                    if not dry_run:
                        row_id = await sport_game_odds.insert_snapshot(db, source.sport, game_id, provider, book, market, game_types=source.game_types)
                        if row_id is None:
                            counts["ineligible_at_write"] = counts.get("ineligible_at_write", 0) + 1
                            continue
                    counts["stored"] += 1
        if not dry_run:
            await db.commit()
    logger.info("%s odds ingest (%s): games=%d %s dry_run=%s", label, provider, len(games), counts, dry_run)
    return counts
