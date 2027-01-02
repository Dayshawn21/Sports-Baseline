"""Which inputs each tennis match had stored before it started, and which cannot be proven.

Counts only. No winner, score or result reaches this module. Pure: the caller supplies
every row and the cutoff.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal, TypeVar

from app.core.box_score_join import WINDOW_AFTER, WINDOW_BEFORE
from app.core.tennis_format import display_tour
from app.core.tennis_match_repeats import MAX_START_GAP, StoredMatch, best_copy_ids, dropped_copies
from app.core.tennis_names import normalize_name
from app.core.tennis_odds_events import _tokens, _without_suffix

Status = Literal["covered", "missing", "unknown"]

LINKED_ODDS = "linked odds event"
TWO_SIDED = "two-sided price"
FORECAST = "forecast"
PLAYER_STATS = "both players' stats"
PROP_LINE = "prop line"
PRE_MATCH_INPUTS = (LINKED_ODDS, TWO_SIDED, FORECAST, PLAYER_STATS, PROP_LINE)

WTA_125 = "WTA 125"
TOURS = ("ATP", "WTA", "CHALLENGER", WTA_125)
UNCLASSIFIED = "UNCLASSIFIED"

NOT_STORED = "nothing stored"
STORED_LATE = "first stored after the start"
NO_START = "match has no start time"
RESTAMPED = "stored time was overwritten after the start"
STARTS_DISAGREE = "stored between two feeds' start times"
AFTER_CUTOFF = "stored time was overwritten after the cutoff"
NO_OPPONENT = "box score has no opponent name"
UNCLEAR_OPPONENT = "box score opponent name is unclear"
SHARED_BOX_SCORE = "two meetings could own one box score"

# A box score can belong to any match this far from its date, so the caller loads this many
# days around the window to see a rival meeting.
RIVAL_MARGIN = WINDOW_BEFORE + WINDOW_AFTER + timedelta(days=1)


@dataclass(frozen=True)
class Window:
    """Whole UTC days, both included."""

    first_day: date
    last_day: date

    def __post_init__(self) -> None:
        if self.last_day < self.first_day:
            raise ValueError(f"The window ends ({self.last_day}) before it starts ({self.first_day})")

    @property
    def start(self) -> datetime:
        return datetime.combine(self.first_day, time(), UTC)

    @property
    def end(self) -> datetime:
        """Exclusive."""
        return datetime.combine(self.last_day + timedelta(days=1), time(), UTC)


@dataclass(frozen=True)
class MatchRow:
    match_id: int
    start_utc: datetime | None
    match_date: date
    tour: str
    status: str
    created_at: datetime
    p1_id: int
    p2_id: int
    p1_name: str
    p2_name: str
    p1_tour: str | None
    p2_tour: str | None


@dataclass(frozen=True)
class MatchInputTimes:
    """First stored times from insert-only tables. None means no such row."""

    odds_at: datetime | None = None
    two_sided_at: datetime | None = None
    forecast_at: datetime | None = None
    forecast_with_stats_at: datetime | None = None


@dataclass(frozen=True)
class PropLineRow:
    """One line under one source start, however often it was fetched."""

    match_id: int
    player_id: int
    stat_type: str
    payout: str
    line: float
    source_start: datetime | None
    """The start PrizePicks gave, which can be earlier than the match feed's."""
    fetched_at: datetime | None
    """Earliest time still stored. A same-day refresh moves it."""
    frozen_at: datetime | None
    """Earliest frozen projection of the line. Never moves."""


@dataclass(frozen=True)
class BoxScoreRow:
    player_id: int
    source: str
    match_date: date
    opponent_name: str | None
    fetched_at: datetime


RowT = TypeVar("RowT", bound=BoxScoreRow)


