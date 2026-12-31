"""Pre-registered rule for serving our computed ELO in place of TennisAbstract's.

Approved 2026-12-30 in docs/tennis-own-elo-plan.md, before any score was read. One
candidate, scored once. Do not edit after the score: a changed rule invalidates it.
Pure: no DB, no I/O.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.core.tennis_grading import PairedDifference, paired_loss_difference

CHECK_VERSION = "tennis-own-elo-check-v1"
FIRST_DAY, LAST_DAY = date(2026, 1, 1), date(2026, 12, 31)
# TennisAbstract is judged on fresh lists only, which is harder on our ELO.
MAX_LIST_AGE_DAYS = 14
MIN_PRIOR_MATCHES = 10
STANDARD_ERRORS = 2.0
PRICED_MARGIN = 0.005
NO_ODDS_MARGIN = {"ATP+WTA": 0.02, "CHALLENGER": 0.03}
# WTA leans on ELO most but is too small for its own verdict.
WTA_GUARD = 0.005
GROUPS: dict[str, tuple[str, ...]] = {"ATP+WTA": ("ATP", "WTA"), "CHALLENGER": ("CHALLENGER",)}


@dataclass(frozen=True)
class ScoredCase:
    """One finished match. The market and the two blends are None without a price."""
    tour: str
    market: float | None
    own: float | None
    incumbent: float | None
    own_no_odds: float
    incumbent_no_odds: float
    p1_won: bool


@dataclass(frozen=True)
class Gate:
    name: str
    compares: str
    margin: float
    difference: PairedDifference | None
    passed: bool


@dataclass(frozen=True)
class GroupVerdict:
    group: str
    gates: tuple[Gate, ...]
    wta_guard_held: bool | None
    """None when the group has no WTA matches to guard."""

    @property
    def adopted(self) -> bool:
        return all(g.passed for g in self.gates) and self.wta_guard_held is not False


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


def decide(group: str, cases: Sequence[ScoredCase]) -> GroupVerdict:
    in_group = [c for c in cases if c.tour in GROUPS[group]]
    gates = []
    for name, compares, candidate, baseline, margin in (
        ("G1", "ours vs TennisAbstract, with odds", "own", "incumbent", PRICED_MARGIN),
        ("G2", "ours vs the market, with odds", "own", "market", PRICED_MARGIN),
        ("G3", "ours vs TennisAbstract, odds ignored", "own_no_odds", "incumbent_no_odds", NO_ODDS_MARGIN[group]),
    ):
        d = difference(in_group, candidate, baseline)
        gates.append(Gate(name, compares, margin, d, d is not None and passes(d, margin)))
    wta = difference([c for c in in_group if c.tour == "WTA"], "own", "incumbent")
    return GroupVerdict(group, tuple(gates), None if wta is None else wta.mean <= WTA_GUARD)
