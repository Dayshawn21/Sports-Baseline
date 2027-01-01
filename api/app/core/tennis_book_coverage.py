"""Which second book, if any, adds enough tennis matches beside FanDuel.

The rule is fixed in docs/tennis-second-book-plan.md before the first request. It
compares which matches each book lists, and never sees a price or a result.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass
from datetime import datetime, timedelta

BASELINE = "FanDuel"
# In tie order: the first of two equal candidates wins.
CANDIDATES = ("BetMGM", "Caesars", "BetRivers")
TEST_DAYS = 2
WINDOW = timedelta(hours=24)
MIN_CHALLENGER_MATCHES = 40
MIN_ADDED_PER_100 = 5


@dataclass(frozen=True)
class DayCoverage:
    start: datetime
    end: datetime
    stored: int
    baseline: int
    # Matches each candidate lists that the baseline does not; a candidate that listed nothing is absent.
    added: Mapping[str, int]


def count_day(start: datetime, end: datetime, stored: int, listed: Mapping[str, Set[int]]) -> DayCoverage:
    baseline = listed[BASELINE]
    added = {book: len(listed[book] - baseline) for book in CANDIDATES if book in listed}
    return DayCoverage(start, end, stored, len(baseline), added)


def filter_ignored(listed: Mapping[str, Set[int]]) -> bool:
    """Whether every book returned the same events, as it would if the provider ignored the filter."""
    return len(listed) > 1 and len({frozenset(ids) for ids in listed.values()}) == 1


def choose_book(days: Sequence[DayCoverage]) -> str | None:
    """The candidate to add, or None to stay on the baseline alone."""
    ordered = sorted(days, key=lambda d: d.start)
    if len(ordered) != TEST_DAYS or ordered[1].start < ordered[0].end:
        raise ValueError("The choice needs exactly two windows that do not overlap")
    stored = sum(d.stored for d in days)
    totals = {book: sum(d.added[book] for d in days) for book in CANDIDATES if all(book in d.added for d in days)}
    if not totals:
        raise ValueError("No candidate was counted on both days, so the test is inconclusive")
    passed = {book: n for book, n in totals.items() if n * 100 >= MIN_ADDED_PER_100 * stored}
    return max(passed, key=lambda book: passed[book]) if passed else None
