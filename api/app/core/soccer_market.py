"""Stored soccer three-way prices in home, draw, away order (23d).

Pure: no DB, no I/O.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from app.core.game_odds import THREE_WAY_MONEYLINE


@dataclass(frozen=True)
class ThreeWayPrices:
    home_odds: int
    draw_odds: int
    away_odds: int
    home_probability: float
    draw_probability: float
    away_probability: float


@dataclass(frozen=True)
class PriceStep:
    fetched_at: datetime
    prices: ThreeWayPrices


def _number(row: Mapping[str, object], column: str) -> float:
    value = row.get(column)
    if value is None:
        raise ValueError(f"three-way row is missing {column}")
    return float(str(value))


def three_way_prices(row: Mapping[str, object]) -> ThreeWayPrices:
    """Migration 0059 requires the draw columns on every three-way row, so a gap is a data error."""
    if row.get("market") != THREE_WAY_MONEYLINE:
        raise ValueError(f"not a {THREE_WAY_MONEYLINE} row: {row.get('market')!r}")
    first = (int(_number(row, "first_odds")), _number(row, "first_market_prob"))
    second = (int(_number(row, "second_odds")), _number(row, "second_market_prob"))
    draw = (int(_number(row, "draw_odds")), _number(row, "draw_market_prob"))
    side = row.get("first_side")
    if side == "home":
        home, away = first, second
    elif side == "away":
        home, away = second, first
    else:
        raise ValueError(f"unexpected first_side {side!r}")
    return ThreeWayPrices(home[0], draw[0], away[0], home[1], draw[1], away[1])


def _same_price(a: ThreeWayPrices, b: ThreeWayPrices) -> bool:
    return (a.home_odds, a.draw_odds, a.away_odds) == (b.home_odds, b.draw_odds, b.away_odds)


def price_history_steps(rows: Sequence[Mapping[str, object]]) -> list[PriceStep]:
    """Rows ordered by fetch time from one book; keeps the first and every price change."""
    steps: list[PriceStep] = []
    for row in rows:
        prices = three_way_prices(row)
        if not steps or not _same_price(steps[-1].prices, prices):
            steps.append(PriceStep(cast(datetime, row["fetched_at"]), prices))
    return steps
