"""Turn a serve-point coverage report into terminal tables and JSON. Pure."""
from __future__ import annotations

from collections.abc import Sequence

from app.core.tennis_coverage_report import _stamp, _table, _tally_cells, _tally_json
from app.core.tennis_serve_coverage import (
    STAGES, Fingerprint, ServeCoverageReport, TourServeCoverage, TourSourceCheck, overall_verdict, total_check,
)

SCHEMA_VERSION = 1

LIMITATIONS = (
    "Covered means both players' values are stored now. It does not show they were known before the match.",
    "A box score links by the opponent's full name and the date window, never by winner or score.",
    "The research lookup also checks the score, so it can return fewer matches than are covered here.",
    "Serve points come from TennisMyLife only. A total of 0 there means not recorded and is stored empty.",
    "Box score means aces or double faults are stored. A row with serve points alone counts only as serve points.",
    "Only tracked players are stored, so an untracked opponent leaves a match missing.",
    "Completed includes retirements and walkovers, which may never get a box score.",
)


def _all_tours(report: ServeCoverageReport) -> TourServeCoverage:
    total = TourServeCoverage("ALL")
    for tour in report.tours:
        total.merge(tour)
    return total


def _check_json(check: TourSourceCheck) -> dict[str, object]:
    return {
        "tour": check.tour, "verdict": check.verdict, "eligible": check.eligible, "returned": check.returned,
        "lookup_failures": check.lookup_failures, "refused": dict(sorted(check.refused.items())),
        "both_sources": check.both_sources, "precedence_failures": check.precedence_failures,
        "proven": check.proven,
    }


def to_json(
    report: ServeCoverageReport, fingerprints: Sequence[Fingerprint], checks: Sequence[TourSourceCheck] | None,
) -> dict[str, object]:
    return {
        "schema_version": SCHEMA_VERSION,
        "window": {"first_day": report.window.first_day.isoformat(), "last_day": report.window.last_day.isoformat()},
        "cutoff_utc": _stamp(report.cutoff),
        "tours": [
            {"tour": tour.tour, **{name: _tally_json(tour.stages[name]) for name in STAGES}}
            for tour in (*report.tours, _all_tours(report))
        ],
        "exclusions": {"cancelled": report.exclusions.cancelled, "not_completed": report.not_completed,
                       "not_started_by_cutoff": report.exclusions.not_started_by_cutoff},
        "fingerprints": [
            {"source": f.source, "rows": f.rows, "serve_rows": f.serve_rows, "digest": f.digest} for f in fingerprints
        ],
        "source_check_verdict": None if checks is None else overall_verdict(checks),
        "source_check_not_judged": report.several_rows,
        "source_check": None if checks is None else [
            *(_check_json(c) for c in checks), {**_check_json(total_check(checks)), "verdict": overall_verdict(checks)},
        ],
        "limitations": list(LIMITATIONS),
    }


def _check_lines(checks: Sequence[TourSourceCheck], several_rows: int) -> list[str]:
    total = total_check(checks)
    return [
        "", f"Source check: {overall_verdict(checks)}",
        *_table([["Tour", "Verdict", "Eligible", "Returned", "Lookup failures", "Join refused", "Both sources",
                  "Precedence failures", "Both proven"], *(
            [c.tour, overall_verdict(checks) if c is total else c.verdict, str(c.eligible), str(c.returned),
             str(c.lookup_failures),
             ", ".join(f"{reason} {n}" for reason, n in sorted(c.refused.items())) or "0",
             str(c.both_sources), str(c.precedence_failures), str(c.proven)] for c in (*checks, total))]),
        f"Players not judged, several rows could be theirs: {several_rows}",
    ]


def format_report(
    report: ServeCoverageReport, fingerprints: Sequence[Fingerprint], checks: Sequence[TourSourceCheck] | None,
) -> str:
    window, shown = report.window, [*report.tours, _all_tours(report)]
    lines = [
        "Tennis serve-point coverage",
        f"Completed matches starting {window.first_day} to {window.last_day} UTC, both days included",
        f"Data cutoff {_stamp(report.cutoff)}",
        "",
        "Both players stored (completed singles)",
        *_table([["Tour", "Stored", "Completed", "Covered", "Missing", "Unknown"], *(
            [tour.tour, name, *_tally_cells(tour.stages[name])] for tour in shown for name in STAGES)]),
        "",
        "Why it is missing or unknown",
        *_table([["Tour", "Stored", "Status", "Reason", "Matches"], *(
            [tour.tour, name, status, reason, str(count)]
            for tour in report.tours for name in STAGES
            for (status, reason), count in sorted(tour.stages[name].reasons.items()))]),
    ]
    if checks is not None:
        lines += _check_lines(checks, report.several_rows)
    lines += [
        "", "Stored box scores dated in the window, as they are now",
        *_table([["Source", "Rows", "With serve points", "Fingerprint"], *(
            [f.source, str(f.rows), str(f.serve_rows), f.digest] for f in fingerprints)]),
        "",
        f"Left out: cancelled {report.exclusions.cancelled}, not started by the cutoff "
        f"{report.exclusions.not_started_by_cutoff}, not completed {report.not_completed}",
        "", "Limits", *(f"  - {limit}" for limit in LIMITATIONS),
    ]
    return "\n".join(lines)
