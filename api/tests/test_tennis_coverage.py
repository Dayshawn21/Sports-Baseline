"""Coverage rules and output on synthetic rows. Nothing here opens a database."""
from __future__ import annotations

import ast
import inspect
import json
import re
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from app.core import tennis_coverage as tc
from app.core import tennis_coverage_report as out
from app.ingest import tennis_coverage as cli
from app.repositories import tennis_coverage as repo

START = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
CUTOFF = datetime(2026, 12, 20, tzinfo=timezone.utc)
WINDOW = tc.Window(date(2026, 12, 8), date(2026, 12, 14))
ANA, BEA = 1, 2


def hours(n: float) -> datetime:
    """`n` hours after the start; negative is before."""
    return START + timedelta(hours=n)


def match(match_id: int = 10, **fields: object) -> tc.MatchRow:
    base = tc.MatchRow(
        match_id=match_id, start_utc=START, match_date=START.date(), tour="ATP", status="scheduled",
        created_at=hours(-48), p1_id=ANA, p2_id=BEA, p1_name="Ana One", p2_name="Bea Two",
        p1_tour="ATP", p2_tour="ATP")
    return replace(base, **fields)


def line(match_id: int = 10, **fields: object) -> tc.PropLineRow:
    base = tc.PropLineRow(match_id, ANA, "Aces", "standard", 5.5, source_start=None, fetched_at=hours(-5), frozen_at=None)
    return replace(base, **fields)


def box(player_id: int, opponent: str | None, **fields: object) -> tc.BoxScoreRow:
    return replace(tc.BoxScoreRow(player_id, "tennisabstract", START.date(), opponent, hours(24)), **fields)


def report(*matches: tc.MatchRow, cutoff: datetime = CUTOFF, **inputs: object) -> tc.CoverageReport:
    return tc.build_report(WINDOW, cutoff, tc.CoverageInputs(matches=matches, **inputs))


def tour(result: tc.CoverageReport, name: str = "ATP") -> tc.TourCoverage:
    return next(t for t in result.tours if t.tour == name)


def finding(tally: tc.Tally) -> tuple[str, str | None]:
    """The one match's status and reason."""
    assert tally.total == 1
    [status] = [s for s, n in tally.counts.items() if n]
    return status, next((reason for (_, reason) in tally.reasons), None)


@pytest.mark.parametrize(("stored", "expected"), [
    (hours(-1), ("covered", None)),
    (hours(0), ("missing", tc.STORED_LATE)),
    (hours(1), ("missing", tc.STORED_LATE)),
    (None, ("missing", tc.NOT_STORED)),
])
@pytest.mark.parametrize("column,name", [
    ("odds_at", tc.LINKED_ODDS), ("two_sided_at", tc.TWO_SIDED), ("forecast_at", tc.FORECAST)])
def test_an_insert_only_time_proves_or_rules_out_an_input(column, name, stored, expected) -> None:
    result = report(match(), times={10: tc.MatchInputTimes(**{column: stored})})

    assert finding(tour(result).inputs[name]) == expected


def test_an_overwritten_time_after_the_start_is_unknown_not_missing() -> None:
    result = report(match(), stats_at={ANA: hours(3), BEA: hours(-3)}, prop_lines=[line(fetched_at=hours(3))])

    assert finding(tour(result).inputs[tc.PLAYER_STATS]) == ("unknown", tc.RESTAMPED)
    assert finding(tour(result).inputs[tc.PROP_LINE]) == ("unknown", tc.RESTAMPED)


def test_a_frozen_row_proves_what_an_overwritten_time_lost() -> None:
    result = report(
        match(), stats_at={ANA: hours(3), BEA: hours(3)},
        frozen_stats_at={(10, ANA): hours(-1), (10, BEA): hours(-1)},
        prop_lines=[line(fetched_at=hours(3), frozen_at=hours(-1))])

    assert finding(tour(result).inputs[tc.PLAYER_STATS]) == ("covered", None)
    assert finding(tour(result).inputs[tc.PROP_LINE]) == ("covered", None)


