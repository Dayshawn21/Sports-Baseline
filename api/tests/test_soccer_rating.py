import datetime as dt
from math import exp, factorial

import pytest

from app.core.soccer_rating import (
    CompetitionGoals,
    TeamRating,
    expected_goals,
    outcome_index,
    replay,
    season_start,
    three_way_probabilities,
    update,
)
from app.core.soccer_rating_backtest import MIN_COMPETITION_MATCHES, RatingParams
from app.core.soccer_records import SoccerResult

PARAMS = RatingParams(k=0.05, carry=0.8, promoted_offset=0.2, rho=0.0)


def _poisson(lam: float, goals: int) -> float:
    return exp(-lam) * lam**goals / factorial(goals)


def _plain_poisson(lh: float, la: float) -> tuple[float, float, float]:
    home = draw = away = 0.0
    for i in range(11):
        for j in range(11):
            p = _poisson(lh, i) * _poisson(la, j)
            if i > j:
                home += p
            elif i == j:
                draw += p
            else:
                away += p
    total = home + draw + away
    return home / total, draw / total, away / total


def _result(day: dt.date, home: str, away: str, hs: int, as_: int, season: int = 2021, comp: str = "eng.1") -> SoccerResult:
    return SoccerResult(season, comp, "REG", day, "final", home, away, hs, as_)


def test_probabilities_sum_to_one():
    for rho in (0.0, -0.05, -0.1):
        probs = three_way_probabilities(1.6, 1.1, rho)
        assert sum(probs) == pytest.approx(1.0)
        assert all(p > 0 for p in probs)


def test_rho_zero_is_plain_independent_poisson():
    assert three_way_probabilities(1.6, 1.1, 0.0) == pytest.approx(_plain_poisson(1.6, 1.1))


def test_negative_rho_raises_the_draw():
    assert three_way_probabilities(1.4, 1.2, -0.1)[1] > three_way_probabilities(1.4, 1.2, 0.0)[1]


def test_equal_ratings_give_a_home_edge_only_through_the_means():
    flat = TeamRating(0.0, 0.0)
    lh, la = expected_goals(flat, flat, 1.5, 1.2)
    assert (lh, la) == pytest.approx((1.5, 1.2))
    lh, la = expected_goals(flat, flat, 1.3, 1.3)
    assert lh == pytest.approx(la)
    probs = three_way_probabilities(lh, la, 0.0)
    assert probs[0] == pytest.approx(probs[2])


def test_expected_goals_use_attack_minus_defense():
    home, away = TeamRating(0.2, 0.1), TeamRating(-0.1, 0.3)
    lh, la = expected_goals(home, away, 1.5, 1.2)
    assert lh == pytest.approx(1.5 * exp(0.2 - 0.3))
    assert la == pytest.approx(1.2 * exp(-0.1 - 0.1))


def test_update_moves_ratings_by_the_poisson_gradient():
    home, away = TeamRating(0.1, 0.0), TeamRating(0.0, 0.2)
    new_home, new_away = update(home, away, 1.5, 1.0, 3, 0, k=0.05)
    assert new_home.att == pytest.approx(0.1 + 0.05 * (3 - 1.5))
    assert new_away.dfn == pytest.approx(0.2 - 0.05 * (3 - 1.5))
    assert new_away.att == pytest.approx(0.0 + 0.05 * (0 - 1.0))
    assert new_home.dfn == pytest.approx(0.0 - 0.05 * (0 - 1.0))


def test_season_start_rules():
    rating = TeamRating(0.5, -0.25)
    assert season_start(None, played_last_season=False, previous_season_known=False, params=PARAMS) == TeamRating(0.0, 0.0)
    assert season_start(rating, played_last_season=True, previous_season_known=True, params=PARAMS) == TeamRating(0.4, -0.2)
    assert season_start(rating, played_last_season=False, previous_season_known=True, params=PARAMS) == TeamRating(-0.2, -0.2)
    assert season_start(None, played_last_season=False, previous_season_known=True, params=PARAMS) == TeamRating(-0.2, -0.2)


