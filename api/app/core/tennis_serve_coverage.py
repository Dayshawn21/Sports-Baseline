"""How many completed tennis matches have both players' serve points stored, by tour.

Uses the coverage report's matches, tours and box-score linking. Also judges whether the
research lookup returns what is stored and whether the shared join still prefers
TennisAbstract. Pure: the caller supplies every row.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.core.box_score_join import JoinResult
from app.core.tennis_coverage import (
    TOURS, UNCLASSIFIED, BoxScoreRow, Exclusions, MatchGroup, MatchRow, Tally, Window, coverage_tour,
    finished_by_pair, group_copies, match_box_scores, only_box_score, player_box_score,
    window_groups,
)
from app.core.tennismylife import ServePoints, StoredServePoints

Pair = tuple[int, int]
Verdict = Literal["PASS", "FAIL", "INSUFFICIENT EVIDENCE"]

TENNISMYLIFE = "tennismylife"
TENNISABSTRACT = "tennisabstract"

ANY_SOURCE = "box score, any source"
TML_BOX_SCORE = "TennisMyLife box score"
SERVE_POINTS = "serve points"
STAGES = (ANY_SOURCE, TML_BOX_SCORE, SERVE_POINTS)

NO_WINNER = "match has no stored winner"


@dataclass(frozen=True)
class ServeBoxRow(BoxScoreRow):
    """A stored box score, and its serve points when stored."""

    stats_id: int
    serve: ServePoints | None
    has_stats: bool = True
    """Aces or double faults are stored: the tennis coverage report's test for a box score."""


@dataclass(frozen=True)
class Fingerprint:
    """What one source has stored, so two loads can be compared."""

    source: str
    rows: int
    serve_rows: int
    digest: str


@dataclass
class TourServeCoverage:
    tour: str
    stages: dict[str, Tally] = field(default_factory=lambda: {name: Tally() for name in STAGES})

    def merge(self, other: TourServeCoverage) -> None:
        for name, tally in other.stages.items():
            self.stages[name].merge(tally)


@dataclass(frozen=True)
class EligibleServe:
    """A player-match whose serve points are proven stored without asking the lookup."""

    pair: Pair
    tour: str
    stats_id: int
    serve: ServePoints


@dataclass
class ServeCoverageReport:
    window: Window
    cutoff: datetime
    tours: list[TourServeCoverage]
    exclusions: Exclusions
    not_completed: int
    eligible: list[EligibleServe]
    several_rows: int = 0
    """Players with stored serve points that the source check cannot tie to one row."""


def build_serve_report(
    window: Window, cutoff: datetime, matches: Sequence[MatchRow], rows: Sequence[ServeBoxRow],
) -> ServeCoverageReport:
    if cutoff.tzinfo is None:
        raise ValueError("The cutoff must be timezone-aware")
    groups = group_copies(matches)
    kept, exclusions = window_groups(groups, window, cutoff)
    finished = finished_by_pair(groups)
    sources = {
        ANY_SOURCE: _by_player([row for row in rows if row.has_stats]),
        TML_BOX_SCORE: _by_player([row for row in rows if row.has_stats and row.source == TENNISMYLIFE]),
        SERVE_POINTS: _by_player([row for row in rows if row.source == TENNISMYLIFE and row.serve is not None]),
    }
    tennismylife = _by_player([row for row in rows if row.source == TENNISMYLIFE])
    tours = {name: TourServeCoverage(name) for name in (*TOURS, UNCLASSIFIED)}
    eligible: list[EligibleServe] = []
    several_rows = 0
    completed = [group for group in kept if group.completed]
    for group in completed:
        name = coverage_tour(group.main)
        rivals = [other for other in finished[group.pair] if other is not group]
        for stage, by_player in sources.items():
            tours[name].stages[stage].add(match_box_scores(group, by_player, rivals, cutoff))
        proven, unclear = _eligible(group, name, tennismylife, rivals, cutoff)
        eligible.extend(proven)
        several_rows += unclear
    shown = [tours[name] for name in TOURS]
    if tours[UNCLASSIFIED].stages[ANY_SOURCE].total:
        shown.append(tours[UNCLASSIFIED])
    return ServeCoverageReport(window, cutoff, shown, exclusions, len(kept) - len(completed), eligible, several_rows)