def test_one_forecast_that_used_both_players_stats_proves_both() -> None:
    late = {ANA: hours(3), BEA: hours(3)}
    before = report(match(), stats_at=late, times={10: tc.MatchInputTimes(forecast_with_stats_at=hours(-1))})
    after = report(match(), stats_at=late, times={10: tc.MatchInputTimes(forecast_with_stats_at=hours(1))})

    assert finding(tour(before).inputs[tc.PLAYER_STATS]) == ("covered", None)
    assert finding(tour(after).inputs[tc.PLAYER_STATS]) == ("unknown", tc.RESTAMPED)


@pytest.mark.parametrize(("stats_at", "expected"), [
    ({ANA: hours(-3), BEA: hours(-3)}, ("covered", None)),
    ({ANA: hours(-3)}, ("missing", tc.NOT_STORED)),
    ({ANA: hours(3)}, ("missing", tc.NOT_STORED)),
    ({}, ("missing", tc.NOT_STORED)),
])
def test_both_players_need_stats_and_one_sure_gap_outweighs_a_doubt(stats_at, expected) -> None:
    assert finding(tour(report(match(), stats_at=stats_at)).inputs[tc.PLAYER_STATS]) == expected


def test_nothing_can_be_dated_for_a_match_with_no_start_time() -> None:
    result = report(match(start_utc=None), times={10: tc.MatchInputTimes(odds_at=hours(-5))})

    assert finding(tour(result).inputs[tc.LINKED_ODDS]) == ("unknown", tc.NO_START)
    assert finding(tour(result).inputs[tc.FORECAST]) == ("missing", tc.NOT_STORED)
    assert result.no_start_time == 1


def test_a_match_with_no_start_time_waits_for_its_day_to_end() -> None:
    result = report(match(start_utc=None), cutoff=hours(1))

    assert (tour(result).matches, result.exclusions.not_started_by_cutoff) == (0, 1)


def test_two_stored_copies_are_one_match_and_share_their_inputs() -> None:
    copy = match(11, start_utc=hours(4), p1_id=BEA, p2_id=ANA)
    result = report(match(), copy, times={
        10: tc.MatchInputTimes(odds_at=hours(-5)),
        11: tc.MatchInputTimes(odds_at=hours(-6), forecast_at=hours(-1), two_sided_at=hours(2)),
    }, prop_lines=[line(10), line(11)])

    atp = tour(result)
    assert (atp.matches, result.exclusions.extra_copies) == (1, 1)
    assert finding(atp.inputs[tc.LINKED_ODDS]) == ("covered", None)
    assert finding(atp.inputs[tc.FORECAST]) == ("covered", None)
    # Before one feed's start and after the other's.
    assert finding(atp.inputs[tc.TWO_SIDED]) == ("unknown", tc.STARTS_DISAGREE)
    assert atp.prop_lines == {"covered": 1}


def test_a_next_day_rematch_is_a_second_match() -> None:
    assert tour(report(match(), match(11, start_utc=hours(25)))).matches == 2


def test_lines_are_counted_once_each_and_the_match_once() -> None:
    lines = [
        line(), line(fetched_at=hours(-9)), line(fetched_at=hours(3)),
        line(line=6.5), line(payout="demon"), line(stat_type="Double Faults"), line(player_id=BEA),
        line(line=7.5, fetched_at=hours(3)),
    ]
    atp = tour(report(match(), prop_lines=lines))

    assert atp.prop_lines == {"covered": 5, "unknown": 1}
    assert finding(atp.inputs[tc.PROP_LINE]) == ("covered", None)


