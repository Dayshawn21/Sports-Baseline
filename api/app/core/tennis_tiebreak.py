"""Exact 7-point tiebreak from the two players' serve-point win probabilities.

Service goes one point, then two each, and play from 6-6 continues until
someone leads by two.

Pure: no DB, no I/O.
"""
from __future__ import annotations

from math import comb
from typing import Literal, NamedTuple, get_args

from app.core.prop_projection import markov_hold

# `hold-ratio` is the original shortcut, hold_a / (hold_a + hold_b) with no
# points played. props-v4 was stored under it, so it stays the default.
TiebreakRule = Literal["hold-ratio", "exact"]

_SPW_SEARCH_STEPS = 60
# Pairs of points kept after 6-6. Two 0.99 holds bring a pair back to level
# about 72% of the time, so this many leaves under 1e-6 on the last one.
_PAIRS_AFTER_SIX_ALL = 45


class TiebreakOutcome(NamedTuple):
    """How a tiebreak ends: each player's points won and lost on their own serve."""

    a_wins: bool
    a_won: int
    a_lost: int
    b_won: int
    b_lost: int


def is_exact(rule: TiebreakRule) -> bool:
    if rule not in get_args(TiebreakRule):
        raise ValueError(f"unknown tiebreak rule: {rule}")
    return rule == "exact"


def serve_point_prob(hold: float) -> float:
    """The serve-point win probability whose game chain holds with `hold`.

    `markov_hold` rises with the serve-point probability on [0, 1], so a
    bounded bisection is exact enough and cannot loop.
    """
    target = min(1.0, max(0.0, float(hold)))
    low, high = 0.0, 1.0
    for _ in range(_SPW_SEARCH_STEPS):
        mid = (low + high) / 2.0
        if markov_hold(mid) < target:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def _win_from_level(spw_a: float, spw_b: float) -> float:
    """A's chance from 6-6, where each pair of points has one serve by each player."""
    a_takes_both = spw_a * (1.0 - spw_b)
    b_takes_both = (1.0 - spw_a) * spw_b
    return a_takes_both / (a_takes_both + b_takes_both)


def tiebreak_win_prob(spw_a: float, spw_b: float) -> float:
    """A's chance of winning the tiebreak, whoever serves first.

    Playing all 12 points out never changes a winner who got to 7 first, and
    each player serves six of them, so only 7 or more, or 6-6, matters.
    """
    def share(successes: int, chance: float) -> float:
        return comb(6, successes) * chance**successes * (1.0 - chance) ** (6 - successes)

    points = [0.0] * 13
    for on_serve in range(7):
        for on_return in range(7):
            points[on_serve + on_return] += share(on_serve, spw_a) * share(on_return, 1.0 - spw_b)
    return sum(points[7:]) + points[6] * _win_from_level(spw_a, spw_b)


def _a_serves(point: int, a_first: bool) -> bool:
    return (((point + 1) // 2) % 2 == 0) == a_first


def tiebreak_table(spw_a: float, spw_b: float, a_first: bool) -> dict[TiebreakOutcome, float]:
    """Exact distribution of how the tiebreak ends for a given first server.

    After the last kept pair the remaining mass is split by the closed-form
    win probability, so A's total still equals `tiebreak_win_prob`.
    """
    table: dict[TiebreakOutcome, float] = {}

    def add(outcome: TiebreakOutcome, mass: float) -> None:
        table[outcome] = table.get(outcome, 0.0) + mass

    # (a_won, a_lost, b_won, b_lost)
    live = {(0, 0, 0, 0): 1.0}
    for point in range(12):
        following: dict[tuple[int, int, int, int], float] = {}
        for (a_won, a_lost, b_won, b_lost), mass in live.items():
            if _a_serves(point, a_first):
                steps = (((a_won + 1, a_lost, b_won, b_lost), spw_a), ((a_won, a_lost + 1, b_won, b_lost), 1.0 - spw_a))
            else:
                steps = (((a_won, a_lost, b_won + 1, b_lost), spw_b), ((a_won, a_lost, b_won, b_lost + 1), 1.0 - spw_b))
            for state, chance in steps:
                a_points, b_points = state[0] + state[3], state[2] + state[1]
                if max(a_points, b_points) == 7:
                    add(TiebreakOutcome(a_points == 7, *state), mass * chance)
                else:
                    following[state] = following.get(state, 0.0) + mass * chance
        live = following

    win = _win_from_level(spw_a, spw_b)
    for pair in range(_PAIRS_AFTER_SIX_ALL):
        last = pair == _PAIRS_AFTER_SIX_ALL - 1
        level: dict[tuple[int, int, int, int], float] = {}
        for (a_won, a_lost, b_won, b_lost), mass in live.items():
            a_share = win if last else spw_a * (1.0 - spw_b)
            b_share = 1.0 - win if last else (1.0 - spw_a) * spw_b
            add(TiebreakOutcome(True, a_won + 1, a_lost, b_won, b_lost + 1), mass * a_share)
            add(TiebreakOutcome(False, a_won, a_lost + 1, b_won + 1, b_lost), mass * b_share)
            for state, chance in (
                ((a_won + 1, a_lost, b_won + 1, b_lost), spw_a * spw_b),
                ((a_won, a_lost + 1, b_won, b_lost + 1), (1.0 - spw_a) * (1.0 - spw_b)),
            ):
                level[state] = level.get(state, 0.0) + mass * chance
        live = level
    return table
