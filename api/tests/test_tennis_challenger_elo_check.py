import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app.backtest import tennis_challenger_elo_check as command
from app.core import tennis_challenger_elo_check as rule
from app.core.tennis_elo import TennisEloMatch
from app.core.tennis_grading import PairedDifference
from app.repositories.players import Player, PlayerElo
from app.repositories.predictions import MatchResult, OwnEloCheckRow

DAY = date(2026, 10, 14)


def _case(group="MEN", market=0.6, blend=0.6, fresh=0.6, no_odds=0.6, fresh_no_odds=0.6, aged_no_odds=0.6, p1_won=True):
    priced = market is not None
    return rule.ScoredCase(group, "2026-10", market, blend if priced else None, fresh if priced else None,
                           no_odds, fresh_no_odds, aged_no_odds, p1_won)


def _mix(n=40, **kwargs):
    """Two winners in five, so paired differences vary."""
    return [_case(p1_won=i % 5 < 2, **kwargs) for i in range(n)]


def test_the_registered_rule():
    assert rule.CHECK_VERSION == "tennis-challenger-elo-check-v1"
    assert (rule.FIRST_DAY, rule.LAST_DAY) == (date(2026, 1, 1), date(2026, 12, 31))
    assert (rule.MAX_FRESH_DAYS, rule.MIN_AGED_DAYS, rule.MAX_AGED_DAYS) == (14, 31, 62)
    assert (rule.MIN_RATED_MATCHES, rule.STANDARD_ERRORS) == (10, 2.0)
    assert rule.MARGINS == {"C1": 0.005, "C2": 0.005, "C3": 0.02, "C4": 0.0}


@pytest.mark.parametrize("mean, se, margin, expected", [
    (0.001, 0.002, 0.005, True), (0.001, 0.0021, 0.005, False),
    (-0.01, 0.005, 0.0, True), (-0.01, 0.0051, 0.0, False), (-1.0, None, 0.0, False),
])
def test_a_gate_passes_up_to_its_limit_and_no_further(mean, se, margin, expected):
    assert rule.passes(PairedDifference(100, mean, se), margin) is expected


@pytest.mark.parametrize("passed, verdict", [
    ({"C1", "C2", "C3", "C4"}, "adopt"), ({"C1", "C2", "C3"}, "adopt"), ({"C1", "C2", "C4"}, "interim"),
    ({"C1", "C2"}, "reject"), ({"C2", "C3", "C4"}, "reject"), ({"C1", "C3", "C4"}, "reject"), (set(), "reject"),
])
def test_the_verdict_for_each_set_of_passed_gates(passed, verdict):
    assert rule.verdict_for(passed) == verdict


@pytest.mark.parametrize("change, failed", [
    ({"fresh": 0.4}, {"C1"}), ({"market": 0.4}, {"C2"}), ({"fresh_no_odds": 0.4}, {"C3"}),
    ({"aged_no_odds": 0.4}, {"C4"}),
])
def test_each_gate_compares_its_own_pair(change, failed):
    assert {g.name for g in rule.decide(_mix(**change)).gates if not g.passed} == failed


def test_only_mens_matches_decide():
    verdict = rule.decide(_mix() + _mix(group="WOMEN", fresh_no_odds=0.3))
    assert verdict.outcome == "adopt" and {g.difference.n for g in verdict.gates} == {40}


def test_each_gate_uses_the_matches_that_have_both_forecasts():
    cases = _mix(20) + _mix(10, market=None) + _mix(5, fresh=None, fresh_no_odds=None) + _mix(3, aged_no_odds=None)
    assert [g.difference.n for g in rule.decide(cases).gates] == [23, 28, 33, 35]


def test_no_matches_is_a_reject():
    assert rule.decide([]).outcome == "reject"


# --- rebuilding the forecasts ---

def _match(number, start, winner="A1", loser="B1", *, namespace="ATP", family="CHALLENGER", level="C"):
    return TennisEloMatch(
        namespace=namespace, family=family, event_id=f"e{number}", match_number=1, provider_date=start, round="R32",
        level=level, surface="hard", winner_id=winner, winner_name=winner, loser_id=loser, loser_name=loser,
        tournament="T", score="6-4 6-4", best_of=3,
    )


def _results(n=12, namespace="ATP", extra=()):
    """The last of n events starts 20 days before the match."""
    return [_match(i, DAY - timedelta(days=20 + 7 * i), *(("A1", "B1") if i % 3 else ("B1", "A1")), namespace=namespace)
            for i in range(n)] + list(extra)


def _row(**changes):
    base = dict(match_id=9, tour="CHALLENGER", match_date=DAY, surface="Hard", p1_id=1, p2_id=2,
                start_utc=datetime(2026, 10, 14, 15, tzinfo=timezone.utc),
                generated_at=datetime(2026, 10, 14, 9, tzinfo=timezone.utc), market_prob=0.55, stored_elo_prob=None)
    return OwnEloCheckRow(**{**base, **changes})


def _list(day, gap=100.0):
    return [PlayerElo(1, day, 1800.0 + gap, 1750.0 + gap, None, None), PlayerElo(2, day, 1800.0, 1750.0, None, None)]


class _Registry:
    def predict_ml(self, tour, features):
        return None

    def get_ml_version(self, tour):
        return None


PLAYERS = {i: Player(i, f"P{i}", f"p{i}", "CHALLENGER") for i in (1, 2)}


