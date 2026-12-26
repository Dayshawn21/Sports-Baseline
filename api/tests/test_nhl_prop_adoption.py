from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.core import nhl_over_probability_fit as fit
from app.core.nhl_projection_backtest import NHL_PROJECTION_REFERENCE_VERSION
from app.core.nhl_prop_adoption import NhlLiveLine, adopted_picks
from app.core.prop_ranking_check import FrozenLine, slice_results, to_frozen_call
from app.core.prop_ranking_rule import (
    BREAK_EVEN_BY_ODDS_TYPE, MIN_PICK_MARGIN, FrozenCall, Slice, one_pick_per_bet, to_pick,
)

NOW = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
START = NOW + timedelta(hours=5)
GOBLIN_OVER: frozenset[Slice] = frozenset({("goblin", "over")})
EVERY_SLICE: frozenset[Slice] = frozenset({
    ("standard", "over"), ("standard", "under"), ("goblin", "over"), ("demon", "over"),
})
GOBLIN_BAR = BREAK_EVEN_BY_ODDS_TYPE["goblin"] + MIN_PICK_MARGIN


def _line(line_id: int = 1, p_over: float | None = 0.85, **overrides: object) -> NhlLiveLine:
    base = NhlLiveLine(
        line_id=line_id, game_id=10, game_type="REG", week=13, status="scheduled", start_utc=START,
        player_id=100, market="shots_on_goal", odds_type="goblin", line=line_id - 0.5,
        p_over=p_over, p_under=None if p_over is None else 1.0 - p_over,
        model_version=NHL_PROJECTION_REFERENCE_VERSION, over_probability_version=fit.OVER_PROBABILITY_VERSION,
        offered=True,
    )
    return replace(base, **overrides)


def test_nothing_adopted_means_no_picks() -> None:
    assert adopted_picks([_line()], frozenset(), NOW) == {}


def test_an_adopted_goblin_over_is_a_pick() -> None:
    pick = adopted_picks([_line()], GOBLIN_OVER, NOW)[1]

    assert (pick.side, pick.probability) == ("over", 0.85)
    assert pick.margin == pytest.approx(0.85 - BREAK_EVEN_BY_ODDS_TYPE["goblin"])


def test_the_margin_bar_is_inclusive_and_read_unrounded() -> None:
    assert set(adopted_picks([_line(p_over=GOBLIN_BAR)], GOBLIN_OVER, NOW)) == {1}
    # Rounds to the bar at the four places the board serves, but does not reach it.
    assert adopted_picks([_line(p_over=GOBLIN_BAR - 1e-6)], GOBLIN_OVER, NOW) == {}


@pytest.mark.parametrize(("odds_type", "p_over"), [("demon", 0.95), ("standard", 0.95), ("standard", 0.05)])
def test_other_slices_stay_reference_when_only_goblin_over_is_adopted(odds_type: str, p_over: float) -> None:
    line = _line(odds_type=odds_type, p_over=p_over)

    assert adopted_picks([line], GOBLIN_OVER, NOW) == {}
    assert set(adopted_picks([line], EVERY_SLICE, NOW)) == {1}


def test_a_goblin_under_is_never_a_pick() -> None:
    assert adopted_picks([_line(p_over=0.05)], EVERY_SLICE, NOW) == {}


def test_a_ladder_gives_its_best_rung_only() -> None:
    ladder = [_line(1, 0.80), _line(2, 0.90), _line(3, 0.85)]

    assert set(adopted_picks(ladder, GOBLIN_OVER, NOW)) == {2}


def test_tied_rungs_resolve_to_the_lower_line_id_as_the_check_does() -> None:
    assert set(adopted_picks([_line(8), _line(7)], GOBLIN_OVER, NOW)) == {7}


@pytest.mark.parametrize("other", [{"market": "time_on_ice"}, {"player_id": 101}, {"game_id": 11}])
def test_separate_bets_each_keep_their_pick(other: dict[str, object]) -> None:
    assert set(adopted_picks([_line(1), _line(2, **other)], GOBLIN_OVER, NOW)) == {1, 2}


