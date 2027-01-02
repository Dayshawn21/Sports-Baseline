"""Serve-point coverage rules and the source check, on synthetic rows."""
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.box_score_join import BoxScoreCandidate, JoinResult
from app.core.tennis_coverage import MatchRow, Window
from app.core.tennis_serve_coverage import (
    ANY_SOURCE, NO_WINNER, SERVE_POINTS, STAGES, TML_BOX_SCORE, EligibleServe, Fingerprint, ServeBoxRow,
    SourceJoins, build_serve_report, check_sources, overall_verdict, total_check,
)
from app.core.tennis_serve_coverage_report import format_report, to_json
from app.core.tennismylife import ServePoints, StoredServePoints
from app.ingest.tennis_serve_coverage import parse_args

DAY = date(2026, 5, 20)
START = datetime(2026, 5, 20, 12, tzinfo=UTC)
CUTOFF = START + timedelta(days=5)
WINDOW = Window(DAY, DAY)
POINTS = ServePoints(60, 40, 30, 12)
NO_BOX = JoinResult(None, "no_candidate")


def _match(match_id: int = 1, *, tour: str = "ATP", players: str = "ATP", status: str = "completed",
           p1: int = 1, p2: int = 2, start: datetime = START) -> MatchRow:
    return MatchRow(match_id, start, start.date(), tour, status, START - timedelta(days=1), p1, p2,
                    f"Ana Name{p1}", f"Bea Name{p2}", players, players)


def _box(player: int, opponent: str, *, stats_id: int, source: str = "tennismylife",
         serve: ServePoints | None = POINTS, fetched_at: datetime = START) -> ServeBoxRow:
    return ServeBoxRow(player, source, DAY, opponent, fetched_at, stats_id, serve)


def _both(**fields: object) -> list[ServeBoxRow]:
    return [_box(1, "Bea Name2", stats_id=11, **fields), _box(2, "Ana Name1", stats_id=12, **fields)]


def _counts(matches: list[MatchRow], rows: list[ServeBoxRow], tour: str = "ATP") -> dict[str, dict[str, int]]:
    tours = {t.tour: t for t in build_serve_report(WINDOW, CUTOFF, matches, rows).tours}
    return {name: dict(tours[tour].stages[name].counts) for name in STAGES}


@pytest.mark.parametrize(("rows", "expected"), [
    (_both(), ("covered", "covered", "covered")),
    (_both(serve=None), ("covered", "covered", "missing")),
    (_both(source="tennisabstract", serve=None), ("covered", "missing", "missing")),
    (_both()[:1], ("missing", "missing", "missing")),
    ([], ("missing", "missing", "missing")),
    (_both(fetched_at=CUTOFF + timedelta(hours=1)), ("unknown", "unknown", "unknown")),
])
def test_each_stage_shows_where_serve_points_are_lost(rows, expected) -> None:
    assert _counts([_match()], rows) == {name: {status: 1} for name, status in zip(STAGES, expected, strict=True)}


def test_one_player_without_serve_points_leaves_the_match_missing() -> None:
    rows = [_box(1, "Bea Name2", stats_id=11), _box(2, "Ana Name1", stats_id=12, serve=None)]
    assert _counts([_match()], rows)[SERVE_POINTS] == {"missing": 1}


@pytest.mark.parametrize(("tour", "players", "shown"), [
    ("ATP", "ATP", "ATP"), ("WTA", "WTA", "WTA"), ("CHALLENGER", "ATP", "CHALLENGER"), ("CHALLENGER", "WTA", "WTA 125"),
    ("ITF", "ATP", "UNCLASSIFIED"),
])
def test_every_tour_keeps_its_own_denominator(tour, players, shown) -> None:
    report = build_serve_report(WINDOW, CUTOFF, [_match(tour=tour, players=players)], _both())
    assert {t.tour for t in report.tours if t.stages[SERVE_POINTS].total} == {shown}