@dataclass(frozen=True)
class CoverageInputs:
    matches: Sequence[MatchRow] = ()
    times: Mapping[int, MatchInputTimes] = field(default_factory=dict)
    stats_at: Mapping[int, datetime] = field(default_factory=dict)
    """Player to the time their rolling stats were last rewritten."""
    frozen_stats_at: Mapping[tuple[int, int], datetime] = field(default_factory=dict)
    """(match, player) to the first frozen prop projection that used the player's stats."""
    prop_lines: Sequence[PropLineRow] = ()
    box_scores: Sequence[BoxScoreRow] = ()
    """Only rows with aces or double faults."""


@dataclass(frozen=True)
class Finding:
    status: Status
    reason: str | None = None


COVERED = Finding("covered")


@dataclass
class Tally:
    counts: Counter[str] = field(default_factory=Counter)
    reasons: Counter[tuple[str, str]] = field(default_factory=Counter)

    def add(self, finding: Finding) -> None:
        self.counts[finding.status] += 1
        if finding.reason:
            self.reasons[(finding.status, finding.reason)] += 1

    def merge(self, other: Tally) -> None:
        self.counts.update(other.counts)
        self.reasons.update(other.reasons)

    @property
    def total(self) -> int:
        return self.counts.total()

    def percent(self, status: Status) -> float | None:
        return round(100 * self.counts[status] / self.total, 1) if self.total else None


@dataclass
class TourCoverage:
    tour: str
    matches: int = 0
    first_stored_after_start: int = 0
    inputs: dict[str, Tally] = field(default_factory=lambda: {name: Tally() for name in PRE_MATCH_INPUTS})
    prop_lines: Counter[str] = field(default_factory=Counter)
    box_scores: Tally = field(default_factory=Tally)

    def merge(self, other: TourCoverage) -> None:
        self.matches += other.matches
        self.first_stored_after_start += other.first_stored_after_start
        self.prop_lines.update(other.prop_lines)
        self.box_scores.merge(other.box_scores)
        for name, tally in other.inputs.items():
            self.inputs[name].merge(tally)


@dataclass
class Exclusions:
    cancelled: int = 0
    not_started_by_cutoff: int = 0
    extra_copies: int = 0
    """Stored copies merged into a counted match, so no match is lost."""


@dataclass
class CoverageReport:
    window: Window
    cutoff: datetime
    tours: list[TourCoverage]
    exclusions: Exclusions
    no_start_time: int = 0
    challenger_unconfirmed: int = 0
    unclassified_tours: Counter[str] = field(default_factory=Counter)


@dataclass(frozen=True)
class MatchGroup:
    """One match with every stored copy of it."""

    copies: tuple[MatchRow, ...]

    @property
    def live(self) -> tuple[MatchRow, ...]:
        """The copies that describe the match. A cancelled one counts only when nothing else is stored."""
        return tuple(copy for copy in self.copies if copy.status != "cancelled") or self.copies

    @property
    def main(self) -> MatchRow:
        return self.live[0]

    @property
    def ids(self) -> tuple[int, ...]:
        return tuple(copy.match_id for copy in self.copies)

    @property
    def starts(self) -> list[datetime]:
        return [copy.start_utc for copy in self.live if copy.start_utc is not None]

    @property
    def cancelled(self) -> bool:
        return all(copy.status == "cancelled" for copy in self.copies)

    @property
    def completed(self) -> bool:
        return any(copy.status == "completed" for copy in self.copies)

    @property
    def pair(self) -> frozenset[int]:
        return frozenset((self.main.p1_id, self.main.p2_id))

    def in_window(self, window: Window) -> bool:
        if self.starts:
            return window.start <= min(self.starts) < window.end
        return window.first_day <= self.main.match_date <= window.last_day

    def started_by(self, cutoff: datetime) -> bool:
        if self.starts:
            return min(self.starts) <= cutoff
        # With no start time, only a finished day is known to be past.
        return datetime.combine(self.main.match_date + timedelta(days=1), time(), UTC) <= cutoff


def _merge_copies(matches: Iterable[MatchRow]) -> list[tuple[MatchRow, ...]]:
    by_id = {match.match_id: match for match in matches}
    stored = [StoredMatch(m.match_id, m.start_utc, m.p1_id, m.p2_id, m.status == "completed") for m in by_id.values()]
    dropped = dropped_copies(stored)
    return [tuple(by_id[i] for i in (kept, *dropped.get(kept, ()))) for kept in sorted(best_copy_ids(stored))]