def test_a_line_fetched_after_its_own_start_is_not_pre_match() -> None:
    own_start = hours(-2)
    between = line(source_start=own_start, fetched_at=hours(-1))
    frozen_between = line(line=6.5, source_start=own_start, fetched_at=hours(-1), frozen_at=hours(-1))
    frozen_before = line(line=7.5, source_start=own_start, fetched_at=hours(-1), frozen_at=hours(-3))
    earlier_fetch = line(source_start=own_start, fetched_at=hours(-3))

    assert tour(report(match(), prop_lines=[between])).prop_lines == {"unknown": 1}
    assert tour(report(match(), prop_lines=[frozen_between])).prop_lines == {"unknown": 1}
    assert tour(report(match(), prop_lines=[frozen_before])).prop_lines == {"covered": 1}
    assert tour(report(match(), prop_lines=[between, earlier_fetch])).prop_lines == {"covered": 1}


def test_a_lines_own_start_does_not_date_a_match_with_no_start() -> None:
    result = report(match(start_utc=None), prop_lines=[line(source_start=START)])

    assert finding(tour(result).inputs[tc.PROP_LINE]) == ("unknown", tc.NO_START)


@pytest.mark.parametrize(("stored", "p1_tour", "p2_tour", "expected"), [
    ("ATP", "ATP", "ATP", "ATP"),
    ("wta", "WTA", "WTA", "WTA"),
    ("CHALLENGER", "ATP", "CHALLENGER", "CHALLENGER"),
    ("CHALLENGER", "WTA", "CHALLENGER", "WTA 125"),
    ("CHALLENGER", "CHALLENGER", None, "CHALLENGER"),
    ("CHALLENGER", "WTA", "ATP", "CHALLENGER"),
    ("ITF", "ATP", "ATP", "UNCLASSIFIED"),
    ("", None, None, "UNCLASSIFIED"),
])
def test_tour_classification(stored, p1_tour, p2_tour, expected) -> None:
    result = report(match(tour=stored, p1_tour=p1_tour, p2_tour=p2_tour))

    assert {t.tour: t.matches for t in result.tours if t.matches} == {expected: 1}


def test_unconfirmed_challenger_and_unclassified_matches_are_reported() -> None:
    result = report(
        match(10, tour="CHALLENGER"),
        match(11, tour="CHALLENGER", p1_id=3, p2_id=4, p1_tour="CHALLENGER", p2_tour=None),
        match(12, tour="ITF", p1_id=5, p2_id=6))

    assert result.challenger_unconfirmed == 1
    assert result.unclassified_tours == {"ITF": 1}


def test_only_started_uncancelled_matches_in_the_window_are_counted() -> None:
    def at(match_id: int, start: datetime, **fields: object) -> tc.MatchRow:
        return match(match_id, start_utc=start, match_date=start.date(), p1_id=match_id * 10,
                     p2_id=match_id * 10 + 1, **fields)

    day = timedelta(days=1)
    result = report(
        at(10, WINDOW.start), at(11, WINDOW.end - timedelta(seconds=1)),
        at(12, WINDOW.start - timedelta(seconds=1)), at(13, WINDOW.end),
        at(14, START, status="cancelled"), at(15, START + day), cutoff=WINDOW.end - day)

    # 11 starts on the last day, after this cutoff.
    assert tour(result).matches == 2
    assert (result.exclusions.cancelled, result.exclusions.not_started_by_cutoff) == (1, 1)


def test_a_cancelled_copy_never_moves_or_removes_a_live_match() -> None:
    after_midnight = WINDOW.start + timedelta(hours=1)
    live = match(11, start_utc=after_midnight, match_date=after_midnight.date())
    # Lower id and earlier start, on the day before the window.
    dead = match(10, start_utc=after_midnight - timedelta(hours=2), status="cancelled", tour="ITF",
                 match_date=WINDOW.first_day - timedelta(days=1), created_at=hours(-240))
    times = {11: tc.MatchInputTimes(odds_at=after_midnight - timedelta(hours=1))}

    alone, both = report(live, times=times), report(live, dead, times=times)

    for result in (alone, both):
        assert tour(result).matches == 1
        assert finding(tour(result).inputs[tc.LINKED_ODDS]) == ("covered", None)
        assert result.exclusions.cancelled == 0