def test_only_completed_matches_are_counted_and_copies_count_once() -> None:
    matches = [_match(), _match(2, start=START + timedelta(hours=2)), _match(3, status="scheduled", p1=3, p2=4),
               _match(4, status="cancelled", p1=5, p2=6)]
    report = build_serve_report(WINDOW, CUTOFF, matches, _both())
    assert report.tours[0].stages[SERVE_POINTS].total == 1
    assert (report.not_completed, report.exclusions.cancelled) == (1, 1)
    assert [item.stats_id for item in report.eligible] == [11, 12]


def test_a_rematch_that_could_own_the_row_is_not_eligible() -> None:
    matches = [_match(), _match(2, start=START + timedelta(days=2))]
    report = build_serve_report(WINDOW, CUTOFF, matches, _both())
    assert report.tours[0].stages[SERVE_POINTS].counts == {"unknown": 1}
    assert report.eligible == []


def _join(source: str, *, aces: int | None = 5) -> JoinResult:
    return JoinResult(BoxScoreCandidate(1, DAY, "W", "Bea Name2", "6-4 6-4", aces, None, None, source=source), "joined")


PAIR = (1, 1)
ELIGIBLE = [EligibleServe(PAIR, "ATP", 11, POINTS)]
TML, TA = _join("tennismylife"), _join("tennisabstract")
GOOD = SourceJoins(TML, TA, TA)
FOUND = StoredServePoints(11, POINTS, "tennismylife", (11,))


@pytest.mark.parametrize(("looked_up", "joins", "verdict"), [
    ({PAIR: FOUND}, {PAIR: GOOD}, "PASS"),
    ({}, {PAIR: GOOD}, "FAIL"),
    ({PAIR: replace(FOUND, points=ServePoints(60, 40, 30, 13))}, {PAIR: GOOD}, "FAIL"),
    ({PAIR: replace(FOUND, stats_id=10, copies=(10, 11))}, {PAIR: GOOD}, "PASS"),
    ({PAIR: replace(FOUND, stats_id=99, copies=(99,))}, {PAIR: GOOD}, "FAIL"),
    ({PAIR: replace(FOUND, source="tennisabstract")}, {PAIR: GOOD}, "FAIL"),
    ({PAIR: FOUND}, {PAIR: SourceJoins(TML, TA, TML)}, "FAIL"),
    ({PAIR: FOUND}, {PAIR: SourceJoins(TML, TA, JoinResult(None, "ambiguous"))}, "FAIL"),
    ({PAIR: FOUND}, {PAIR: SourceJoins(TML, NO_BOX, TML)}, "INSUFFICIENT EVIDENCE"),
    ({PAIR: FOUND}, {PAIR: SourceJoins(TML, _join("tennisabstract", aces=None), TML)}, "INSUFFICIENT EVIDENCE"),
    ({}, {PAIR: SourceJoins(JoinResult(None, "score_mismatch"), TA, TA)}, "INSUFFICIENT EVIDENCE"),
    ({}, {}, "INSUFFICIENT EVIDENCE"),
])
def test_the_source_check_verdict(looked_up, joins, verdict) -> None:
    assert total_check(check_sources(ELIGIBLE, looked_up, joins)).verdict == verdict


def test_nothing_eligible_is_insufficient_evidence() -> None:
    assert total_check(check_sources([], {}, {})).verdict == "INSUFFICIENT EVIDENCE"


def test_one_missing_row_fails_a_check_that_otherwise_passes() -> None:
    other = (2, 1)
    eligible = [*ELIGIBLE, EligibleServe(other, "WTA", 12, POINTS)]
    checks = check_sources(eligible, {PAIR: FOUND}, {PAIR: GOOD, other: GOOD})
    assert [(c.tour, c.verdict) for c in checks] == [("ATP", "PASS"), ("WTA", "FAIL")]
    assert total_check(checks).verdict == "FAIL"


def test_refused_rows_are_counted_by_reason() -> None:
    other = (2, 1)
    eligible = [*ELIGIBLE, EligibleServe(other, "ATP", 12, POINTS)]
    [check] = check_sources(eligible, {}, {PAIR: SourceJoins(JoinResult(None, "score_mismatch"), TA, TA)})
    assert check.refused == {"score_mismatch": 1, NO_WINNER: 1}


