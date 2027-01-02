"""Which responses a browser or CDN may reuse, and for how long."""
from __future__ import annotations

import re
from collections.abc import Mapping

PUBLIC_CACHE_CONTROL = "public, max-age=30, s-maxage=60, stale-while-revalidate=60"
PICK_CACHE_CONTROL = "no-store"
# Every GET under these is public. A private route added under one must set its own
# `Cache-Control: private, no-store`, which the middleware keeps.
PUBLIC_PREFIXES = ("/tennis/", "/nfl/", "/nba/", "/nhl/", "/soccer/")
CREDENTIAL_HEADERS = ("x-api-key", "authorization")
# Responses that can carry a validated pick. It ends when play starts, which an HTTP cache cannot know.
PICK_PATHS = re.compile(
    r"/tennis/props/(board|prizepicks(/audit)?|dk)"
    r"|/nhl/props(/validated)?"
    r"|/nhl/games/[^/]+/line-only-props"
    r"|/nhl/players/[^/]+/props"
)


def cache_control_for(method: str, path: str, status: int, request_headers: Mapping[str, str]) -> str | None:
    """The Cache-Control for a public sport read, or None to leave the response alone."""
    if method != "GET" or status != 200 or not path.startswith(PUBLIC_PREFIXES):
        return None
    if PICK_PATHS.fullmatch(path):
        return PICK_CACHE_CONTROL
    if any(header in request_headers for header in CREDENTIAL_HEADERS):
        return None
    return PUBLIC_CACHE_CONTROL
