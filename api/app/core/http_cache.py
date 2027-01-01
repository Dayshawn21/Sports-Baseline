"""Which responses a browser or CDN may reuse, and for how long."""
from __future__ import annotations

from collections.abc import Mapping

PUBLIC_CACHE_CONTROL = "public, max-age=30, s-maxage=60, stale-while-revalidate=60"
# Named rather than excluding /admin, /ask and /health, so a new private route is uncached by default.
PUBLIC_PREFIXES = ("/tennis/", "/nfl/", "/nba/", "/nhl/", "/soccer/")
CREDENTIAL_HEADERS = ("x-api-key", "authorization")


def cache_control_for(method: str, path: str, status: int, request_headers: Mapping[str, str]) -> str | None:
    """The Cache-Control for a public sport read, or None to leave the response alone."""
    if method != "GET" or status != 200 or not path.startswith(PUBLIC_PREFIXES):
        return None
    if any(header in request_headers for header in CREDENTIAL_HEADERS):
        return None
    return PUBLIC_CACHE_CONTROL
