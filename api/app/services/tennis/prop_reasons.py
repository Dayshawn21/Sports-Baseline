"""Why over / why under for one PrizePicks tennis line (63).

The line is enriched from the same inputs and code as the board, and the
evidence (81) reads those inputs too, so the panel explains the row's own numbers.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tennis_prop_evidence import EvidenceInput, PropEvidence, build_evidence
from app.core.tennis_prop_reasons import (
    SPLIT_WINDOW,
    WINDOW,
    LogMatch,
    PropReasons,
    ReasonInput,
    RecentValue,
    build_reasons,
    recent_values,
)
from app.repositories.props import Prop
from app.schemas.props import PropLine
from app.services.tennis.player_detail import MatchLogEntry, match_log
from app.services.tennis.prop_enrichment import (
    LineInputs, book_length, enrich_line, line_inputs, load_prop_inputs,
)
from app.services.tennis.prop_snapshots import _flagged_live


# The gap the prop queries allow between a line's start and its match's.
_MAX_LINK_GAP = timedelta(hours=12)


@dataclass(frozen=True)
class PropReasonsResult:
    reasons: PropReasons
    chart: list[RecentValue]
    """Oldest first, at most `WINDOW`: the order the bar chart draws."""
    line: PropLine
    evidence: PropEvidence
    stats_surface: str | None
    """The court the rolling stats cover, or None for all courts."""
    calculated_at: datetime
    match_started: bool
    """Whether play may have begun by then, so later results could be in the inputs."""


def log_match(entry: MatchLogEntry) -> LogMatch:
    row = entry.match
    return LogMatch(row.match_id, row.match_date, row.opponent_name, row.surface, row.best_of, row.score, entry.box)


def line_cutoff(prop: Prop) -> date:
    """The UTC day the line was for: matches from that day on were not known when it was posted.

    UTC can run a day ahead of a tournament's local date, which costs at most
    the day-before match; using a later day would let a result leak in.
    """
    moment = prop.start_time or prop.fetched_at
    return moment.astimezone(UTC).date() if moment.tzinfo else moment.date()


def shown_projection(line: PropLine) -> float | None:
    return line.stat_avg if line.projection_status == "ok" else None


def match_doubtful(prop: Prop) -> bool:
    """Whether the line may name the wrong match.

    `match_link_invalid` is also set once the right match simply ends, so a
    finished match counts only when it started too far from the line's own time.
    """
    if not prop.match_link_invalid:
        return False
    if (prop.match_status or "").lower() not in {"completed", "cancelled"}:
        return True
    line_start, match_start = prop.source_start_time, prop.match_start_time
    return line_start is not None and match_start is not None and abs(match_start - line_start) > _MAX_LINK_GAP


def match_started(prop: Prop, now: datetime) -> bool:
    """Whether the match had begun by `now`, on its status or the earliest start either source gives.

    The snapshot guard reads the same signals, because the line's own start can be later than the match's.
    """
    if (prop.match_status or "").lower() in {"live", "completed"} or _flagged_live(prop):
        return True
    starts = (prop.start_time, prop.source_start_time, prop.match_start_time)
    return any(start is not None and start <= now for start in starts)


def evidence_input(prop: Prop, line: PropLine, inputs: LineInputs) -> EvidenceInput:
    # The projection's own fallback for a match with no stored format.
    best_of = prop.best_of or 3
    total = inputs.total
    return EvidenceInput(
        stat_type=prop.stat_type,
        projection=shown_projection(line),
        stats=inputs.stats,
        opponent_stats=inputs.opponent_stats,
        win_prob=inputs.win_prob,
        win_prob_source=inputs.win_prob_source,
        surface=prop.surface,
        best_of=best_of,
        tour=prop.player_tour,
        book=book_length(total.line, total.p_over, inputs.win_prob, best_of) if total is not None else None,
        stored_total=total.line if total is not None else None,
        match_doubtful=match_doubtful(prop),
    )


def reason_input(prop: Prop, line: PropLine, recent: Sequence[RecentValue]) -> ReasonInput:
    return ReasonInput(
        stat_type=prop.stat_type,
        line=float(prop.line),
        recent=recent,
        player_linked=prop.player_id is not None,
        projection=shown_projection(line),
        rolling_matches=line.matches_count,
        opponent_figure=line.opponent_stat_avg,
        opponent_matches=line.opponent_matches_count,
        surface=prop.surface,
        best_of=prop.best_of,
        stats_stale=bool(line.stats_stale),
    )


async def build_prop_reasons(db: AsyncSession, prop: Prop, now: datetime) -> PropReasonsResult:
    inputs = line_inputs(prop, await load_prop_inputs(db, [prop]))
    line = enrich_line(prop, inputs, now=now)
    recent: list[RecentValue] = []
    if prop.player_id is not None:
        log = await match_log(db, prop.player_id, SPLIT_WINDOW)
        matches = [log_match(e) for e in log]
        recent = recent_values(prop.stat_type, matches, exclude_match_id=prop.match_id, before=line_cutoff(prop))
    reasons = build_reasons(reason_input(prop, line, recent))
    return PropReasonsResult(
        reasons=reasons,
        chart=list(reversed(recent[:WINDOW])),
        line=line,
        evidence=build_evidence(evidence_input(prop, line, inputs)),
        stats_surface=inputs.stats.surface if inputs.stats is not None else None,
        calculated_at=now,
        match_started=match_started(prop, now),
    )
