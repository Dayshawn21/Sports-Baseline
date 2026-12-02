from datetime import UTC, date, datetime

import pytest

from app.core.soccer_season import (
    SOCCER_COMPETITIONS,
    current_soccer_season,
    eastern_game_date,
    is_league_match,
    season_months,
    soccer_status,
)


def test_competitions_are_the_five_espn_league_slugs() -> None:
    assert SOCCER_COMPETITIONS == ("eng.1", "esp.1", "ger.1", "ita.1", "fra.1")


@pytest.mark.parametrize(
    ("today", "season"),
    [
        (date(2026, 12, 2), 2026),
        (date(2027, 5, 30), 2026),
        (date(2027, 6, 30), 2026),
        (date(2027, 7, 1), 2027),
    ],
)
def test_current_season_is_the_start_year_rolling_over_on_1_july(today: date, season: int) -> None:
    assert current_soccer_season(today) == season


def test_season_months_run_july_through_june() -> None:
    months = season_months(2021)
    assert len(months) == 12
    assert months[0] == "202107"
    assert months[5] == "202112"
    assert months[6] == "202201"
    assert months[-1] == "202206"


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        (datetime(2026, 11, 28, 15, 0, tzinfo=UTC), date(2026, 11, 28)),
        (datetime(2026, 11, 29, 3, 30, tzinfo=UTC), date(2026, 11, 28)),
        (datetime(2026, 8, 15, 4, 0, tzinfo=UTC), date(2026, 8, 15)),
        (datetime(2026, 8, 15, 3, 59, tzinfo=UTC), date(2026, 8, 14)),
    ],
)
def test_game_date_is_the_us_eastern_date_of_kickoff(start: datetime, expected: date) -> None:
    assert eastern_game_date(start) == expected


def test_eastern_game_date_rejects_a_naive_datetime() -> None:
    with pytest.raises(ValueError):
        eastern_game_date(datetime(2026, 11, 28, 15, 0))


def test_full_time_with_both_scores_is_final() -> None:
    assert soccer_status("STATUS_FULL_TIME", True, 2, 1) == "final"


def test_full_time_missing_a_score_is_unknown() -> None:
    assert soccer_status("STATUS_FULL_TIME", True, 2, None) is None


def test_full_time_not_marked_completed_is_unknown() -> None:
    assert soccer_status("STATUS_FULL_TIME", False, 2, 1) is None


def test_scheduled_is_scheduled_even_with_scores() -> None:
    assert soccer_status("STATUS_SCHEDULED", False, 0, 0) == "scheduled"


@pytest.mark.parametrize(
    ("name", "status"),
    [("STATUS_POSTPONED", "postponed"), ("STATUS_CANCELED", "canceled"), ("STATUS_ABANDONED", "abandoned")],
)
def test_postponed_canceled_and_abandoned_map_through(name: str, status: str) -> None:
    assert soccer_status(name, False, None, None) == status


def test_abandoned_is_abandoned_even_with_a_partial_score() -> None:
    assert soccer_status("STATUS_ABANDONED", False, 0, 0) == "abandoned"


@pytest.mark.parametrize("name", ["STATUS_FINAL_AET", "STATUS_FINAL_PEN", "STATUS_SECOND_HALF", ""])
def test_any_other_status_is_unknown_even_when_completed(name: str) -> None:
    assert soccer_status(name, True, 1, 1) is None


@pytest.mark.parametrize(
    ("slug", "expected"),
    [
        ("2025-26-english-premier-league", True),
        ("regular-season", True),
        (None, True),
        ("relegation-playoff", False),
    ],
)
def test_league_match_excludes_play_offs(slug: str | None, expected: bool) -> None:
    assert is_league_match(slug) is expected
