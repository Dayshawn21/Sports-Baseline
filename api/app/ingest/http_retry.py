"""Shared transient-retry pieces for ingest scripts.

Each provider keeps its own attempt budget and stop rules; what they share is
how a provider's Retry-After is read and when it overrides the script's own
backoff.
"""
from __future__ import annotations

import logging
import math
from collections.abc import Callable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
import requests
from tenacity import RetryCallState
from tenacity.wait import wait_base


class InvalidRetryAfter(ValueError):
    """A Retry-After header that is neither delta-seconds nor an aware HTTP date."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def retry_after_seconds(value: str, now: datetime) -> float:
    """Seconds a Retry-After header asks for; a past HTTP date means no wait."""
    text = value.strip()
    try:
        seconds = float(text)
    except ValueError:
        pass
    else:
        if not math.isfinite(seconds) or seconds < 0:
            raise InvalidRetryAfter(value)
        return seconds
    try:
        parsed = parsedate_to_datetime(text)
    except (ValueError, TypeError, OverflowError) as exc:
        raise InvalidRetryAfter(value) from exc
    if parsed.utcoffset() is None:
        raise InvalidRetryAfter(value)
    return max(0.0, (parsed - now).total_seconds())


def _status_response(exc: BaseException | None) -> httpx.Response | requests.Response | None:
    if isinstance(exc, (httpx.HTTPStatusError, requests.HTTPError)):
        return exc.response
    return None


def _outcome_exception(state: RetryCallState) -> BaseException | None:
    return state.outcome.exception() if state.outcome is not None else None


class wait_retry_after(wait_base):
    """Wait what the failed response's Retry-After asks, else the fallback, clamped."""

    def __init__(
        self,
        fallback: wait_base,
        *,
        minimum: float = 0.0,
        maximum: float = math.inf,
        now: Callable[[], datetime] = _utcnow,
    ) -> None:
        self.fallback = fallback
        self.minimum = minimum
        self.maximum = maximum
        self.now = now

    def __call__(self, retry_state: RetryCallState) -> float:
        delay: float | None = None
        response = _status_response(_outcome_exception(retry_state))
        header = response.headers.get("Retry-After") if response is not None else None
        if header is not None:
            try:
                delay = retry_after_seconds(header, self.now())
            except InvalidRetryAfter:
                delay = None
        if delay is None:
            delay = self.fallback(retry_state)
        return min(max(delay, self.minimum), self.maximum)


def log_retry(logger: logging.Logger, label: str, attempts: int) -> Callable[[RetryCallState], None]:
    """A before_sleep hook. It logs the status or exception type, never upstream text."""

    def before_sleep(state: RetryCallState) -> None:
        exc = _outcome_exception(state)
        response = _status_response(exc)
        reason = f"HTTP {response.status_code}" if response is not None else type(exc).__name__
        wait = state.next_action.sleep if state.next_action is not None else 0.0
        logger.warning(
            "%s: %s, retrying in %.0fs (attempt %d/%d)",
            label, reason, wait, state.attempt_number, attempts,
        )

    return before_sleep