def test_a_withdrawn_best_rung_is_not_replaced_by_the_next_one() -> None:
    ladder = [_line(1, 0.90, offered=False), _line(2, 0.85)]

    assert adopted_picks(ladder, GOBLIN_OVER, NOW) == {}


def test_a_best_rung_reissued_under_a_new_id_is_still_a_pick() -> None:
    reissued = [_line(1, 0.90, offered=False), _line(2, 0.90, line=0.5), _line(3, 0.85, line=1.5)]

    assert set(adopted_picks(reissued, GOBLIN_OVER, NOW)) == {2}


@pytest.mark.parametrize("other", [
    {"line": 1.5}, {"player_id": 101, "p_over": None}, {"odds_type": "standard"}, {"market": "faceoffs_won", "p_over": None},
])
def test_only_the_same_rung_counts_as_reissued(other: dict[str, object]) -> None:
    lines = [_line(1, 0.90, offered=False), replace(_line(2, 0.90, line=0.5), **other)]

    assert adopted_picks(lines, GOBLIN_OVER, NOW) == {}


def test_a_withdrawn_weaker_rung_changes_nothing() -> None:
    ladder = [_line(1, 0.90), _line(2, 0.85, offered=False)]

    assert set(adopted_picks(ladder, GOBLIN_OVER, NOW)) == {1}


@pytest.mark.parametrize("overrides", [
    # A whole-number line keeps the fit's version; a hidden market has none.
    {"p_over": None},
    {"p_over": None, "over_probability_version": None, "market": "points"},
    {"game_type": "PST"},
    {"week": None},
    {"status": "postponed"},
    {"status": "canceled"},
    {"status": "completed"},
    {"start_utc": None},
    {"start_utc": NOW},
    {"start_utc": NOW - timedelta(minutes=1)},
    {"model_version": "nhl-reference-v2"},
    {"over_probability_version": "nhl-pover-v2"},
])
def test_lines_the_check_would_not_grade_are_never_picks(overrides: dict[str, object]) -> None:
    assert adopted_picks([_line(**overrides)], EVERY_SLICE, NOW) == {}


def test_a_line_is_a_pick_until_puck_drop() -> None:
    assert set(adopted_picks([_line(start_utc=NOW + timedelta(minutes=1))], GOBLIN_OVER, NOW)) == {1}


def test_live_picks_are_the_bets_the_check_counts() -> None:
    probabilities = (0.05, 0.40, 0.62, 0.78, GOBLIN_BAR, 0.80, 0.91, None)
    markets = ("shots_on_goal", "faceoffs_won")
    lines = [
        _line(
            index, p_over, odds_type=("standard", "goblin", "demon")[index % 3],
            market=markets[index % 2], player_id=100 + index % 4,
        )
        for index, p_over in enumerate(probabilities * 6, start=1)
    ]
    settled = [
        FrozenLine(
            line_id=line.line_id, period=13, player_id=line.player_id, game_id=line.game_id, market=line.market,
            odds_type=line.odds_type, outcome="under", p_over=line.p_over, p_under=line.p_under,
            model_version=line.model_version, over_probability_version=line.over_probability_version,
        )
        for line in lines
    ]
    calls = [
        call for line in settled
        if isinstance(call := to_frozen_call(
            line, {13}, NHL_PROJECTION_REFERENCE_VERSION, fit.OVER_PROBABILITY_VERSION,
        ), FrozenCall)
    ]
    graded = one_pick_per_bet(pick for call in calls if (pick := to_pick(call)) is not None)
    live = adopted_picks(lines, EVERY_SLICE, NOW)

    assert {(line_id, pick.side) for line_id, pick in live.items()} == {(p.call.line_id, p.side) for p in graded}
    assert len(live) == slice_results(calls).funnel.bets > 0
    goblins = {p.call.line_id for p in graded if p.slice == ("goblin", "over")}
    assert set(adopted_picks(lines, GOBLIN_OVER, NOW)) == goblins != set()
