"""Which live NHL PrizePicks lines are picks under the forward check's adopted slices (56e).

A live line goes through the grader's own exclusions, pick rule and ladder
collapse, so a line is a pick only when the check would have counted it.

Pure: no DB, no I/O.
"""
from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

from app.core import nhl_over_probability_fit as fit
from app.core.nhl_projection_backtest import NHL_PROJECTION_REFERENCE_VERSION
from app.core.prop_ranking_check import FrozenLine, to_frozen_call
from app.core.prop_ranking_rule import FrozenCall, Pick, Slice, one_pick_per_bet, to_pick


@dataclass(frozen=True)
class NhlLiveLine:
    """One stored full-game line with the unrounded probabilities served for it now."""

    line_id: int
    game_id: int
    game_type: str
    week: int | None
    status: str
    start_utc: datetime | None
    player_id: int
    market: str
    odds_type: str | None
    line: float
    p_over: float | None
    p_under: float | None
    model_version: str
    over_probability_version: str | None
    # False once the line is missing from its game's newest snapshot.
    offered: bool


def _live_call(line: NhlLiveLine, now: datetime) -> FrozenCall | None:
    if line.game_type != "REG" or line.week is None or line.status != "scheduled":
        return None
    if line.start_utc is None or line.start_utc <= now:
        return None
    # The placeholder outcome and the line's own week as "finished" only get it
    # past the settlement checks; ranking never reads `Pick.hit`.
    call = to_frozen_call(
        FrozenLine(
            line_id=line.line_id, period=line.week, player_id=line.player_id, game_id=line.game_id,
            market=line.market, odds_type=line.odds_type, outcome="over", p_over=line.p_over, p_under=line.p_under,
            model_version=line.model_version, over_probability_version=line.over_probability_version,
        ),
        {line.week}, NHL_PROJECTION_REFERENCE_VERSION, fit.OVER_PROBABILITY_VERSION,
    )
    return call if isinstance(call, FrozenCall) else None


def _rung(line: NhlLiveLine) -> tuple[int, int, str, str | None, float]:
    return line.game_id, line.player_id, line.market, line.odds_type, line.line


def adopted_picks(lines: Sequence[NhlLiveLine], adopted: Collection[Slice], now: datetime) -> dict[int, Pick]:
    """The pick for each line whose surviving ladder rung falls in an adopted slice, by line id."""
    if not adopted:
        return {}
    calls = [call for line in lines if (call := _live_call(line, now)) is not None]
    picks = [pick for call in calls if (pick := to_pick(call)) is not None]
    rungs = {line.line_id: _rung(line) for line in lines}
    # PrizePicks can pull a line and post it again under a new id, so a rung is on
    # offer when any of its ids is; the pick then names the id on offer.
    offered: dict[tuple[int, int, str, str | None, float], int] = {}
    for line in sorted(lines, key=lambda line: line.line_id):
        if line.offered:
            offered.setdefault(_rung(line), line.line_id)
    # Withdrawn rungs drop out only after the collapse: the check would have graded
    # the best rung, so a weaker one must not take its place.
    return {
        offered[rung]: bet for bet in one_pick_per_bet(picks)
        if bet.slice in adopted and (rung := rungs[bet.call.line_id]) in offered
    }
