"""Manually store bounded, free Open-Meteo forecasts for outdoor NFL games."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys

import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.db.pool import SessionLocal
from app.ingest.http_retry import log_retry, wait_retry_after
from app.ingest.log_config import configure_ingest_logging
from app.nfl.weather import NflStadium, forecast_at_kickoff, stadium_for_home_team
from app.repositories import nfl as nfl_repo

logger = logging.getLogger("nfl_weather_ingest")
configure_ingest_logging()
BASE_URL = "https://api.open-meteo.com/v1/forecast"
# With Open-Meteo down, each game costs 3 x 10s of connect timeouts plus 2s and 4s
# waits (36s), so a 16-game week of outdoor stadiums gives up in under 10 minutes.
FETCH_ATTEMPTS = 3
REQUEST_TIMEOUT_S = 10.0
MAX_RETRY_WAIT_S = 10.0


class AllForecastsFailed(RuntimeError):
    """Every outdoor forecast attempted in a run failed."""


def _retryable(exc: BaseException) -> bool:
    return isinstance(exc, httpx.TransportError) or (
        isinstance(exc, httpx.HTTPStatusError)
        and (exc.response.status_code == 429 or exc.response.status_code >= 500)
    )


async def _get_with_retry(client: httpx.AsyncClient, params: dict[str, str | float]) -> httpx.Response:
    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(FETCH_ATTEMPTS),
        wait=wait_retry_after(wait_exponential(multiplier=2), maximum=MAX_RETRY_WAIT_S),
        retry=retry_if_exception(_retryable),
        before_sleep=log_retry(logger, "Open-Meteo", FETCH_ATTEMPTS),
        reraise=True,
    ):
        with attempt:
            response = await client.get(BASE_URL, params=params, timeout=REQUEST_TIMEOUT_S)
            response.raise_for_status()
            return response
    raise RuntimeError("unreachable")


async def _fetch_forecast(client: httpx.AsyncClient, stadium: NflStadium, kickoff: object) -> tuple[object, dict[str, object] | None]:
    response = await _get_with_retry(client, {"latitude": stadium.latitude, "longitude": stadium.longitude, "hourly": "temperature_2m,precipitation_probability,wind_speed_10m,wind_gusts_10m", "temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "timezone": "UTC"})
    payload = response.json()
    forecast = forecast_at_kickoff(payload, kickoff) if isinstance(payload, dict) else None
    return forecast, payload if isinstance(payload, dict) else None


async def run(days_ahead: int = 7, dry_run: bool = False) -> dict[str, int]:
    """Store at most one free forecast per scheduled outdoor game in the window.

    A game whose fetch fails is counted and skipped; the run raises
    AllForecastsFailed when every attempted fetch failed.
    """
    counts = {"outdoor": 0, "indoor": 0, "unavailable": 0, "failed": 0, "stored": 0}
    async with SessionLocal() as db, httpx.AsyncClient() as client:
        games = await nfl_repo.get_upcoming_games_needing_weather(db, days_ahead)
        # Close the read, and commit each snapshot below, so no transaction sits
        # idle through retries: Neon drops one after 5 minutes.
        await db.commit()
        for game in games:
            stadium = stadium_for_home_team(game["home_team"])
            kickoff = game["start_utc"]
            if stadium is None or stadium.venue_type != "outdoor":
                counts["indoor"] += 1
                continue
            if kickoff is None:
                counts["unavailable"] += 1
                continue
            counts["outdoor"] += 1
            if dry_run:
                continue
            try:
                forecast, payload = await _fetch_forecast(client, stadium, kickoff)
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                counts["failed"] += 1
                reason = f"HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
                logger.warning("No forecast for game %s (%s): %s", game["game_id"], game["home_team"], reason)
                continue
            if forecast is None:
                counts["unavailable"] += 1
                continue
            await nfl_repo.insert_game_weather_snapshot(db, game["game_id"], stadium.venue_type, "open_meteo", forecast.forecast_for, forecast.temperature_f, forecast.wind_mph, forecast.wind_gust_mph, forecast.precipitation_probability, payload)
            await db.commit()
            counts["stored"] += 1
    logger.info("NFL weather ingest: outdoor=%d indoor=%d unavailable=%d failed=%d stored=%d dry_run=%s", counts["outdoor"], counts["indoor"], counts["unavailable"], counts["failed"], counts["stored"], dry_run)
    if counts["failed"] and counts["failed"] == counts["outdoor"]:
        raise AllForecastsFailed(f"all {counts['failed']} outdoor forecasts failed")
    return counts


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Store free weather snapshots for upcoming NFL games")
    parser.add_argument("--days-ahead", type=int, default=7)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        await run(args.days_ahead, args.dry_run)
    except AllForecastsFailed as exc:
        print(f"NFL weather ingest failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