def test_competition_goals_use_starting_means_until_enough_matches():
    goals = CompetitionGoals()
    assert goals.means() == (1.5, 1.2)
    for _ in range(MIN_COMPETITION_MATCHES - 1):
        goals.add(3, 0)
    assert goals.means() == (1.5, 1.2)
    goals.add(3, 0)
    assert goals.means() == pytest.approx((3.0, 0.0))


def test_outcome_index():
    assert outcome_index(2, 1) == 0
    assert outcome_index(1, 1) == 1
    assert outcome_index(0, 3) == 2


def test_matches_on_one_date_do_not_see_each_other():
    day = dt.date(2021, 8, 14)
    alone = replay([_result(day, "A", "B", 0, 0), _result(day, "C", "D", 0, 0)], PARAMS, (2021,))
    with_big_win = replay([_result(day, "A", "B", 9, 0), _result(day, "C", "D", 0, 0)], PARAMS, (2021,))
    assert alone[1].probs == with_big_win[1].probs
    assert alone[0].probs == alone[1].probs


def test_a_later_date_sees_the_earlier_result():
    first, second = dt.date(2021, 8, 14), dt.date(2021, 8, 21)
    rated = replay([_result(first, "A", "B", 4, 0), _result(second, "A", "C", 0, 0)], PARAMS, (2021,))
    flat = three_way_probabilities(1.5, 1.2, 0.0)
    assert rated[1].probs[0] > flat[0]


def test_warm_up_matches_are_never_scored_and_order_is_by_date():
    results = [
        _result(dt.date(2022, 8, 6), "A", "B", 1, 0, season=2022),
        _result(dt.date(2021, 8, 14), "A", "B", 1, 0),
    ]
    rated = replay(results, PARAMS, (2022,))
    assert [(m.season, m.home_team) for m in rated] == [(2022, "A")]
    assert rated[0].outcome == 0


def test_carry_and_promoted_prior_at_a_season_boundary():
    params = RatingParams(k=0.1, carry=0.5, promoted_offset=0.3, rho=0.0)
    results = [
        _result(dt.date(2021, 8, 14), "A", "B", 3, 0),
        _result(dt.date(2022, 8, 6), "A", "P", 0, 0, season=2022),
    ]
    rated = replay(results, params, (2022,))
    a_att = 0.5 * (0.1 * (3 - 1.5))
    a_dfn = 0.5 * (-0.1 * (0 - 1.2))
    lh = 1.5 * exp(a_att - (-0.3))
    la = 1.2 * exp(-0.3 - a_dfn)
    assert rated[0].probs == pytest.approx(three_way_probabilities(lh, la, 0.0))


def test_competition_means_are_kept_apart():
    day = dt.date(2021, 8, 14)
    results = [_result(day + dt.timedelta(days=i), "A", "B", 5, 0, comp="ger.1") for i in range(MIN_COMPETITION_MATCHES)]
    results.append(_result(day + dt.timedelta(days=60), "X", "Y", 0, 0, comp="ita.1"))
    rated = replay(results, PARAMS, (2021,))
    assert rated[-1].probs == pytest.approx(three_way_probabilities(1.5, 1.2, 0.0))


def test_season_day_counts_from_the_competition_season_opener():
    results = [
        _result(dt.date(2021, 8, 14), "A", "B", 1, 0),
        _result(dt.date(2021, 9, 18), "A", "C", 1, 0),
    ]
    assert [m.season_day for m in replay(results, PARAMS, (2021,))] == [0, 35]


def test_unscored_or_early_rows_are_refused_or_skipped():
    day = dt.date(2021, 8, 14)
    unfinished = SoccerResult(2021, "eng.1", "REG", day, "scheduled", "A", "B", None, None)
    assert replay([unfinished], PARAMS, (2021,)) == []
    with pytest.raises(ValueError):
        replay([_result(day, "A", "B", 1, 0, season=2020)], PARAMS, (2020,))
