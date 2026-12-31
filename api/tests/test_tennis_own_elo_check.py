import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app.backtest import tennis_own_elo_check as command
from app.core import tennis_own_elo_check as rule
from app.core.tennis_grading import PairedDifference
from app.core.tennis_logit import INPUTS
from app.ml.asof_features import HistoryIndex
from app.ml.elo_history import EloIndex
from app.repositories.players import Player, PlayerElo
from app.repositories.predictions import MatchResult, OwnEloCheckRow

DAY = date(2026, 10, 10)


def _case(tour="ATP", market=0.6, own=0.6, incumbent=0.6, own_no_odds=0.6, incumbent_no_odds=0.6, p1_won=True):
    return rule.ScoredCase(tour, market, own if market is not None else None,
                           incumbent if market is not None else None, own_no_odds, incumbent_no_odds, p1_won)


def _mix(n=40, **kwargs):
    """Two winners in five, so paired differences vary."""
    return [_case(p1_won=i % 5 < 2, **kwargs) for i in range(n)]


def test_the_registered_rule():
    assert rule.CHECK_VERSION == "tennis-own-elo-check-v1"
    assert (rule.FIRST_DAY, rule.LAST_DAY) == (date(2026, 1, 1), date(2026, 12, 31))
    assert (rule.MAX_LIST_AGE_DAYS, rule.MIN_PRIOR_MATCHES, rule.STANDARD_ERRORS) == (14, 10, 2.0)
    assert (rule.PRICED_MARGIN, rule.WTA_GUARD) == (0.005, 0.005)
    assert rule.NO_ODDS_MARGIN == {"ATP+WTA": 0.02, "CHALLENGER": 0.03}
    assert rule.GROUPS == {"ATP+WTA": ("ATP", "WTA"), "CHALLENGER": ("CHALLENGER",)}


@pytest.mark.parametrize("mean, se, expected", [
    (0.001, 0.002, True), (0.001, 0.0021, False), (-0.01, 0.0075, True), (-0.01, 0.0076, False),
])
def test_a_gate_passes_up_to_its_limit_and_no_further(mean, se, expected):
    assert rule.passes(PairedDifference(100, mean, se), 0.005) is expected


def test_a_gate_without_an_error_bar_fails():
    assert not rule.passes(PairedDifference(1, -1.0, None), 0.005)


@pytest.mark.parametrize("group, tour, margin", [("ATP+WTA", "ATP", 0.02), ("CHALLENGER", "CHALLENGER", 0.03)])
def test_the_no_odds_gate_uses_its_group_margin(group, tour, margin):
    gates = {g.name: g for g in rule.decide(group, _mix(tour=tour)).gates}
    assert gates["G3"].margin == margin and gates["G1"].margin == gates["G2"].margin == 0.005


def test_identical_forecasts_pass_every_gate():
    verdict = rule.decide("CHALLENGER", _mix(tour="CHALLENGER"))
    assert verdict.adopted and [g.passed for g in verdict.gates] == [True, True, True]


@pytest.mark.parametrize("change, failed", [
    ({"incumbent": 0.4}, "G1"), ({"market": 0.4}, "G2"), ({"incumbent_no_odds": 0.4}, "G3"),
])
def test_one_failed_gate_keeps_the_current_source(change, failed):
    verdict = rule.decide("CHALLENGER", _mix(tour="CHALLENGER", **change))
    assert [g.name for g in verdict.gates if not g.passed] == [failed]
    assert not verdict.adopted


def test_a_wta_loss_alone_blocks_the_shared_verdict():
    atp = _mix(4000, tour="ATP", own=0.45, incumbent=0.5)
    wta = _mix(40, tour="WTA", own=0.62, incumbent=0.6)
    verdict = rule.decide("ATP+WTA", atp + wta)
    assert all(g.passed for g in verdict.gates)
    assert verdict.wta_guard_held is False and not verdict.adopted


def test_unpriced_matches_count_only_toward_the_no_odds_gate():
    verdict = rule.decide("CHALLENGER", _mix(20, tour="CHALLENGER") + _mix(10, tour="CHALLENGER", market=None))
    assert [g.difference.n for g in verdict.gates] == [20, 20, 30]


def test_a_group_with_too_few_matches_is_not_adopted():
    assert not rule.decide("CHALLENGER", [_case(tour="CHALLENGER")]).adopted
    assert not rule.decide("CHALLENGER", []).adopted


# --- rebuilding the forecasts ---

def _history(days_before=40, n=12, extra=()):
    rows = [(DAY - timedelta(days=days_before + i), 1, 2, 1 if i % 3 else 2, "Hard") for i in range(n)]
    return rows + list(extra)


def _row(**changes):
    base = dict(match_id=9, tour="CHALLENGER", match_date=DAY, surface="Hard", p1_id=1, p2_id=2,
                start_utc=datetime(2026, 10, 10, 15, tzinfo=timezone.utc),
                generated_at=datetime(2026, 10, 10, 9, tzinfo=timezone.utc), market_prob=0.55, stored_elo_prob=None)
    return OwnEloCheckRow(**{**base, **changes})


def _list(day, gap=100.0, hard=True):
    return [PlayerElo(1, day, 1800.0 + gap, 1750.0 + gap if hard else None, None, None),
            PlayerElo(2, day, 1800.0, 1750.0, None, None)]


class _Registry:
    def predict_ml(self, tour, features):
        return 0.5 if tour in INPUTS else None

    def get_ml_version(self, tour):
        return "logit-v1" if tour in INPUTS else None


