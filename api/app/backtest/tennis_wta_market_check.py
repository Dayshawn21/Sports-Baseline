"""Forward check `wta-market-only-check-v1`: WTA on the market price alone.

Count mode (the default) learns whether a match was played out, never who won. `--score` runs
once, ever: it locks the full sample, reserves the report file, then reads winners for the
locked matches alone. A run that dies after reserving is spent, so its file must not be
deleted to try again. The rule is in app/core/tennis_wta_market_check.py and the plan in
docs/tennis-wta-market-only-plan.md.

Run from api/: python -m app.backtest.tennis_wta_market_check [--as-of YYYY-MM-DD] [--score]
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import TextIO

from app.backtest.tennis_shrink_check import (
    ENSEMBLE_PREFIX, EXCLUDED_STATUSES, NEVER_RESOLVED_DAYS, Resolution, is_mature, start_day,
)
from app.core.tennis_grading import PairedDifference, calibration_bins, paired_loss_difference, score_component
from app.core.tennis_shrink import is_affected
from app.core.tennis_wta_market_check import (
    CHECK_VERSION, DEADLINE, MARGIN, MIN_DAYS, MIN_MATCHES, PINNED_VERSION, STANDARD_ERRORS, TOUR, verdict,
)
from app.repositories.predictions import MatchResult, ServedCheckRow

# The first full UTC day after the rule's commit reached master. Recorded once, on landing.
START_DAY: date | None = date(2027, 1, 1)
REPORT_PATH = Path(__file__).resolve().parents[2] / "data" / "tennis-wta-market" / "score.txt"


@dataclass
class Sample:
    start: date
    included: list[ServedCheckRow] = field(default_factory=list)
    days: int = 0
    repeats: int = 0
    excluded: int = 0
    never_resolved: int = 0
    interrupted_on: date | None = None
    stopped_on: date | None = None
    stop_reason: str = ""
    locked_on: date | None = None
    past_deadline: bool = False

    @property
    def status(self) -> str:
        if self.locked_on is not None:
            return "sample full"
        if self.stopped_on is None and self.interrupted_on is not None:
            return "ended: served version changed, no verdict"
        if self.stopped_on is None and self.past_deadline:
            return "ended: deadline passed, no verdict"
        return "accruing"


def _version_changed_on(rows: Sequence[ServedCheckRow], start: date) -> date | None:
    changed = [start_day(r) for r in rows if start_day(r) >= start and r.served_version != PINNED_VERSION
               and r.served_version.startswith(ENSEMBLE_PREFIX)]
    return min(changed) if changed else None


def eligible_rows(rows: Sequence[ServedCheckRow], start: date) -> list[ServedCheckRow]:
    """Priced matches on the pinned version, up to a version change or the deadline."""
    changed = _version_changed_on(rows, start)
    return [r for r in rows if start <= start_day(r) <= DEADLINE and (changed is None or start_day(r) < changed)
            and r.served_version == PINNED_VERSION and r.ensemble_prob is not None and r.market_prob is not None]


def _resolve(row: ServedCheckRow, as_of: date, finished: Mapping[int, bool]) -> Resolution:
    if row.status in EXCLUDED_STATUSES:
        return "excluded"
    if row.status == "completed" and row.match_id in finished:
        return "included" if finished[row.match_id] else "excluded"
    return "never resolved" if as_of >= start_day(row) + timedelta(days=NEVER_RESOLVED_DAYS) else "unresolved"


def build_sample(rows: Sequence[ServedCheckRow], start: date, as_of: date, finished: Mapping[int, bool]) -> Sample:
    """Walk whole UTC days in order until the floors are met or a day cannot be closed yet."""
    sample = Sample(start, interrupted_on=_version_changed_on(rows, start), past_deadline=is_mature(DEADLINE, as_of))
    by_day: dict[date, list[ServedCheckRow]] = {}
    for row in eligible_rows(rows, start):
        by_day.setdefault(start_day(row), []).append(row)
    for day in sorted(by_day):
        if not is_mature(day, as_of):
            sample.stopped_on, sample.stop_reason = day, "not yet mature"
            break
        resolved = [(r, _resolve(r, as_of, finished)) for r in by_day[day] if not r.repeat]
        if any(state == "unresolved" for _, state in resolved):
            sample.stopped_on, sample.stop_reason = day, "unresolved match"
            break
        kept = [r for r, state in resolved if state == "included"]
        sample.included += kept
        sample.days += bool(kept)
        sample.repeats += len(by_day[day]) - len(resolved)
        sample.excluded += sum(state == "excluded" for _, state in resolved)
        sample.never_resolved += sum(state == "never resolved" for _, state in resolved)
        if len(sample.included) >= MIN_MATCHES and sample.days >= MIN_DAYS:
            sample.locked_on = day
            break
    return sample


def _sample_line(sample: Sample) -> str:
    stop = f"; stopped {sample.stopped_on} ({sample.stop_reason})" if sample.stopped_on else ""
    changed = f"; served version changed {sample.interrupted_on}" if sample.interrupted_on else ""
    return (f"  start {sample.start}  counted {len(sample.included)}/{MIN_MATCHES}  days {sample.days}/{MIN_DAYS}  "
            f"left out: {sample.excluded} retired or cancelled, {sample.repeats} repeats, "
            f"{sample.never_resolved} never resolved  -> {sample.status}{stop}{changed}")


def count_lines(sample: Sample, as_of: date) -> list[str]:
    return [f"WTA market-only check ({CHECK_VERSION}) - COUNTS ONLY, as of {as_of}",
            f"  pin {PINNED_VERSION}; deadline {DEADLINE}. No winner or loss is read here.",
            _sample_line(sample)]


def _show(d: PairedDifference) -> str:
    return f"{d.mean:+.4f} +/- {d.standard_error or 0.0:.4f} (n={d.n})"


def _context_lines(
    sample: Sequence[ServedCheckRow], results: Mapping[int, MatchResult], closing: Mapping[int, float],
) -> list[str]:
    def outcomes(rows: Sequence[ServedCheckRow]) -> list[bool]:
        return [bool(results[r.match_id].p1_won) for r in rows]

    forecasts = {"market": lambda r: r.market_prob, "served": lambda r: r.ensemble_prob}
    lines = ["Context (never changes the verdict)"]
    for name, forecast in forecasts.items():
        probabilities = [forecast(r) for r in sample]
        bins = calibration_bins(probabilities, outcomes(sample))
        lines.append(f"  {name}: Brier {score_component(probabilities, outcomes(sample)).brier:.4f}; "
                     "mean predicted / actual p1 win rate")
        lines.append("    " + "  ".join(
            f"{b.low:.1f}-{b.high:.1f}: {b.mean_predicted:.2f}/{b.actual_rate:.2f} (n={b.n})" for b in bins))
    wide = [r for r in sample if is_affected(r.ensemble_prob, r.market_prob)]  # type: ignore[arg-type]
    if wide:
        d = paired_loss_difference([r.market_prob for r in wide], [r.ensemble_prob for r in wide], outcomes(wide))  # type: ignore[misc]
        lines.append(f"  gap of 3+ points, market minus served  {_show(d)}")
    priced = [r for r in sample if r.match_id in closing]
    if priced:
        last = [closing[r.match_id] for r in priced]
        for name, forecast in forecasts.items():
            d = paired_loss_difference([forecast(r) for r in priced], last, outcomes(priced))
            lines.append(f"  {name} minus the last stored price  {_show(d)}")
    return lines


def score_lines(sample: Sample, results: Mapping[int, MatchResult], closing: Mapping[int, float]) -> list[str]:
    rows = sample.included
    d = paired_loss_difference([r.market_prob for r in rows], [r.ensemble_prob for r in rows],  # type: ignore[misc]
                               [bool(results[r.match_id].p1_won) for r in rows])
    return [f"WTA market-only check ({CHECK_VERSION}) - SCORED ONCE, sample locked on {sample.locked_on}",
            _sample_line(sample),
            f"  Paired log loss, market minus served  {_show(d)}",
            f"  Gate: mean + {STANDARD_ERRORS:.0f} SE <= {MARGIN}",
            f"  VERDICT: {verdict(d)}",
            *_context_lines(rows, results, closing)]


def _already_run(path: Path) -> SystemExit:
    return SystemExit(f"{CHECK_VERSION} was already scored or reserved; see {path}")


def _reserve(path: Path, match_ids: Sequence[int]) -> TextIO:
    """Claim the only run. Creating the file fails if another run got there first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = path.open("x", encoding="utf-8", newline="\n")
    except FileExistsError:
        raise _already_run(path) from None
    digest = hashlib.sha256(",".join(map(str, match_ids)).encode()).hexdigest()
    handle.write(f"RESERVED {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC before any winner was read: "
                 f"{len(match_ids)} locked matches, ids SHA-256 {digest}\n")
    handle.flush()
    return handle


