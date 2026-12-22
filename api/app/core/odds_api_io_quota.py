"""Odds-API.io's shared request balance, one rule for the tennis, NFL and NHL odds scripts.

The three scripts spend one shared allowance, so a balance that cannot be
read stops a run instead of being taken as plenty. Nothing here assumes how
often the allowance resets.
"""
from __future__ import annotations

from collections.abc import Mapping

# The free plan's allowance per window (45a, 48b). A header above it means the plan
# or the header changed, so it reads as unknown and stops every script until
# this constant is updated on purpose.
REQUEST_ALLOWANCE = 100
REMAINING_HEADER = "x-ratelimit-remaining"
# What NFL and NHL leave for tennis, whose odds go stale soonest. Sized for a
# daily window: three of the busiest tennis runs seen (11 requests each).
TEAM_SPORT_REQUEST_FLOOR = 40


def remaining_requests(headers: Mapping[str, str]) -> int | None:
    """Requests left in the current window, or None when the header is missing, malformed or outside 0 to the allowance."""
    raw = headers.get(REMAINING_HEADER)
    if raw is None:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if 0 <= value <= REQUEST_ALLOWANCE else None


def can_request(balance: int | None, floor: int) -> bool:
    """Whether one more request still leaves `floor` (never below 0); an unknown balance never can."""
    return balance is not None and balance - 1 >= max(0, floor)