def _start_gap(match: MatchRow, copies: Iterable[MatchRow]) -> timedelta:
    starts = [copy.start_utc for copy in copies if copy.start_utc is not None]
    if match.start_utc is None or not starts:
        return timedelta.max
    return min(abs(match.start_utc - start) for start in starts)


def group_copies(matches: Sequence[MatchRow]) -> list[MatchGroup]:
    """Live copies are merged alone first, so a cancelled one can never split or join live matches."""
    live = _merge_copies(m for m in matches if m.status != "cancelled")
    by_pair: dict[frozenset[int], list[int]] = defaultdict(list)
    for index, copies in enumerate(live):
        by_pair[frozenset((copies[0].p1_id, copies[0].p2_id))].append(index)
    attached: dict[int, list[MatchRow]] = defaultdict(list)
    unmatched = []
    for match in sorted((m for m in matches if m.status == "cancelled"), key=lambda m: m.match_id):
        gaps = [(_start_gap(match, live[i]), i) for i in by_pair.get(frozenset((match.p1_id, match.p2_id)), ())]
        gap, nearest = min(gaps, default=(timedelta.max, -1))
        if gap <= MAX_START_GAP:
            attached[nearest].append(match)
        else:
            unmatched.append(match)
    return [
        *(MatchGroup((*copies, *attached[index])) for index, copies in enumerate(live)),
        *(MatchGroup(copies) for copies in _merge_copies(unmatched)),
    ]


def coverage_tour(match: MatchRow) -> str:
    tour = display_tour(match.tour, match.p1_tour, match.p2_tour)
    return tour if tour in TOURS else UNCLASSIFIED


def _mens_tour_unconfirmed(match: MatchRow) -> bool:
    tours = {(tour or "").strip().upper() for tour in (match.p1_tour, match.p2_tour)}
    return "ATP" not in tours or "WTA" in tours


def judge(
    starts: Sequence[datetime], *, fixed: Iterable[datetime | None] = (), moving: Iterable[datetime | None] = (),
) -> Finding:
    """Whether stored times prove an input existed before the start.

    `fixed` times are written once. `moving` times are rewritten on refresh, so one at or
    after the start says nothing about when the row first appeared.
    """
    fixed_times = [t for t in fixed if t is not None]
    moving_times = [t for t in moving if t is not None]
    if not fixed_times and not moving_times:
        return Finding("missing", NOT_STORED)
    if not starts:
        return Finding("unknown", NO_START)
    # Feeds can disagree on the start, so proof must precede the earliest one.
    if min([*fixed_times, *moving_times]) < min(starts):
        return COVERED
    if moving_times:
        return Finding("unknown", RESTAMPED)
    if min(fixed_times) < max(starts):
        return Finding("unknown", STARTS_DISAGREE)
    return Finding("missing", STORED_LATE)


def both(first: Finding, second: Finding) -> Finding:
    """A match needs both players, so the worse player decides; a proven gap beats a doubt."""
    for status in ("missing", "unknown"):
        for finding in (first, second):
            if finding.status == status:
                return finding
    return COVERED


def _player_stats(group: MatchGroup, inputs: CoverageInputs) -> Finding:
    shared = [inputs.times[i].forecast_with_stats_at for i in group.ids if i in inputs.times]

    def player(player_id: int) -> Finding:
        frozen = [inputs.frozen_stats_at.get((i, player_id)) for i in group.ids]
        return judge(group.starts, fixed=[*shared, *frozen], moving=[inputs.stats_at.get(player_id)])

    return both(player(group.main.p1_id), player(group.main.p2_id))


def _judge_line(group: MatchGroup, row: PropLineRow) -> Finding:
    """A line is pre-match only before its own start too. Without a match start it stays undated."""
    own = [row.source_start] if group.starts and row.source_start else []
    return judge([*group.starts, *own], fixed=[row.frozen_at], moving=[row.fetched_at])