def _build(rows=None, results=None, lists=None, namespace="ATP", players=PLAYERS):
    ratings = command.CandidateRatings(results if results is not None else _results(namespace=namespace),
                                       {(namespace, "A1"): 1, (namespace, "B1"): 2})
    lists = _list(DAY - timedelta(days=5)) if lists is None else lists
    return command.build_sample(rows or [_row()], ratings, lists, players, _Registry())


def _elo(gap):
    return 1 / (1 + 10 ** (-gap / 400))


@pytest.mark.parametrize("family, level, last_day", [
    ("CHALLENGER", "C", 6), ("ATP", "250", 6), ("ATP", "500", 6), ("ATP", "M", 13), ("ATP", "G", 13),
    ("ATP_QUALI", "G", 13), ("WTA", "1000", 13),
])
def test_an_event_is_over_after_one_week_or_two_for_the_long_ones(family, level, last_day):
    match = _match(1, DAY, family=family, level=level, namespace="WTA" if family == "WTA" else "ATP")
    assert command.event_end(match) == DAY + timedelta(days=last_day)


def test_a_result_counts_only_once_its_event_is_over():
    running = [_match(99, DAY - timedelta(days=6), "B1", "A1")]
    over = [_match(99, DAY - timedelta(days=7), "B1", "A1")]
    assert _build(results=_results(extra=running)).cases == _build().cases
    assert _build(results=_results(extra=over)).cases[0].no_odds < _build().cases[0].no_odds


def test_a_result_after_the_prediction_day_never_reaches_the_rating():
    early = _row(generated_at=datetime(2026, 10, 12, 9, tzinfo=timezone.utc))
    ended_between = [_match(99, DAY - timedelta(days=8), "B1", "A1")]
    assert _build([early], _results(extra=ended_between)).cases == _build([early]).cases


def test_ten_rated_matches_are_needed():
    assert len(_build(results=_results(10)).cases) == 1
    sample = _build(results=_results(9))
    assert not sample.cases and sample.left_out["under 10 TennisMyLife matches"] == 1


def test_a_player_tennismylife_does_not_know_is_left_out():
    sample = _build([_row(p2_id=3)], players={**PLAYERS, 3: Player(3, "P3", "p3", "CHALLENGER")})
    assert not sample.cases and sample.left_out["no TennisMyLife rating"] == 1


@pytest.mark.parametrize("age, fresh, aged", [
    (0, True, False), (14, True, False), (15, False, False), (30, False, False),
    (31, False, True), (62, False, True), (63, False, False),
])
def test_the_list_age_decides_which_comparison_a_match_joins(age, fresh, aged):
    case, = _build(lists=_list(DAY - timedelta(days=age))).cases
    assert (case.fresh_no_odds is not None, case.aged_no_odds is not None) == (fresh, aged)
    assert (case.fresh is not None) == fresh


def test_the_aged_comparison_reads_the_older_list_beside_a_fresh_one():
    case, = _build(lists=_list(DAY - timedelta(days=5)) + _list(DAY - timedelta(days=40), gap=-100)).cases
    assert case.fresh_no_odds == pytest.approx(_elo(100)) and case.aged_no_odds == pytest.approx(_elo(-100))


def test_a_list_published_after_the_prediction_day_is_not_used():
    lists = _list(DAY - timedelta(days=5)) + _list(DAY + timedelta(days=1), gap=-400)
    assert _build(lists=lists).cases == _build().cases


def test_an_unpriced_match_has_only_no_odds_forecasts():
    case, = _build([_row(market_prob=None)]).cases
    assert (case.market, case.blend, case.fresh) == (None, None, None) and case.no_odds != 0.5


def test_matches_on_the_womens_side_are_grouped_apart():
    assert _build().cases[0].group == "MEN"
    assert _build(namespace="WTA").cases[0].group == "WOMEN"
    labelled = {**PLAYERS, 2: Player(2, "P2", "p2", "WTA")}
    assert _build(players=labelled).cases[0].group == "WOMEN"


# --- the command ---

def test_count_output_carries_no_result_or_loss():
    text = "\n".join(command.count_lines(_build(), "abc"))
    assert "COUNTS ONLY" in text and "log loss" not in text.lower() and "won" not in text.lower()


def test_unfinished_and_unknown_results_are_dropped_and_counted():
    sample = _build([_row(match_id=i) for i in (1, 2, 3, 4)])
    results = {1: MatchResult(True, True), 2: MatchResult(True, False), 3: MatchResult(None, False)}
    scored, dropped = command.with_results(sample.cases, results)
    assert len(scored) == 1 and dropped == 3


def _score(monkeypatch, path):
    reads = []

    async def load():
        return _build([_row(match_id=i) for i in range(30)]), "abc"

    async def results(ids):
        reads.append(ids)
        return {i: MatchResult(i % 2 == 0, True) for i in ids}

    monkeypatch.setattr(command, "_load_sample", load)
    monkeypatch.setattr(command, "_load_results", results)
    return reads, lambda: asyncio.run(command.run(score=True, path=path))


def test_the_report_is_saved_before_it_is_returned(monkeypatch, tmp_path):
    path = tmp_path / "check" / "score.txt"
    _, score = _score(monkeypatch, path)
    report = score()
    assert report == path.read_text(encoding="utf-8") and "VERDICT" in report and "abc" in report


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