async def run(score: bool, as_of: date, path: Path = REPORT_PATH) -> str:
    from sqlalchemy import text

    from app.db.pool import SessionLocal
    from app.repositories.predictions import (
        get_closing_market_probs, get_finished_flags, get_match_results, get_served_check_rows,
    )

    if score and path.exists():
        raise _already_run(path)
    if START_DAY is None:
        message = f"{CHECK_VERSION}: not started; the start day is recorded when the rule lands on master."
        if score:
            raise SystemExit(message)
        return message + "\n"
    async with SessionLocal() as db:
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        rows = await get_served_check_rows(db, TOUR, datetime.combine(START_DAY, time.min, tzinfo=timezone.utc))
        mature = [r.match_id for r in eligible_rows(rows, START_DAY) if not r.repeat and is_mature(start_day(r), as_of)]
        sample = build_sample(rows, START_DAY, as_of, await get_finished_flags(db, mature))
        if not score:
            return "\n".join(count_lines(sample, as_of)) + "\n"
        if sample.locked_on is None:
            raise SystemExit("\n".join([*count_lines(sample, as_of), f"Refused to score: {sample.status}"]))
        locked = [r.match_id for r in sample.included]
        closing = await get_closing_market_probs(db, locked)
        with _reserve(path, locked) as handle:
            report = "\n".join(score_lines(sample, await get_match_results(db, locked), closing)) + "\n"
            handle.write(report)
    return report


def main() -> None:
    today = datetime.now(timezone.utc).date()
    parser = argparse.ArgumentParser(description=f"Forward check {CHECK_VERSION} (read-only)")
    parser.add_argument("--as-of", type=date.fromisoformat, default=today)
    parser.add_argument("--score", action="store_true", help="read results and give the verdict; runs once, ever")
    args = parser.parse_args()
    if args.as_of > today:
        parser.error("--as-of cannot be in the future")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    print(asyncio.run(run(args.score, args.as_of)), end="")


if __name__ == "__main__":
    main()