def test_a_cancelled_copy_never_splits_live_copies() -> None:
    copies = [match(11, start_utc=hours(-1)), match(12, start_utc=hours(1))]
    cancelled = match(10, start_utc=hours(-12), status="cancelled")

    for rows in (copies, [*copies, cancelled]):
        result = report(*rows)
        assert (tour(result).matches, result.exclusions.cancelled) == (1, 0)


def test_a_cancelled_match_far_from_a_live_one_stays_an_exclusion() -> None:
    result = report(match(11), match(10, start_utc=hours(-13), status="cancelled"),
                    match(9, start_utc=None, status="cancelled"))

    assert (tour(result).matches, result.exclusions.cancelled) == (1, 2)


def test_a_cancelled_copy_joins_only_the_nearest_live_match() -> None:
    result = report(
        match(11), match(12, start_utc=hours(23)), match(10, start_utc=hours(11.9), status="cancelled"),
        times={10: tc.MatchInputTimes(odds_at=hours(-1))})

    assert (tour(result).matches, result.exclusions.extra_copies) == (2, 1)
    assert tour(result).inputs[tc.LINKED_ODDS].counts == {"covered": 1, "missing": 1}


def test_a_match_whose_copies_are_all_cancelled_is_one_exclusion() -> None:
    result = report(match(10, status="cancelled"), match(11, status="cancelled", start_utc=hours(2)))

    assert (tour(result).matches, result.exclusions.cancelled) == (0, 1)


def test_box_scores_use_completed_matches_only_as_their_denominator() -> None:
    result = report(
        match(10, status="completed"),
        match(11, p1_id=3, p2_id=4, status="scheduled"),
        match(12, p1_id=5, p2_id=6, status="live"),
        box_scores=[box(ANA, "Bea Two"), box(BEA, "Ana One")])

    assert tour(result).matches == 3
    assert finding(tour(result).box_scores) == ("covered", None)


@pytest.mark.parametrize(("rows", "expected"), [
    ([box(ANA, "Bea Two")], ("missing", tc.NOT_STORED)),
    ([box(ANA, "Bea Two"), box(BEA, "Cat Three")], ("missing", tc.NOT_STORED)),
    ([box(ANA, "Bea Two"), box(BEA, None)], ("unknown", tc.NO_OPPONENT)),
    ([box(ANA, "Bea Two"), box(BEA, "Ana One", fetched_at=CUTOFF + timedelta(hours=1))],
     ("unknown", tc.AFTER_CUTOFF)),
    ([box(ANA, "Bea Two"), box(BEA, "Ana One", match_date=date(2026, 11, 20))], ("missing", tc.NOT_STORED)),
    ([box(ANA, "Bea Two"), box(BEA, "Ana One", match_date=date(2026, 11, 30))], ("covered", None)),
])
def test_a_box_score_needs_both_players_and_the_right_opponent(rows, expected) -> None:
    assert finding(tour(report(match(status="completed"), box_scores=rows)).box_scores) == expected


@pytest.mark.parametrize(("opponent", "expected"), [
    ("Clara Two", ("missing", tc.NOT_STORED)),
    ("C. Two", ("missing", tc.NOT_STORED)),
    ("B. Two", ("unknown", tc.UNCLEAR_OPPONENT)),
    ("Two", ("unknown", tc.UNCLEAR_OPPONENT)),
    ("Beatriz Two", ("unknown", tc.UNCLEAR_OPPONENT)),
    ("Two, Bea", ("covered", None)),
    ("B\u00e9a Two Jr", ("covered", None)),
])
def test_a_shared_surname_is_not_the_same_opponent(opponent, expected) -> None:
    rows = [box(ANA, opponent), box(BEA, "Ana One")]

    assert finding(tour(report(match(status="completed"), box_scores=rows)).box_scores) == expected


