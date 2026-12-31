import pytest

from app.core.tennis_tiebreak import serve_point_prob, tiebreak_table, tiebreak_win_prob

HOLD_PAIRS = [(0.80, 0.80), (0.88, 0.74), (0.60, 0.72), (0.99, 0.99), (0.99, 0.25)]


def _spws(holds: tuple[float, float]) -> tuple[float, float]:
    return serve_point_prob(holds[0]), serve_point_prob(holds[1])


def _played_out(p: float, q: float, a_first: bool, points: int = 400) -> tuple[float, float, float]:
    """A's win probability and each player's mean serve points, one point at a time."""
    live = {(0, 0): 1.0}
    a_wins = a_points = b_points = 0.0
    for n in range(points):
        a_serves = (((n + 1) // 2) % 2 == 0) == a_first
        following: dict[tuple[int, int], float] = {}
        for (a, b), mass in live.items():
            if a_serves:
                a_points += mass
            else:
                b_points += mass
            chance = p if a_serves else 1.0 - q
            for score, part in (((a + 1, b), mass * chance), ((a, b + 1), mass * (1.0 - chance))):
                if max(score) >= 7 and abs(score[0] - score[1]) >= 2:
                    a_wins += part if score[0] > score[1] else 0.0
                else:
                    following[score] = following.get(score, 0.0) + part
        live = following
    return a_wins, a_points, b_points


@pytest.mark.parametrize("holds", HOLD_PAIRS)
@pytest.mark.parametrize("a_first", [True, False])
def test_the_table_matches_a_point_by_point_count(holds, a_first):
    p, q = _spws(holds)
    table = tiebreak_table(p, q, a_first)
    a_wins, a_points, b_points = _played_out(p, q, a_first)

    assert sum(table.values()) == pytest.approx(1.0, abs=1e-12)
    assert sum(m for row, m in table.items() if row.a_wins) == pytest.approx(a_wins, abs=1e-9)
    assert sum(m * (row.a_won + row.a_lost) for row, m in table.items()) == pytest.approx(a_points, abs=1e-4)
    assert sum(m * (row.b_won + row.b_lost) for row, m in table.items()) == pytest.approx(b_points, abs=1e-4)
    assert tiebreak_win_prob(p, q) == pytest.approx(a_wins, abs=1e-9)


@pytest.mark.parametrize("a_first", [True, False])
def test_every_row_is_a_legal_finish(a_first):
    for row in tiebreak_table(0.66, 0.58, a_first):
        a, b = row.a_won + row.b_lost, row.b_won + row.a_lost
        assert row.a_wins == (a > b)
        assert max(a, b) == 7 and min(a, b) <= 5 or min(a, b) >= 6 and abs(a - b) == 2
        assert abs((row.a_won + row.a_lost) - (row.b_won + row.b_lost)) <= 1


def test_equal_players_split_tiebreaks():
    assert tiebreak_win_prob(0.64, 0.64) == pytest.approx(0.5, abs=1e-12)


def test_swapping_the_players_mirrors_the_result():
    assert tiebreak_win_prob(0.70, 0.60) == pytest.approx(1.0 - tiebreak_win_prob(0.60, 0.70), abs=1e-12)
    table, mirror = tiebreak_table(0.70, 0.60, True), tiebreak_table(0.60, 0.70, False)
    for row, mass in table.items():
        swapped = type(row)(not row.a_wins, row.b_won, row.b_lost, row.a_won, row.a_lost)
        assert mirror[swapped] == pytest.approx(mass, abs=1e-12)


def test_the_stronger_server_wins_more_than_the_hold_ratio_said():
    assert tiebreak_win_prob(*_spws((0.88, 0.74))) == pytest.approx(0.633, abs=0.001)


def test_a_seven_nil_finish_has_three_and_four_serve_points():
    # Service runs A, BB, AA, BB when A starts.
    table = tiebreak_table(0.7, 0.6, True)
    row = next(r for r in table if r.a_wins and r.a_lost == 0 and r.b_won == 0)
    assert (row.a_won, row.b_lost) == (3, 4)
    assert table[row] == pytest.approx(0.7**3 * 0.4**4)


def test_play_past_six_all_is_kept_and_the_folded_tail_is_negligible():
    p, q = _spws((0.99, 0.99))
    table = tiebreak_table(p, q, True)
    longest = max(row.a_won + row.a_lost for row in table)
    assert longest > 7
    assert sum(m for row, m in table.items() if row.a_won + row.a_lost == longest) < 1e-6
