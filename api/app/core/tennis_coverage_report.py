"""Turn a tennis coverage report into terminal tables and JSON. Pure."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.tennis_coverage import PRE_MATCH_INPUTS, UNCLASSIFIED, CoverageReport, Tally, TourCoverage

SCHEMA_VERSION = 1

LIMITATIONS = (
    "Covered means a stored time is before the earliest stored start. It does not say the data was fresh or right.",
    "Rolling stats keep only their last write. For past matches they are proven only by a forecast or prop "
    "projection frozen before the start, so expect unknown.",
    "The same PrizePicks line fetched again that day overwrites its first time. Only a frozen projection dates it then.",
    "A PrizePicks line pulled before a projection was frozen is deleted, so some missing prop lines did exist.",
    "An odds event that was matched but gave no storable price leaves no row, so it counts as missing.",
    "Stored times are when the writing transaction began, which can be some minutes before its rows were visible.",
    "Only the latest scheduled start, status and tour are kept. A match re-timed after play is judged on the new time.",
    "WTA 125 is read from the players' tours. Women's matches the feed files as ATP are counted as ATP.",
    "Completed includes retirements and walkovers, which may never get a box score.",
    "A box score counts only when it names the opponent in full or by a known alias. Initials, dropped names and "
    "variants are unknown, and a conflicting name counts as missing.",
    "A cutoff in the past limits insert-only rows. It cannot undo later changes to starts, statuses or overwritten rows.",
)


@dataclass(frozen=True)
class Gap:
    """The inputs tied for the most matches with a status."""

    inputs: tuple[str, ...]
    matches: int
    total: int

    @property
    def percent(self) -> float:
        return round(100 * self.matches / self.total, 1)


def _largest(tour: TourCoverage, statuses: Sequence[str]) -> Gap | None:
    counts = {name: sum(tour.inputs[name].counts[s] for s in statuses) for name in PRE_MATCH_INPUTS}
    most = max(counts.values())
    if not most:
        return None
    return Gap(tuple(name for name, n in counts.items() if n == most), most, tour.matches)


def largest_gap(tour: TourCoverage) -> Gap | None:
    """Not shown to be covered, whether missing or unknown."""
    return _largest(tour, ("missing", "unknown"))


def largest_missing(tour: TourCoverage) -> Gap | None:
    return _largest(tour, ("missing",))


def largest_unknown(tour: TourCoverage) -> Gap | None:
    return _largest(tour, ("unknown",))


def all_tours(report: CoverageReport) -> TourCoverage:
    total = TourCoverage("ALL")
    for tour in report.tours:
        total.merge(tour)
    return total


def input_checks(tour: TourCoverage) -> Tally:
    """Every input of every match as one tally: five checks a match."""
    total = Tally()
    for tally in tour.inputs.values():
        total.merge(tally)
    return total


def tours_with_largest_gaps(report: CoverageReport) -> tuple[str, ...]:
    """The tour or tours covering the smallest share of their input checks."""
    shares = {
        tour.tour: input_checks(tour).counts["covered"] / input_checks(tour).total
        for tour in report.tours if tour.matches and tour.tour != UNCLASSIFIED
    }
    return tuple(name for name, share in shares.items() if share == min(shares.values()))


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _tally_json(tally: Tally) -> dict[str, object]:
    return {
        "denominator": tally.total,
        **{s: {"count": tally.counts[s], "percent": tally.percent(s)} for s in ("covered", "missing", "unknown")},
        "reasons": [
            {"status": status, "reason": reason, "count": count}
            for (status, reason), count in sorted(tally.reasons.items())
        ],
    }


def _gap_json(gap: Gap | None) -> dict[str, object] | None:
    if gap is None:
        return None
    return {"inputs": list(gap.inputs), "count": gap.matches, "denominator": gap.total, "percent": gap.percent}


def _tour_json(tour: TourCoverage) -> dict[str, object]:
    return {
        "tour": tour.tour,
        "matches": tour.matches,
        "first_stored_after_start": tour.first_stored_after_start,
        "pre_match": {name: _tally_json(tour.inputs[name]) for name in PRE_MATCH_INPUTS},
        "largest_gap": _gap_json(largest_gap(tour)),
        "largest_missing": _gap_json(largest_missing(tour)),
        "largest_unknown": _gap_json(largest_unknown(tour)),
        "distinct_prop_lines": {s: tour.prop_lines[s] for s in ("covered", "unknown", "missing")},
        "post_match_box_scores": _tally_json(tour.box_scores),
    }


def to_json(report: CoverageReport) -> dict[str, object]:
    return {
        "schema_version": SCHEMA_VERSION,
        "window": {"first_day": report.window.first_day.isoformat(), "last_day": report.window.last_day.isoformat(),
                   "start_utc": _stamp(report.window.start), "end_utc_exclusive": _stamp(report.window.end)},
        "cutoff_utc": _stamp(report.cutoff),
        "tours": [_tour_json(tour) for tour in report.tours],
        "all_tours": _tour_json(all_tours(report)),
        "tours_with_largest_gaps": list(tours_with_largest_gaps(report)),
        "exclusions": {"cancelled": report.exclusions.cancelled,
                       "not_started_by_cutoff": report.exclusions.not_started_by_cutoff},
        "merged_copies": report.exclusions.extra_copies,
        "no_start_time": report.no_start_time,
        "challenger_unconfirmed": report.challenger_unconfirmed,
        "unclassified_tours": dict(sorted(report.unclassified_tours.items())),
        "limitations": list(LIMITATIONS),
    }


def _table(rows: Sequence[Sequence[str]]) -> list[str]:
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return ["  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in rows]


def _share(tally: Tally, status: str) -> str:
    percent = tally.percent(status)
    return "-" if percent is None else f"{tally.counts[status]} ({percent}%)"


def _tally_cells(tally: Tally) -> list[str]:
    return [str(tally.total), *(_share(tally, s) for s in ("covered", "missing", "unknown"))]


def _gap_cell(gap: Gap | None) -> str:
    return "none" if gap is None else f"{' = '.join(gap.inputs)}: {gap.matches} of {gap.total} ({gap.percent}%)"


def _reason_rows(tour: str, inputs: Iterable[tuple[str, Tally]]) -> list[list[str]]:
    return [
        [tour, name, status, reason, str(count)]
        for name, tally in inputs for (status, reason), count in sorted(tally.reasons.items())
    ]


def _answers(report: CoverageReport, total: TourCoverage) -> list[str]:
    checks = input_checks(total)
    return [
        f"How complete: {checks.counts['covered']} of {checks.total} input checks covered "
        f"({checks.percent('covered')}%), five checks a match.",
        f"Missing most often: {_gap_cell(largest_missing(total))}",
        f"Unverifiable most often: {_gap_cell(largest_unknown(total))}",
        f"Largest gaps by tour: {', '.join(tours_with_largest_gaps(report)) or 'no classified tour'} "
        "(smallest share of checks covered)",
        f"Provable before the start: {checks.counts['covered']} of {checks.total} checks. "
        f"Missing {_share(checks, 'missing')}, unknown {_share(checks, 'unknown')}.",
    ]


def format_report(report: CoverageReport) -> str:
    window, total = report.window, all_tours(report)
    lines = [
        "Tennis coverage report",
        f"Matches starting {window.first_day} to {window.last_day} UTC, both days included",
        f"Data cutoff {_stamp(report.cutoff)}",
        "",
    ]
    if total.matches:
        shown = [*report.tours, total]
        lines += [*_answers(report, total), "", "Before the start (distinct scheduled singles)"]
        lines += _table([["Tour", "Input", "Matches", "Covered", "Missing", "Unknown"], *(
            [tour.tour, name, *_tally_cells(tour.inputs[name])] for tour in shown for name in PRE_MATCH_INPUTS)])
        lines += ["", "Largest gap by tour (missing plus unknown, then each alone)"]
        lines += _table([["Tour", "Largest gap", "Most missing", "Most unknown"], *(
            [tour.tour, _gap_cell(largest_gap(tour)), _gap_cell(largest_missing(tour)),
             _gap_cell(largest_unknown(tour))] if tour.matches else [tour.tour, "no matches", "-", "-"]
            for tour in report.tours)])
        lines += ["", "Distinct prop lines (player, match, stat, payout, line; all stats together)"]
        lines += _table([["Tour", "Before the start", "Unknown"], *(
            [tour.tour, str(tour.prop_lines["covered"]), str(tour.prop_lines["unknown"])] for tour in shown)])
        lines += ["", "After the match: box scores for both players (completed matches only)"]
        lines += _table([["Tour", "Completed", "Covered", "Missing", "Unknown"], *(
            [tour.tour, *_tally_cells(tour.box_scores)] for tour in shown)])
        lines += ["", "Why an input is missing or unknown"]
        lines += _table([["Tour", "Input", "Status", "Reason", "Matches"], *(
            row for tour in report.tours
            for row in _reason_rows(tour.tour, [*tour.inputs.items(), ("box scores", tour.box_scores)]))])
    else:
        lines.append("No counted matches in this window.")
    unclassified = ", ".join(f"{name} {n}" for name, n in sorted(report.unclassified_tours.items())) or "none"
    lines += [
        "",
        "Left out of every count",
        f"  Cancelled: {report.exclusions.cancelled}",
        f"  Not started by the cutoff: {report.exclusions.not_started_by_cutoff}",
        "  Doubles and team ties: never stored, so not counted here",
        "Counted, with a caveat",
        f"  Extra stored copies merged into one match: {report.exclusions.extra_copies}",
        f"  No start time, so nothing stored can be dated: {report.no_start_time}",
        f"  First stored after their start: {total.first_stored_after_start}",
        f"  Challenger with the men's tour unconfirmed (may be WTA 125): {report.challenger_unconfirmed}",
        f"  Unclassified tours: {unclassified}",
        "",
        "Limits",
        *(f"  - {limit}" for limit in LIMITATIONS),
    ]
    return "\n".join(lines)
