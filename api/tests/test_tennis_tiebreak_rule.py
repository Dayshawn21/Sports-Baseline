"""The opt-in exact tiebreak in the 48c chain, solver and simulation.

The frozen values were recorded before the rule existed. They pin props-v3's
first-set chain and props-v4's draws, which must not move while both accrue.
"""
import math

import numpy as np
import pytest

from app.core.tennis_first_set import first_set_distribution
from app.core.tennis_match_chain import (
    SET_EFFECT_SD, match_distribution, mixed_match_distribution, p_over_line, solve_holds,
)
from app.core.tennis_match_sim import _play_set, _server_tables, _Tally, _tiebreaks, simulate_match
from app.core.tennis_tiebreak import serve_point_prob, tiebreak_win_prob


def test_the_first_set_chain_is_frozen() -> None:
    dist = first_set_distribution(0.88, 0.74)

    assert dist.total_games == pytest.approx({
        6: 0.012677778944, 7: 0.068028292224, 8: 0.12989448519045121, 9: 0.2423570423451648,
        10: 0.26148760067251475, 12: 0.09069220467814089, 13: 0.1948625959457284,
    }, abs=1e-12)
    assert dist.player_games[7] == pytest.approx(0.1711862250693098, abs=1e-12)


@pytest.mark.parametrize(("win_prob", "best_of", "line", "p_over", "hold_a", "hold_b"), [
    (0.68, 3, 22.5, 0.52, 0.9417394425798717, 0.8532729105034482),
    (0.68, 5, 38.5, 0.48, 0.8882073521163187, 0.8046982689727311),
    (0.35, 3, 20.5, 0.50, 0.5051222050722046, 0.5948777949277955),
])
def test_default_solved_holds_are_frozen(
    win_prob: float, best_of: int, line: float, p_over: float, hold_a: float, hold_b: float,
) -> None:
    solution = solve_holds(win_prob, best_of, total_line=line, p_over=p_over)

    assert (solution.hold_a, solution.hold_b) == pytest.approx((hold_a, hold_b), abs=1e-10)


@pytest.mark.parametrize(("hold_a", "hold_b", "best_of", "seed", "expected"), [
    (0.88, 0.74, 3, 7, [
        [52199, 40110], [184064, 175227], [85235, 114322], [21340, 14257], [8047, 13170], [11578, 5859], 1638]),
    (0.95, 0.93, 5, 11, [
        [87316, 85347], [337527, 336301], [114456, 120129], [36112, 23159], [13395, 20630], [6100, 5204], 6984]),
    (0.62, 0.68, 3, 3, [
        [43816, 48912], [167542, 173196], [136640, 128102], [24386, 15373], [9207, 13511], [14727, 17206], 1176]),
])
def test_default_draws_are_frozen(hold_a: float, hold_b: float, best_of: int, seed: int, expected: list) -> None:
    sim = simulate_match(
        hold_a, hold_b, best_of, 0.08, 0.05, 0.03, 0.045, seed=seed, ace_shape=5.78, df_shape=12.89,
    )

    players = (sim.games_won, sim.serve_points_won, sim.serve_points_lost, sim.aces, sim.double_faults, sim.breaks)
    assert [*(values.sum(axis=1).tolist() for values in players), int(sim.tie_breaks.sum())] == expected


def test_exact_moves_only_the_tiebreak_winner_in_one_set() -> None:
    shortcut = match_distribution(0.88, 0.74, 1)
    exact = match_distribution(0.88, 0.74, 1, tiebreak="exact")
    reaches_tiebreak = exact.total_games[13]
    gain = tiebreak_win_prob(serve_point_prob(0.88), serve_point_prob(0.74)) - 0.88 / (0.88 + 0.74)

    assert exact.total_games == pytest.approx(shortcut.total_games)
    assert exact.win_prob - shortcut.win_prob == pytest.approx(reaches_tiebreak * gain)


def test_exact_chain_mirrors_when_players_swap() -> None:
    forward = mixed_match_distribution(0.85, 0.72, 3, SET_EFFECT_SD, tiebreak="exact")
    reverse = mixed_match_distribution(0.72, 0.85, 3, SET_EFFECT_SD, tiebreak="exact")

    assert forward.win_prob == pytest.approx(1.0 - reverse.win_prob)
    assert forward.total_games == pytest.approx(reverse.total_games)


@pytest.mark.parametrize(("win_prob", "best_of", "line", "p_over"), [
    (0.68, 3, 22.5, 0.52), (0.35, 3, 21.5, 0.53), (0.85, 3, 20.5, 0.47), (0.68, 5, 35.5, 0.54),
])
def test_exact_solved_holds_reproduce_their_targets(win_prob: float, best_of: int, line: float, p_over: float) -> None:
    solution = solve_holds(win_prob, best_of, total_line=line, p_over=p_over, tiebreak="exact")
    rebuilt = mixed_match_distribution(solution.hold_a, solution.hold_b, best_of, SET_EFFECT_SD, tiebreak="exact")

    assert not solution.clamped
    assert solution.distribution == rebuilt
    assert rebuilt.win_prob == pytest.approx(win_prob, abs=1e-5)
    assert p_over_line(rebuilt.total_games, line) == pytest.approx(p_over, abs=1e-5)