def _prop_lines(group: MatchGroup, lines: Mapping[int, Sequence[PropLineRow]]) -> dict[tuple, Finding]:
    """One finding per distinct line across the match's copies."""
    by_line: dict[tuple, list[PropLineRow]] = defaultdict(list)
    for match_id in group.ids:
        for row in lines.get(match_id, ()):
            by_line[(row.player_id, row.stat_type, row.payout, row.line)].append(row)
    return {
        key: _any_line(_judge_line(group, row) for row in rows)
        for key, rows in by_line.items()
    }


def _any_line(findings: Iterable[Finding]) -> Finding:
    best = {finding.status: finding for finding in findings}
    return best.get("covered") or best.get("unknown") or best.get("missing") or Finding("missing", NOT_STORED)


def _pre_match(group: MatchGroup, inputs: CoverageInputs, lines: Mapping[tuple, Finding]) -> dict[str, Finding]:
    times = [inputs.times[i] for i in group.ids if i in inputs.times]
    return {
        LINKED_ODDS: judge(group.starts, fixed=[t.odds_at for t in times]),
        TWO_SIDED: judge(group.starts, fixed=[t.two_sided_at for t in times]),
        FORECAST: judge(group.starts, fixed=[t.forecast_at for t in times]),
        PLAYER_STATS: _player_stats(group, inputs),
        PROP_LINE: _any_line(lines.values()),
    }


def _full_name(tokens: Sequence[str]) -> bool:
    return len(tokens) > 1 and len(tokens[0]) > 1 and len(tokens[-1]) > 1


def _names_opponent(stored: str, label: str) -> Literal["same", "unclear", "other"]:
    """Whether a box score's opponent label names this player.

    `names_player` matches on surname alone, which the grading join backs up with the score.
    This report never reads a score, so only the same full name, in any order or under a known
    alias, is proof. Anything that could still be the player is unclear.
    """
    name, other = (_without_suffix(_tokens(normalize_name(value))) for value in (stored, label))
    if not name or not other:
        return "unclear"
    if sorted(name) == sorted(other):
        return "same" if _full_name(name) else "unclear"
    if name[-1] not in other:
        # One feed can drop a second surname: "Ana Lopez" for Ana Lopez Garcia.
        return "unclear" if len(other) > 1 and name[0] in other and set(other) < set(name) else "other"
    given = list(other)
    given.remove(name[-1])
    if len(name) == 1 or not given or set(given) & set(name) or any(token[0] == name[0][0] for token in given):
        return "unclear"
    return "other"


def _could_own(match: MatchRow, box_date: date) -> bool:
    return match.match_date - WINDOW_BEFORE <= box_date <= match.match_date + WINDOW_AFTER


def _near(group: MatchGroup, player_id: int, rows: Sequence[RowT]) -> list[RowT]:
    return [row for row in rows if row.player_id == player_id and _could_own(group.main, row.match_date)]


def only_box_score(
    group: MatchGroup, player_id: int, opponent_name: str, rows: Sequence[RowT],
    rivals: Sequence[MatchGroup], cutoff: datetime,
) -> RowT | None:
    """The one row that covers this player, or None when it is not covered or several do."""
    if player_box_score(group, player_id, opponent_name, rows, rivals, cutoff).status != "covered":
        return None
    named = [
        row for row in _near(group, player_id, rows) if row.opponent_name and row.fetched_at <= cutoff
        and _names_opponent(opponent_name, row.opponent_name) == "same"
    ]
    return named[0] if len(named) == 1 else None


