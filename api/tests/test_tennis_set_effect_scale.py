"""The opt-in log-odds set effect in the 48c chain, solver and simulation.

`test_tennis_tiebreak_rule` holds the frozen props-v3 and props-v4 outputs that
the default scale must keep producing.
"""
import math

import pytest

from app.core.tennis_match_chain import (
    SET_EFFECT_SD, match_distribution, mixed_match_distribution, p_over_line, shifted_holds, solve_holds,
)
from app.core.tennis_match_sim import simulate_match

LOG_ODDS_SD = 0.9


def _logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def test_a_probability_shift_is_the_same_at_every_level() -> None:
    assert shifted_holds(0.80, 0.70, 0.07, "probability") == pytest.approx((0.87, 0.63))
    assert shifted_holds(0.62, 0.60, 0.07, "probability") == pytest.approx((0.69, 0.53))


def test_a_log_odds_shift_moves_each_hold_by_the_same_log_odds() -> None:
    hold_a, hold_b = shifted_holds(0.80, 0.70, 0.45, "log-odds")

    assert _logit(hold_a) - _logit(0.80) == pytest.approx(0.45)
    assert _logit(hold_b) - _logit(0.70) == pytest.approx(-0.45)


def test_a_log_odds_shift_shrinks_as_holds_rise() -> None:
    moves = [shifted_holds(hold, hold, 0.45, "log-odds")[0] - hold for hold in (0.60, 0.70, 0.80, 0.90)]

    assert moves == sorted(moves, reverse=True)
    assert moves[-1] > 0


def test_a_log_odds_shift_survives_a_hold_of_one() -> None:
    assert 0.0 < shifted_holds(1.0, 0.0, 0.45, "log-odds")[1] < shifted_holds(1.0, 0.0, 0.45, "log-odds")[0] < 1.0


def test_the_default_scale_is_todays_probability_shift() -> None:
    default = mixed_match_distribution(0.85, 0.72, 3, SET_EFFECT_SD)

    assert default == mixed_match_distribution(0.85, 0.72, 3, SET_EFFECT_SD, effect_scale="probability")
    assert solve_holds(0.68, total_line=22.5) == solve_holds(
        0.68, total_line=22.5, effect_sd=SET_EFFECT_SD, effect_scale="probability",
    )


def test_a_small_shift_agrees_between_scales() -> None:
    # Near a hold h, a log-odds shift s moves it by about s * h * (1 - h).
    probability = mixed_match_distribution(0.75, 0.75, 3, 0.02)
    log_odds = mixed_match_distribution(0.75, 0.75, 3, 0.02 / (0.75 * 0.25), effect_scale="log-odds")

    assert log_odds.set_count == pytest.approx(probability.set_count, abs=1e-4)


def test_the_log_odds_chain_mirrors_when_players_swap() -> None:
    forward, reverse = (
        mixed_match_distribution(a, b, 3, LOG_ODDS_SD, "exact", "log-odds") for a, b in ((0.85, 0.72), (0.72, 0.85))
    )

    assert forward.win_prob == pytest.approx(1.0 - reverse.win_prob)
    assert forward.total_games == pytest.approx(reverse.total_games)


@pytest.mark.parametrize(("hold_a", "hold_b"), [(0.64, 0.60), (0.74, 0.68), (0.86, 0.78)])
@pytest.mark.parametrize(("best_of", "line"), [(3, 22.5), (5, 38.5)])
def test_log_odds_draws_agree_with_the_chain(hold_a: float, hold_b: float, best_of: int, line: float) -> None:
    draws = 20_000
    sim = simulate_match(
        hold_a, hold_b, best_of, 0.0, 0.0, 0.0, 0.0, draws=draws, seed=19,
        effect_sd=LOG_ODDS_SD, tiebreak="exact", effect_scale="log-odds",
    )
    chain = mixed_match_distribution(hold_a, hold_b, best_of, LOG_ODDS_SD, "exact", "log-odds")

    def agrees(sampled: float, expected: float) -> bool:
        return abs(sampled - expected) <= 4 * math.sqrt(expected * (1 - expected) / draws)

    assert agrees(sim.a_wins.mean(), chain.win_prob)
    assert agrees((sim.total_games > line).mean(), sum(p for games, p in chain.total_games.items() if games > line))
    for sets, p in chain.set_count.items():
        assert agrees((sim.sets_won.sum(axis=0) == sets).mean(), p)


def test_log_odds_solved_holds_reproduce_their_targets() -> None:
    solution = solve_holds(
        0.68, total_line=22.5, p_over=0.52, effect_sd=LOG_ODDS_SD, tiebreak="exact", effect_scale="log-odds",
    )
    rebuilt = mixed_match_distribution(solution.hold_a, solution.hold_b, 3, LOG_ODDS_SD, "exact", "log-odds")

    assert not solution.clamped
    assert solution.distribution == rebuilt
    assert rebuilt.win_prob == pytest.approx(0.68, abs=1e-5)
    assert p_over_line(rebuilt.total_games, 22.5) == pytest.approx(0.52, abs=1e-5)


def test_no_effect_is_the_plain_chain_on_either_scale() -> None:
    assert mixed_match_distribution(0.8, 0.7, 3, 0.0, effect_scale="log-odds") == match_distribution(0.8, 0.7, 3)


def test_log_odds_never_borrows_the_probability_default() -> None:
    with pytest.raises(ValueError, match="log-odds set effect needs its own sd"):
        solve_holds(0.6, total_line=22.5, effect_scale="log-odds")
    with pytest.raises(ValueError, match="log-odds set effect needs its own sd"):
        simulate_match(0.8, 0.7, 3, 0.0, 0.0, 0.0, 0.0, effect_scale="log-odds")


def test_an_unknown_scale_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown set effect scale"):
        shifted_holds(0.8, 0.7, 0.1, "logit")  # type: ignore[arg-type]
