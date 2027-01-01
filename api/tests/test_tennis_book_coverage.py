from datetime import datetime, timedelta, timezone

import pytest

from app.core.tennis_book_coverage import CANDIDATES, DayCoverage, choose_book, count_day, filter_ignored

DAY = timedelta(days=1)
DAY_1 = datetime(2027, 1, 10, 15, tzinfo=timezone.utc)
DAY_2 = DAY_1 + DAY


def _day(start: datetime = DAY_1, stored: int = 100, **added: int) -> DayCoverage:
    return DayCoverage(start, start + DAY, stored, 60, {"BetMGM": 0, "Caesars": 0, "BetRivers": 0, **added})


def test_a_candidate_is_credited_only_with_matches_fanduel_lacks():
    day = count_day(DAY_1, DAY_2, 10, {"FanDuel": {1, 2, 3}, "BetMGM": {2, 3, 4, 5}, "Caesars": {1}, "BetRivers": set()})
    assert day == DayCoverage(DAY_1, DAY_2, 10, 3, {"BetMGM": 2, "Caesars": 0, "BetRivers": 0})


def test_a_refused_candidate_is_absent_not_zero():
    assert "Caesars" not in count_day(DAY_1, DAY_2, 10, {"FanDuel": {1}, "BetMGM": {2}}).added


@pytest.mark.parametrize(("added", "chosen"), [(4, None), (5, "Caesars")])
def test_five_per_hundred_over_both_days_is_the_bar(added, chosen):
    assert choose_book([_day(Caesars=added), _day(DAY_2, Caesars=5)]) == chosen


def test_the_rate_pools_matches_rather_than_averaging_days():
    assert choose_book([_day(stored=40, BetMGM=4), _day(DAY_2, stored=200, BetMGM=6)]) is None


def test_the_largest_gain_wins_and_a_tie_goes_to_betmgm():
    assert choose_book([_day(BetMGM=5, BetRivers=9), _day(DAY_2, BetMGM=6, BetRivers=9)]) == "BetRivers"
    assert choose_book([_day(BetRivers=8, BetMGM=6), _day(DAY_2, BetRivers=6, BetMGM=8)]) == "BetMGM"


def test_a_candidate_refused_on_either_day_cannot_be_chosen():
    second = DayCoverage(DAY_2, DAY_2 + DAY, 100, 60, {"BetMGM": 0, "BetRivers": 0})
    assert choose_book([_day(Caesars=50), second]) is None


@pytest.mark.parametrize("days", [
    [], [_day()], [_day(), _day()], [_day(), _day(DAY_2), _day(DAY_2 + DAY)],
    [_day(datetime(2027, 1, 10, 23, 50, tzinfo=timezone.utc)), _day(datetime(2027, 1, 11, 0, 10, tzinfo=timezone.utc))],
])
def test_a_choice_needs_exactly_two_windows_that_do_not_overlap(days):
    with pytest.raises(ValueError, match="do not overlap"):
        choose_book(days)


def test_no_choice_when_no_candidate_was_counted_on_both_days():
    with pytest.raises(ValueError, match="inconclusive"):
        choose_book([DayCoverage(DAY_1, DAY_2, 100, 60, {"BetMGM": 9}), DayCoverage(DAY_2, DAY_2 + DAY, 100, 60, {"Caesars": 9})])


def test_identical_lists_mean_the_filter_was_ignored():
    assert filter_ignored({"FanDuel": {1, 2}, "BetMGM": {1, 2}, "Caesars": {1, 2}})
    assert not filter_ignored({"FanDuel": {1, 2}, "BetMGM": {1, 2}, "Caesars": {1}})
    assert not filter_ignored({"FanDuel": {1, 2}})


def test_candidates_are_the_planned_three_in_tie_order():
    assert CANDIDATES == ("BetMGM", "Caesars", "BetRivers")