PLAYERS = {i: Player(i, f"P{i}", f"p{i}", "ATP") for i in (1, 2)}


def _build(rows=None, history=None, lists=None):
    history = _history() if history is None else history
    return command.build_sample(rows or [_row()], HistoryIndex(history), EloIndex(history),
                                _list(DAY - timedelta(days=5)) if lists is None else lists, PLAYERS, _Registry())


def test_same_day_and_later_results_never_reach_our_rating():
    later = [(DAY, 1, 2, 2, "Hard"), (DAY + timedelta(days=1), 1, 2, 2, "Hard")]
    assert _build(history=_history(extra=later)).cases == _build().cases


def test_a_result_after_the_prediction_day_never_reaches_our_rating():
    early = _row(generated_at=datetime(2026, 10, 8, 9, tzinfo=timezone.utc))
    between = [(DAY - timedelta(days=1), 1, 2, 2, "Hard")]
    assert _build([early], _history(extra=between)).cases[0].own_no_odds == _build([early]).cases[0].own_no_odds
    assert _build(history=_history(extra=between)).cases[0].own_no_odds != _build().cases[0].own_no_odds


def test_a_list_published_after_the_prediction_day_is_not_used():
    lists = _list(DAY - timedelta(days=5)) + _list(DAY + timedelta(days=1), gap=-400)
    assert _build(lists=lists).cases == _build().cases


def test_the_no_odds_challenger_forecast_is_the_surface_elo():
    history = _history()
    index = EloIndex(history)
    gap = index.surface_rating(1, "hard", DAY) - index.surface_rating(2, "hard", DAY)
    case = _build(history=history).cases[0]
    assert case.own_no_odds == pytest.approx(1 / (1 + 10 ** (-gap / 400)))
    assert case.incumbent_no_odds == pytest.approx(1 / (1 + 10 ** (-100 / 400)))


def test_the_atp_no_odds_forecast_blends_in_the_logistic_model():
    case = _build([_row(tour="ATP")]).cases[0]
    elo = 1 / (1 + 10 ** (-100 / 400))
    assert 0.5 < case.incumbent_no_odds < elo


def test_an_elo_far_from_the_price_is_gated_to_the_market():
    case = _build([_row(market_prob=0.2)]).cases[0]
    assert case.incumbent == command.market_only("CHALLENGER", 0.2)


@pytest.mark.parametrize("lists, reason", [
    (_list(DAY - timedelta(days=15)), "TennisAbstract list too old"),
    (_list(DAY - timedelta(days=5))[:1], "no TennisAbstract rating"),
])
def test_matches_without_a_fresh_list_are_left_out_and_counted(lists, reason):
    sample = _build(lists=lists)
    assert not sample.cases and sample.left_out["CHALLENGER"][reason] == 1


def test_a_fourteen_day_old_list_still_counts():
    assert len(_build(lists=_list(DAY - timedelta(days=14))).cases) == 1


def test_ten_earlier_results_are_needed():
    assert len(_build(history=_history(n=10)).cases) == 1
    sample = _build(history=_history(n=9))
    assert not sample.cases and sample.left_out["CHALLENGER"]["under 10 earlier results"] == 1


def test_matches_only_we_can_rate_are_kept_for_context():
    assert len(_build(lists=[]).own_only) == 1


def test_a_missing_logistic_model_stops_the_run():
    class Empty(_Registry):
        def get_ml_version(self, tour):
            return None
    with pytest.raises(ValueError, match="logistic"):
        command.build_sample([], HistoryIndex([]), EloIndex([]), [], {}, Empty())


# --- the command ---

def test_count_output_carries_no_result_or_loss():
    text = "\n".join(command.count_lines(_build()))
    assert "COUNTS ONLY" in text and "log loss" not in text.lower() and "won" not in text.lower()


def test_unfinished_and_unknown_results_are_dropped_and_counted():
    sample = _build([_row(match_id=i) for i in (1, 2, 3, 4)])
    results = {1: MatchResult(True, True), 2: MatchResult(True, False), 3: MatchResult(None, False)}
    scored, dropped = command.with_results(sample.cases, results)
    assert len(scored) == 1 and dropped == 3


def _score(monkeypatch, path):
    reads = []

    async def load():
        return _build([_row(match_id=i) for i in range(30)])

    async def results(ids):
        reads.append(ids)
        return {i: MatchResult(i % 2 == 0, True) for i in ids}

    monkeypatch.setattr(command, "_load_sample", load)
    monkeypatch.setattr(command, "_load_results", results)
    return reads, lambda: asyncio.run(command.run(score=True, path=path))


def test_the_report_is_saved_before_it_is_returned(monkeypatch, tmp_path):
    path = tmp_path / "check" / "score.txt"
    _, score = _score(monkeypatch, path)
    assert score() == path.read_text(encoding="utf-8")


def test_a_second_score_is_refused_before_any_result_is_read(monkeypatch, tmp_path):
    path = tmp_path / "score.txt"
    reads, score = _score(monkeypatch, path)
    score()
    saved = path.read_bytes()
    with pytest.raises(SystemExit, match="already scored"):
        score()
    assert len(reads) == 1 and path.read_bytes() == saved


def test_count_mode_never_loads_results(monkeypatch, tmp_path):
    reads, _ = _score(monkeypatch, tmp_path / "score.txt")
    asyncio.run(command.run(score=False, path=tmp_path / "score.txt"))
    assert not reads and not (tmp_path / "score.txt").exists()