def player_box_score(
    group: MatchGroup, player_id: int, opponent_name: str, rows: Sequence[BoxScoreRow],
    rivals: Sequence[MatchGroup], cutoff: datetime,
) -> Finding:
    near = _near(group, player_id, rows)
    labels = [(row, _names_opponent(opponent_name, row.opponent_name)) for row in near if row.opponent_name]
    named = [row for row, match in labels if match == "same"]
    seen = [row for row in named if row.fetched_at <= cutoff]
    if seen:
        claimants = 1 + sum(any(_could_own(rival.main, row.match_date) for row in seen) for rival in rivals)
        # Each source stores a meeting once, so the fuller source must have a row per meeting.
        if max(Counter(row.source for row in seen).values()) >= claimants:
            return COVERED
        return Finding("unknown", SHARED_BOX_SCORE)
    if named:
        return Finding("unknown", AFTER_CUTOFF)
    if any(match == "unclear" for _, match in labels):
        return Finding("unknown", UNCLEAR_OPPONENT)
    if any(not row.opponent_name for row in near):
        return Finding("unknown", NO_OPPONENT)
    return Finding("missing", NOT_STORED)


def match_box_scores(
    group: MatchGroup, rows: Mapping[int, Sequence[BoxScoreRow]], rivals: Sequence[MatchGroup], cutoff: datetime,
) -> Finding:
    match = group.main
    return both(
        player_box_score(group, match.p1_id, match.p2_name, rows.get(match.p1_id, ()), rivals, cutoff),
        player_box_score(group, match.p2_id, match.p1_name, rows.get(match.p2_id, ()), rivals, cutoff),
    )


def window_groups(
    groups: Iterable[MatchGroup], window: Window, cutoff: datetime,
) -> tuple[list[MatchGroup], Exclusions]:
    """The matches the report counts, and why the window's other matches are left out."""
    kept, exclusions = [], Exclusions()
    for group in groups:
        if not group.in_window(window):
            continue
        if group.cancelled:
            exclusions.cancelled += 1
        elif not group.started_by(cutoff):
            exclusions.not_started_by_cutoff += 1
        else:
            kept.append(group)
            exclusions.extra_copies += len(group.copies) - 1
    return kept, exclusions


def finished_by_pair(groups: Iterable[MatchGroup]) -> dict[frozenset[int], list[MatchGroup]]:
    """Completed meetings of the same two players, any of which could own a nearby box score."""
    finished: dict[frozenset[int], list[MatchGroup]] = defaultdict(list)
    for group in groups:
        if group.completed:
            finished[group.pair].append(group)
    return finished


def _first_stored_after_start(group: MatchGroup) -> bool:
    return bool(group.starts) and min(copy.created_at for copy in group.live) >= min(group.starts)


def build_report(window: Window, cutoff: datetime, inputs: CoverageInputs) -> CoverageReport:
    if cutoff.tzinfo is None:
        raise ValueError("The cutoff must be timezone-aware")
    groups = group_copies(inputs.matches)
    kept, exclusions = window_groups(groups, window, cutoff)

    lines: dict[int, list[PropLineRow]] = defaultdict(list)
    for line in inputs.prop_lines:
        lines[line.match_id].append(line)
    boxes: dict[int, list[BoxScoreRow]] = defaultdict(list)
    for box in inputs.box_scores:
        boxes[box.player_id].append(box)
    finished = finished_by_pair(groups)

    tours = {name: TourCoverage(name) for name in (*TOURS, UNCLASSIFIED)}
    report = CoverageReport(window, cutoff, [], exclusions)
    for group in kept:
        name = coverage_tour(group.main)
        tour = tours[name]
        tour.matches += 1
        tour.first_stored_after_start += _first_stored_after_start(group)
        report.no_start_time += not group.starts
        if name == "CHALLENGER":
            report.challenger_unconfirmed += _mens_tour_unconfirmed(group.main)
        if name == UNCLASSIFIED:
            report.unclassified_tours[group.main.tour or "(blank)"] += 1
        line_findings = _prop_lines(group, lines)
        tour.prop_lines.update(finding.status for finding in line_findings.values())
        for input_name, finding in _pre_match(group, inputs, line_findings).items():
            tour.inputs[input_name].add(finding)
        if group.completed:
            rivals = [other for other in finished[group.pair] if other is not group]
            tour.box_scores.add(match_box_scores(group, boxes, rivals, cutoff))
    report.tours = [tours[name] for name in TOURS]
    if tours[UNCLASSIFIED].matches:
        report.tours.append(tours[UNCLASSIFIED])
    return report
