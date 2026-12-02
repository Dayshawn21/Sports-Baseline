"""Team-sport game markets as every provider parser returns them, and The Odds API credit rule."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


THREE_WAY_MONEYLINE = "moneyline_3way"


@dataclass(frozen=True)
class GameMarket:
    """One de-vigged market, oriented to the stored home team (`first_side`); a three-way moneyline adds the draw."""
    market: str
    line: float | None
    first_side: str
    second_side: str
    first_odds: int
    second_odds: int
    first_market_prob: float
    second_market_prob: float
    raw_market: dict[str, object]
    draw_odds: int | None = None
    draw_market_prob: float | None = None

    def __post_init__(self) -> None:
        has_draw = self.draw_odds is not None and self.draw_market_prob is not None
        if self.market == THREE_WAY_MONEYLINE:
            if not has_draw or self.line is not None:
                raise ValueError("a three-way moneyline needs both draw fields and no line")
        elif self.draw_odds is not None or self.draw_market_prob is not None:
            raise ValueError(f"{self.market} has no draw outcome")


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
