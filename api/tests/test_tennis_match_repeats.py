"""The same match stored twice counts once, by its better copy; a real rematch stays (75)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.tennis_match_repeats import StoredMatch, best_copy_ids, dropped_copies, rank_or_copy

START = datetime(2026, 4, 12, 23, 0, tzinfo=timezone.utc)


def _copy(match_id: int, hours: float = 0, *, p1: int = 1, p2: int = 2, finished: bool = True) -> StoredMatch:
    return StoredMatch(match_id, START + timedelta(hours=hours), p1, p2, finished)


def test_the_copy_with_a_finished_score_wins_whatever_its_date_or_order() -> None:
    early, late = _copy(1, finished=False), _copy(2, hours=3, p1=2, p2=1)
    assert best_copy_ids([early, late]) == best_copy_ids([late, early]) == {2}


def test_equally_good_copies_keep_the_lowest_id() -> None:
    assert best_copy_ids([_copy(9), _copy(4, hours=2)]) == {4}
    assert best_copy_ids([_copy(9, finished=False), _copy(4, hours=2, finished=False)]) == {4}


def test_twelve_hours_apart_is_a_repeat_and_more_is_a_rematch() -> None:
    assert best_copy_ids([_copy(1), _copy(2, hours=12)]) == {1}
    assert best_copy_ids([_copy(1), _copy(2, hours=12.1)]) == {1, 2}


def test_a_next_day_rematch_and_other_pairs_stay() -> None:
    assert best_copy_ids([_copy(1), _copy(2, hours=25), _copy(3, p2=3), _copy(4, p1=3)]) == {1, 2, 3, 4}


def test_three_copies_keep_one() -> None:
    assert best_copy_ids([_copy(1, finished=False), _copy(2, hours=1), _copy(3, hours=2)]) == {2}


def test_a_match_without_a_start_time_is_never_called_a_repeat() -> None:
    assert best_copy_ids([_copy(1), StoredMatch(2, None, 1, 2, True), StoredMatch(3, None, 1, 2, True)]) == {1, 2, 3}


def test_no_rows() -> None:
    assert best_copy_ids([]) == set()


def test_dropped_copies_are_listed_under_the_copy_kept() -> None:
    rows = [_copy(1, finished=False), _copy(2, hours=1), _copy(3, hours=2), _copy(8, p2=5)]
    assert dropped_copies(rows) == {2: [3, 1]}


def test_a_missing_rank_comes_from_the_same_player_in_a_dropped_copy() -> None:
    # The dropped copy lists the players the other way round.
    copies = [{2: 40, 1: 7}]
    assert rank_or_copy(None, 1, copies) == 7
    assert rank_or_copy(None, 2, copies) == 40


def test_a_stored_rank_is_never_replaced() -> None:
    assert rank_or_copy(12, 1, [{1: 7}]) == 12


def test_a_rank_no_copy_holds_stays_missing() -> None:
    assert rank_or_copy(None, 1, []) is None
    assert rank_or_copy(None, 1, [{1: None}, {1: 0}]) is None
    assert rank_or_copy(None, 1, [{1: None}, {1: 9}]) == 9