def _by_player(rows: Sequence[ServeBoxRow]) -> dict[int, list[ServeBoxRow]]:
    grouped: dict[int, list[ServeBoxRow]] = defaultdict(list)
    for row in rows:
        grouped[row.player_id].append(row)
    return grouped


def _eligible(
    group: MatchGroup, tour: str, rows: Mapping[int, Sequence[ServeBoxRow]], rivals: Sequence[MatchGroup],
    cutoff: datetime,
) -> tuple[list[EligibleServe], int]:
    """Links over every TennisMyLife row, so a row without serve points still makes the link unclear."""
    match = group.main
    match_id = next(copy.match_id for copy in group.copies if copy.status == "completed")
    found, unclear = [], 0
    for player_id, opponent in ((match.p1_id, match.p2_name), (match.p2_id, match.p1_name)):
        own = rows.get(player_id, ())
        row = only_box_score(group, player_id, opponent, own, rivals, cutoff)
        if row is not None and row.serve is not None:
            found.append(EligibleServe((player_id, match_id), tour, row.stats_id, row.serve))
        elif row is None:
            with_serve = [r for r in own if r.serve is not None]
            unclear += player_box_score(group, player_id, opponent, with_serve, rivals, cutoff).status == "covered"
    return found, unclear


@dataclass(frozen=True)
class SourceJoins:
    """The unchanged shared join over one (player, match), with each source alone and with both."""

    tennismylife: JoinResult
    tennisabstract: JoinResult
    shared: JoinResult


@dataclass
class TourSourceCheck:
    tour: str
    eligible: int = 0
    returned: int = 0
    lookup_failures: int = 0
    refused: Counter[str] = field(default_factory=Counter)
    both_sources: int = 0
    precedence_failures: int = 0
    proven: int = 0
    """Player-matches where the lookup and the shared join were both right, which a pass needs."""

    def merge(self, other: TourSourceCheck) -> None:
        self.eligible += other.eligible
        self.returned += other.returned
        self.lookup_failures += other.lookup_failures
        self.refused.update(other.refused)
        self.both_sources += other.both_sources
        self.precedence_failures += other.precedence_failures
        self.proven += other.proven

    @property
    def verdict(self) -> Verdict:
        if self.lookup_failures or self.precedence_failures:
            return "FAIL"
        return "PASS" if self.proven else "INSUFFICIENT EVIDENCE"


def check_sources(
    eligible: Sequence[EligibleServe], looked_up: Mapping[Pair, StoredServePoints], joins: Mapping[Pair, SourceJoins],
) -> list[TourSourceCheck]:
    """Every stored serve point must come back from the lookup, unless the shared join itself refuses the row."""
    checks: dict[str, TourSourceCheck] = {}
    for item in eligible:
        check = checks.setdefault(item.tour, TourSourceCheck(item.tour))
        check.eligible += 1
        join = joins.get(item.pair)
        returned = looked_up.get(item.pair)
        right = returned is not None and _is_expected(returned, item)
        if returned is not None:
            check.returned += right
            check.lookup_failures += not right
        elif join is None:
            check.refused[NO_WINNER] += 1
        elif join.tennismylife.candidate is None:
            check.refused[join.tennismylife.reason] += 1
        else:
            check.lookup_failures += 1
        if join is not None and _has_stats(join.tennisabstract):
            check.both_sources += 1
            preferred = join.shared.candidate == join.tennisabstract.candidate
            check.precedence_failures += not preferred
            check.proven += right and preferred
    return [checks[name] for name in (*TOURS, UNCLASSIFIED) if name in checks]


def _is_expected(returned: StoredServePoints, item: EligibleServe) -> bool:
    """The values, the source and the stored row all have to match, not the values alone."""
    return (returned.source == TENNISMYLIFE and returned.points == item.serve
            and item.stats_id in (returned.stats_id, *returned.copies))


def _has_stats(join: JoinResult) -> bool:
    row = join.candidate
    return row is not None and (row.aces is not None or row.double_faults is not None)


def total_check(checks: Sequence[TourSourceCheck]) -> TourSourceCheck:
    total = TourSourceCheck("ALL")
    for check in checks:
        total.merge(check)
    return total


def overall_verdict(checks: Sequence[TourSourceCheck]) -> Verdict:
    """One tour's good rows cannot vouch for a tour where every stored row was refused."""
    verdict = total_check(checks).verdict
    if verdict == "PASS" and any(check.eligible and not check.returned for check in checks):
        return "INSUFFICIENT EVIDENCE"
    return verdict
