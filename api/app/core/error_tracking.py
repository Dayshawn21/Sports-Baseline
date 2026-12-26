"""Sentry settings for the hosted API. Pure: builds plain values; main.py owns the SDK."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Literal, NotRequired, TypedDict

Event = dict[str, object]

# 503 is this API's deliberate answer for a missing snapshot or Ask turned off;
# the data freshness check (73) already watches the snapshots.
FAILED_STATUS_CODES: frozenset[int] = frozenset(range(500, 600)) - {503}

# Headers carry X-API-Key and CF-Connecting-IP, and the body carries Ask questions.
_DROPPED_REQUEST_KEYS = ("headers", "cookies", "data", "env")

# Breadcrumbs replay recent log lines, and uvicorn's access log starts each with the visitor's IP.
_DROPPED_EVENT_KEYS = ("user", "breadcrumbs")


class SentryOptions(TypedDict):
    dsn: str
    environment: str
    release: NotRequired[str]
    send_default_pii: Literal[False]
    max_request_body_size: Literal["never"]
    include_local_variables: Literal[False]
    auto_session_tracking: Literal[False]
    trace_propagation_targets: list[str]
    before_send: Callable[[Event, Mapping[str, object]], Event | None]


def scrub_event(event: Event, hint: Mapping[str, object]) -> Event | None:
    """Drop request headers, cookies, body and environ, the user and breadcrumbs from a copy of the event."""
    scrubbed = {key: value for key, value in event.items() if key not in _DROPPED_EVENT_KEYS}
    request = event.get("request")
    if isinstance(request, dict):
        scrubbed["request"] = {k: v for k, v in request.items() if k not in _DROPPED_REQUEST_KEYS}
    return scrubbed


def sentry_options(dsn: str, api_env: str, release: str) -> SentryOptions | None:
    """`sentry_sdk.init` keyword arguments, or None when no DSN is configured."""
    dsn = dsn.strip()
    if not dsn:
        return None
    options: SentryOptions = {
        "dsn": dsn,
        "environment": api_env.strip().lower(),
        "send_default_pii": False,
        "max_request_body_size": "never",
        # Frame locals hold the raw request headers, the Ask question and the database password.
        "include_local_variables": False,
        "auto_session_tracking": False,
        # The SDK default adds trace headers to every outgoing request, tracing on or not.
        "trace_propagation_targets": [],
        "before_send": scrub_event,
    }
    if release.strip():
        options["release"] = release.strip()
    return options