def test_exact_flags_a_total_only_the_shortcut_could_reach() -> None:
    # At high holds a fair tiebreak favors the stronger server, so matches end
    # in fewer sets and this best-of-5 over price is out of range.
    shortcut, exact = (
        solve_holds(0.68, 5, total_line=38.5, p_over=0.48, tiebreak=rule) for rule in ("hold-ratio", "exact")
    )

    assert not shortcut.clamped
    assert exact.clamped
    assert (exact.hold_a + exact.hold_b) / 2 == pytest.approx(0.95)
    assert exact.distribution.win_prob == pytest.approx(0.68, abs=1e-5)


@pytest.mark.parametrize(("hold_a", "hold_b"), [(0.88, 0.74), (0.95, 0.93), (0.66, 0.72)])
@pytest.mark.parametrize(("best_of", "line"), [(3, 22.5), (5, 38.5)])
def test_exact_draws_agree_with_the_exact_chain(hold_a: float, hold_b: float, best_of: int, line: float) -> None:
    draws = 20_000
    sim = simulate_match(hold_a, hold_b, best_of, 0.0, 0.0, 0.0, 0.0, draws=draws, seed=19, tiebreak="exact")
    chain = mixed_match_distribution(hold_a, hold_b, best_of, SET_EFFECT_SD, tiebreak="exact")

    def agrees(sampled: float, expected: float) -> bool:
        return abs(sampled - expected) <= 4 * math.sqrt(expected * (1 - expected) / draws)

    assert agrees(sim.a_wins.mean(), chain.win_prob)
    assert agrees((sim.total_games > line).mean(), sum(p for games, p in chain.total_games.items() if games > line))
    for sets, p in chain.set_count.items():
        assert agrees((sim.sets_won.sum(axis=0) == sets).mean(), p)


def test_a_tiebreak_adds_its_points_once_and_no_break() -> None:
    # One set with a shared seed plays the same service games under both rules,
    # so any difference in serve points is the tiebreak itself.
    shortcut, exact = (
        simulate_match(0.9, 0.86, 1, 0.0, 0.0, 0.0, 0.0, seed=23, tiebreak=rule) for rule in ("hold-ratio", "exact")
    )
    won = exact.serve_points_won - shortcut.serve_points_won
    lost = exact.serve_points_lost - shortcut.serve_points_lost
    played = exact.tie_breaks == 1

    assert 0 < played.sum() < played.size
    assert np.array_equal(exact.tie_breaks, shortcut.tie_breaks)
    assert np.array_equal(exact.breaks, shortcut.breaks)
    assert not won[:, ~played].any() and not lost[:, ~played].any()
    points = np.array([won[0] + lost[1], won[1] + lost[0]])[:, played]
    high, low = points.max(axis=0), points.min(axis=0)
    assert np.all(((high == 7) & (low <= 5)) | ((high > 7) & (high - low == 2)))
    assert np.array_equal(points[0] > points[1], exact.a_wins[played])


@pytest.mark.parametrize("a_first", [True, False])
def test_serve_order_through_a_tiebreak(a_first: bool) -> None:
    draws = 4_000
    nodes = np.zeros(draws, dtype=np.int64)
    tables = (_server_tables([0.95]), _server_tables([0.95]))
    a_serves = np.full(draws, a_first)

    def play(rule: str) -> tuple[_Tally, np.ndarray, np.ndarray]:
        tally = _Tally(*(np.zeros((2, draws), dtype=np.int64) for _ in range(4)), np.zeros(draws, dtype=np.int64))
        serving = a_serves.copy()
        games = _play_set(
            np.ones(draws, dtype=bool), serving, tables, _tiebreaks([0.95], [0.95], tables, rule),
            nodes, tally, np.random.default_rng(5),
        )
        return tally, serving, games

    (shortcut, _, _), (exact, serving, games) = play("hold-ratio"), play("exact")
    served = exact.points_won + exact.points_lost - shortcut.points_won - shortcut.points_lost
    seven_love = served.sum(axis=0) == 7
    first, second = (0, 1) if a_first else (1, 0)

    assert seven_love.any()
    assert np.all(served[first, seven_love] == 3) and np.all(served[second, seven_love] == 4)
    assert np.array_equal(serving, np.where(games.sum(axis=0) % 2 == 0, a_first, not a_first))


def test_an_unknown_rule_is_refused() -> None:
    with pytest.raises(ValueError, match="tiebreak rule"):
        match_distribution(0.8, 0.7, tiebreak="ratio")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="tiebreak rule"):
        simulate_match(0.8, 0.7, 3, 0.0, 0.0, 0.0, 0.0, tiebreak="ratio")  # type: ignore[arg-type]