@pytest.mark.parametrize(("stored", "label", "expected"), [
    ("B. Two", "B. Two", "unknown"),
    ("Two", "Two", "unknown"),
    ("A. Perez Garcia", "A. Perez Garcia", "unknown"),
    ("Ana Perez Garcia", "Ana Lopez Garcia", "unknown"),
    ("Ana Garcia", "Ana Lopez Garcia", "unknown"),
    ("Ana Lopez Garcia", "Ana Lopez", "unknown"),
    ("Ana Perez Garcia", "Ana Two", "missing"),
    ("Ana Perez Garcia", "Garcia, Ana Perez", "covered"),
    ("Ana M. Two", "Ana M. Two", "covered"),
    ("Dusan Lajovic", "D. Lajovic", "covered"),
    ("Coleman Wong", "Coleman Chak Lam Wong", "covered"),
])
def test_only_a_full_matching_name_or_a_known_alias_is_proof(stored, label, expected) -> None:
    rows = [box(ANA, label), box(BEA, "Ana One")]
    result = report(match(status="completed", p2_name=stored), box_scores=rows)

    assert finding(tour(result).box_scores)[0] == expected


def test_a_shared_double_surname_is_not_proof() -> None:
    brothers = match(status="completed", p2_name="Bea Carreno Busta")
    rows = [box(ANA, "Jose Carreno Busta"), box(BEA, "Ana One")]

    assert finding(tour(report(brothers, box_scores=rows)).box_scores) == ("unknown", tc.UNCLEAR_OPPONENT)


def test_one_box_score_cannot_cover_two_meetings() -> None:
    first = match(10, status="completed")
    # Outside the window, but close enough to own the same row.
    second = match(11, status="completed", start_utc=START + timedelta(days=6), match_date=date(2026, 12, 16))
    one = [box(ANA, "Bea Two"), box(BEA, "Ana One")]
    two = [*one, *(replace(row, match_date=date(2026, 12, 13)) for row in one)]

    assert finding(tour(report(first, second, box_scores=one)).box_scores) == ("unknown", tc.SHARED_BOX_SCORE)
    assert finding(tour(report(first, second, box_scores=two)).box_scores) == ("covered", None)


def _mixed_report() -> tc.CoverageReport:
    """Three ATP matches: one covered, one unknown, one missing. One WTA match with nothing."""
    return report(
        match(10), match(11, p1_id=3, p2_id=4), match(12, p1_id=5, p2_id=6),
        match(13, p1_id=7, p2_id=8, tour="WTA", p1_tour="WTA", p2_tour="WTA"),
        times={10: tc.MatchInputTimes(hours(-9), hours(-8), hours(-7)), 11: tc.MatchInputTimes(odds_at=hours(-9))},
        stats_at={1: hours(-3), 2: hours(-3), 3: hours(3), 4: hours(3)},
        prop_lines=[line(10)])


def test_percentages_use_the_tour_denominator_and_add_up() -> None:
    atp = tour(_mixed_report())

    for tally in atp.inputs.values():
        assert sum(tally.counts.values()) == tally.total == atp.matches == 3
    stats = atp.inputs[tc.PLAYER_STATS]
    assert [stats.percent(s) for s in ("covered", "missing", "unknown")] == [33.3, 33.3, 33.3]
    assert atp.inputs[tc.LINKED_ODDS].percent("covered") == 66.7


def test_gaps_keep_missing_apart_from_unknown_and_name_ties() -> None:
    result = _mixed_report()
    atp = tour(result)

    assert out.largest_gap(atp) == out.Gap((tc.TWO_SIDED, tc.FORECAST, tc.PLAYER_STATS, tc.PROP_LINE), 2, 3)
    assert out.largest_missing(atp) == out.Gap((tc.TWO_SIDED, tc.FORECAST, tc.PROP_LINE), 2, 3)
    assert out.largest_unknown(atp) == out.Gap((tc.PLAYER_STATS,), 1, 3)
    assert out.largest_unknown(tour(result, "WTA")) is None
    assert out.tours_with_largest_gaps(result) == ("WTA",)


def test_an_empty_window_reports_zeros_and_no_percentages() -> None:
    result = report()
    body = json.loads(json.dumps(out.to_json(result)))

    assert "No counted matches in this window." in out.format_report(result)
    assert body["all_tours"]["matches"] == 0
    assert body["all_tours"]["pre_match"][tc.FORECAST]["covered"] == {"count": 0, "percent": None}
    assert body["all_tours"]["largest_gap"] is None
    assert body["tours_with_largest_gaps"] == []


