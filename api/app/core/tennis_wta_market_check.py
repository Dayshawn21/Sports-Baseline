"""Pre-registered rule for showing the market price alone on WTA matches with odds.

Approved 2026-12-31 in docs/tennis-wta-market-only-plan.md, before any match it counts was
played. One candidate, scored once. Editing a constant invalidates the check: a changed rule
needs a new name and new matches. Pure: no DB, no I/O.
"""
from __future__ import annotations

from datetime import date
from math import isfinite
from typing import Literal

from app.core.tennis_grading import PairedDifference

CHECK_VERSION = "wta-market-only-check-v1"
TOUR = "WTA"
PINNED_VERSION = "ensemble-v4+logit-v1"
MIN_MATCHES = 1200
MIN_DAYS = 30
MARGIN = 0.005
STANDARD_ERRORS = 2.0
DEADLINE = date(2027, 12, 31)

_FLOAT_TOLERANCE = 1e-12

Verdict = Literal["adopt", "keep served"]


def verdict(difference: PairedDifference) -> Verdict:
    """Market minus served log loss: adopt when the market is not meaningfully worse."""
    se = difference.standard_error
    if se is None or not isfinite(se) or not isfinite(difference.mean):
        raise ValueError("a full sample needs a finite mean and standard error")
    return "adopt" if difference.mean + STANDARD_ERRORS * se <= MARGIN + _FLOAT_TOLERANCE else "keep served"