def test_output_names_each_tour_the_verdict_and_the_fingerprint() -> None:
    report = build_serve_report(WINDOW, CUTOFF, [_match()], _both())
    prints = [Fingerprint("tennismylife", 2, 2, "abc")]
    checks = check_sources(ELIGIBLE, {}, {PAIR: GOOD})
    shown, payload = format_report(report, prints, checks), to_json(report, prints, checks)
    assert "Source check: FAIL" in shown and "abc" in shown and "WTA 125" in shown
    assert [t["tour"] for t in payload["tours"]] == ["ATP", "WTA", "CHALLENGER", "WTA 125", "ALL"]
    assert payload["tours"][0][SERVE_POINTS]["covered"] == {"count": 1, "percent": 100.0}
    assert payload["tours"][1][ANY_SOURCE]["covered"]["percent"] is None
    assert payload["tours"][0][TML_BOX_SCORE]["denominator"] == 1
    assert to_json(report, prints, None)["source_check"] is None
    assert "Source check" not in format_report(report, prints, None)


@pytest.mark.parametrize("extra", [["--end", "2026-05-19"], ["--end", "2026-05-20", "--cutoff", "2027-01-01T00:00:00+00:00"],
                                   ["--end", "2026-05-20", "--cutoff", "2026-05-21T00:00:00"]])
def test_a_backwards_window_or_bad_cutoff_is_refused(extra) -> None:
    with pytest.raises(SystemExit):
        parse_args(["--start", "2026-05-20", *extra], CUTOFF)


def test_two_stored_rows_are_never_narrowed_to_the_one_with_serve_points() -> None:
    rows = [*_both(), _box(1, "Bea Name2", stats_id=10, serve=None)]
    report = build_serve_report(WINDOW, CUTOFF, [_match()], rows)
    assert [item.stats_id for item in report.eligible] == [12]
    assert report.several_rows == 1
    assert "several rows could be theirs: 1" in format_report(report, [], [])


def test_a_tour_whose_rows_were_all_refused_blocks_an_overall_pass() -> None:
    refused = (2, 1)
    joins = {PAIR: GOOD, refused: SourceJoins(JoinResult(None, "score_mismatch"), TA, TA)}
    checks = check_sources([*ELIGIBLE, EligibleServe(refused, "WTA", 12, POINTS)], {PAIR: FOUND}, joins)
    assert total_check(checks).verdict == "PASS"
    assert overall_verdict(checks) == "INSUFFICIENT EVIDENCE"
    payload = to_json(build_serve_report(WINDOW, CUTOFF, [_match()], _both()), [], checks)
    assert [(row["tour"], row["verdict"]) for row in payload["source_check"]] == [
        ("ATP", "PASS"), ("WTA", "INSUFFICIENT EVIDENCE"), ("ALL", "INSUFFICIENT EVIDENCE")]
    assert overall_verdict(check_sources(ELIGIBLE, {PAIR: FOUND}, joins)) == "PASS"
    assert overall_verdict(check_sources(ELIGIBLE, {}, joins)) == "FAIL"


def test_two_half_proofs_on_different_matches_are_not_a_pass() -> None:
    other = (2, 2)
    joins = {PAIR: SourceJoins(TML, NO_BOX, TML), other: SourceJoins(JoinResult(None, "score_mismatch"), TA, TA)}
    checks = check_sources([*ELIGIBLE, EligibleServe(other, "ATP", 12, POINTS)], {PAIR: FOUND}, joins)
    assert (checks[0].returned, checks[0].both_sources, checks[0].proven) == (1, 1, 0)
    assert overall_verdict(checks) == "INSUFFICIENT EVIDENCE"


def test_a_row_with_only_serve_points_counts_as_serve_points_and_is_eligible() -> None:
    rows = [replace(row, has_stats=False) for row in _both()]
    assert _counts([_match()], rows) == {ANY_SOURCE: {"missing": 1}, TML_BOX_SCORE: {"missing": 1}, SERVE_POINTS: {"covered": 1}}
    assert len(build_serve_report(WINDOW, CUTOFF, [_match()], rows).eligible) == 2
