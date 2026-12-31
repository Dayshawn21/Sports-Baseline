"""Pre-registered rule for serving TennisMyLife ELO in men's Challenger matches.

Approved 2026-12-30 in docs/challenger-elo-plan.md, before any score was read. One
candidate, scored once. Do not edit after the score: a changed rule invalidates it.
Pure: no DB, no I/O.
"""
from __future__ import annotations

from collections.abc import Sequence, Set
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.core.tennis_grading import PairedDifference, paired_loss_difference

CHECK_VERSION = "tennis-challenger-elo-check-v1"
FIRST_DAY, LAST_DAY = date(2026, 1, 1), date(2026, 12, 31)
MAX_FRESH_DAYS = 14
MIN_AGED_DAYS, MAX_AGED_DAYS = 31, 62
MIN_RATED_MATCHES = 10
STANDARD_ERRORS = 2.0
# C4 asks for better, not "no worse": it only justifies replacing a list that has aged.
MARGINS = {"C1": 0.005, "C2": 0.005, "C3": 0.02, "C4": 0.0}

Group = Literal["MEN", "WOMEN"]
Outcome = Literal["adopt", "interim", "reject"]


@dataclass(frozen=True)
class ScoredCase:
    """One finished match. Blends are None without a price, TennisAbstract's also without such a list."""
    group: Group
    month: str
    market: float | None
    blend: float | None
    fresh: float | None
    no_odds: float
    fresh_no_odds: float | None
    aged_no_odds: float | None
    p1_won: bool


@dataclass(frozen=True)
class Gate:
    name: str
    compares: str
    margin: float
    difference: PairedDifference | None
    passed: bool


@dataclass(frozen=True)
class Verdict:
    gates: tuple[Gate, ...]
    outcome: Outcome


GATES = (
    ("C1", "vs fresh TennisAbstract, with odds", "blend", "fresh"),
    ("C2", "vs the market, with odds", "blend", "market"),
    ("C3", "vs fresh TennisAbstract, odds ignored", "no_odds", "fresh_no_odds"),
    ("C4", "vs a 31 to 62 day old list, odds ignored", "no_odds", "aged_no_odds"),
)


def passes(difference: PairedDifference, margin: float) -> bool:
    if difference.standard_error is None:
        return False
    return difference.mean + STANDARD_ERRORS * difference.standard_error <= margin


def difference(cases: Sequence[ScoredCase], candidate: str, baseline: str) -> PairedDifference | None:
    """Candidate minus baseline log loss, on the matches where both exist."""
    kept = [c for c in cases if getattr(c, candidate) is not None and getattr(c, baseline) is not None]
    if not kept:
        return None
    return paired_loss_difference([getattr(c, candidate) for c in kept], [getattr(c, baseline) for c in kept],
                                  [c.p1_won for c in kept])


def verdict_for(passed: Set[str]) -> Outcome:
    if not {"C1", "C2"} <= passed:
        return "reject"
    if "C3" in passed:
        return "adopt"
    return "interim" if "C4" in passed else "reject"


def decide(cases: Sequence[ScoredCase]) -> Verdict:
    men = [c for c in cases if c.group == "MEN"]
    gates = []
    for name, compares, candidate, baseline in GATES:
        d = difference(men, candidate, baseline)
        gates.append(Gate(name, compares, MARGINS[name], d, d is not None and passes(d, MARGINS[name])))
    return Verdict(tuple(gates), verdict_for({g.name for g in gates if g.passed}))