def test_the_summary_never_claims_proof_the_table_denies() -> None:
    text = out.format_report(report(match(), times={10: tc.MatchInputTimes(forecast_at=hours(1))}))

    assert "Provable before the start: 0 of 5 checks. Missing 5 (100.0%), unknown 0 (0.0%)." in text


def test_a_tour_with_no_completed_match_prints_a_dash() -> None:
    text = out.format_report(_mixed_report())

    assert re.search(r"^ATP +0 +- +- +-$", text, re.MULTILINE)


def test_the_report_states_its_window_cutoff_and_limits() -> None:
    text = out.format_report(_mixed_report())

    assert "2026-12-08 to 2026-12-14 UTC" in text and "2026-12-20T00:00:00+00:00" in text
    assert all(limit in text for limit in out.LIMITATIONS)


def test_row_order_does_not_change_the_output() -> None:
    matches = [match(10), match(11, p1_id=3, p2_id=4, tour="ITF"), match(12, p1_id=5, p2_id=6, tour="UTR")]
    lines = [line(), line(line=6.5), line(player_id=BEA, fetched_at=hours(2))]
    first = report(*matches, prop_lines=lines)
    second = report(*matches[::-1], prop_lines=lines[::-1])

    assert json.dumps(out.to_json(first)) == json.dumps(out.to_json(second))
    assert out.format_report(first) == out.format_report(second)


def test_prop_lines_are_never_split_by_stat() -> None:
    """Ace and total-games counts stay unseen until their registered period ends."""
    result = report(match(), prop_lines=[line(), line(stat_type="Total Games")])

    for text in (out.format_report(result), json.dumps(out.to_json(result))):
        assert "Aces" not in text and "Total Games" not in text


def test_the_dates_are_whole_utc_days_and_the_cutoff_defaults_to_now() -> None:
    window, cutoff, path = cli.parse_args(["--start", "2026-12-08", "--end", "2026-12-08"], CUTOFF)

    assert (window.end - window.start, cutoff, path) == (timedelta(days=1), CUTOFF, None)


@pytest.mark.parametrize("extra", [
    ["--end", "2026-12-07"],
    ["--end", "2026-12-09", "--cutoff", "2026-12-21T00:00:00Z"],
    ["--end", "2026-12-09", "--cutoff", "2026-12-10T00:00:00"],
])
def test_a_backwards_window_or_a_future_or_naive_cutoff_is_refused(extra) -> None:
    with pytest.raises(SystemExit):
        cli.parse_args(["--start", "2026-12-08", *extra], CUTOFF)


def _sql() -> str:
    strings = [n.value for n in ast.walk(ast.parse(inspect.getsource(repo)))
               if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    return "\n".join(s for s in strings if "SELECT" in s and "FROM" in s)


def test_the_queries_name_no_outcome_column_and_no_write() -> None:
    sql = _sql()
    words = set(re.findall(r"[a-z_0-9]+", sql.lower()))

    assert "player_match_stats" in words
    assert not words & {"winner_id", "score", "result", "p_over", "p_under", "p_push", "hit_probability",
                        "recommendation", "confidence", "raw_json"}
    assert not words & {"insert", "update", "delete", "truncate", "alter", "drop", "create", "into"}
    # Allowed only as null checks.
    for column in ("p1_ensemble_prob", "aces", "double_faults", "p1_odds", "p2_odds"):
        uses = re.findall(rf"\b{column}\b(.{{0,12}})", sql)
        assert uses and all(after.startswith(" IS NOT NULL") for after in uses)


def test_no_row_type_carries_an_outcome() -> None:
    for row in (tc.MatchRow, tc.MatchInputTimes, tc.PropLineRow, tc.BoxScoreRow):
        assert not {"winner_id", "score", "result"} & set(row.__dataclass_fields__)
