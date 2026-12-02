"""Team-sport game markets as every provider parser returns them, and The Odds API credit rule."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class GameMarket:
    """One de-vigged two-way market, oriented to the stored home team (`first_side`)."""
    market: str
    line: float | None
    first_side: str
    second_side: str
    first_odds: int
    second_odds: int
    first_market_prob: float
    second_market_prob: float
    raw_market: dict[str, object]


def event_start(value: object) -> datetime | None:
    """A provider's ISO start time, or None unless it parses with a UTC offset."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.utcoffset() is not None else None


def credit_gate(remaining: int | None, floor: int) -> bool:
    """Whether a paid The Odds API call may run; an unknown balance never spends."""
    return remaining is not None and remaining >= floor
