from datetime import datetime, timedelta, timezone

import pytest

from app.core.data_freshness import (
    FEEDS,
    ActivityWindow,
    FeedObservation,
    FeedRule,
    evaluate,
    has_failures,
)

NOW = datetime(2026, 12, 1, 14, 0, tzinfo=timezone.utc)
ODDS = FeedRule(name="nhl odds", sport="nhl", max_age=timedelta(hours=8))
PROPS = FeedRule(name="nba prop lines", sport="nba", max_age=timedelta(hours=18))


BOTH_PLAYING = {"nhl": [NOW], "nba": [NOW]}


def _one(rule, newest, starts=BOTH_PLAYING, now=NOW):
    [result] = evaluate([rule], [FeedObservation(rule.name, newest)], starts, now)
    return result


def _feed(name):
    return next(rule for rule in FEEDS if rule.name == name)


def test_recent_write_is_fresh_with_its_age():
    result = _one(ODDS, NOW - timedelta(hours=2))
    assert result.status == "fresh"
    assert result.age == timedelta(hours=2)


def test_age_equal_to_the_limit_is_still_fresh():
    assert _one(ODDS, NOW - timedelta(hours=8)).status == "fresh"


def test_age_past_the_limit_is_stale():
    assert _one(ODDS, NOW - timedelta(hours=8, seconds=1)).status == "stale"


def test_active_feed_with_no_rows_is_missing():
    result = _one(ODDS, None)
    assert result.status == "missing"
    assert result.age is None


def test_inactive_sport_never_fails_even_when_old_or_empty():
    old = _one(ODDS, NOW - timedelta(days=90), starts={"nba": [NOW]})
    empty = _one(ODDS, None, starts={})
    assert old.status == "inactive"
    assert old.age == timedelta(days=90)
    assert empty.status == "inactive"


@pytest.mark.parametrize(("offset_hours", "status"), [(-73, "inactive"), (-72, "stale"), (72, "stale"), (73, "inactive")])
def test_default_window_is_72_hours_either_side(offset_hours, status):
    starts = {"nhl": [NOW + timedelta(hours=offset_hours)]}
    assert _one(ODDS, NOW - timedelta(days=9), starts).status == status


def test_window_needs_its_minimum_number_of_games():
    rule = FeedRule("props", "nhl", timedelta(hours=8), ActivityWindow(timedelta(hours=24), timedelta(0), min_games=2))
    old = NOW - timedelta(days=2)
    inside, outside, upcoming = NOW - timedelta(hours=24), NOW - timedelta(hours=25), NOW + timedelta(hours=1)
    assert _one(rule, old, {"nhl": [inside, outside, upcoming]}).status == "inactive"
    assert _one(rule, old, {"nhl": [inside, NOW]}).status == "stale"


def _tennis(name, newest, starts, now):
    return _one(_feed(name), newest, {"tennis": starts}, now).status


def test_tennis_season_wind_down_does_not_alert():
    """The 2026-12-20 false alarm: five Challenger finals left and an empty PrizePicks board."""
    def at(day, hour, minute=0):
        return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)

    starts = [at(20, 4, 10), at(20, 10, 10), at(20, 14), at(20, 14, 30), at(20, 16)]
    assert _tennis("tennis prop lines", at(18, 23, 8), starts, at(20, 18, 13)) == "inactive"
    assert _tennis("tennis odds", at(20, 14, 23), starts, at(21, 18)) == "inactive"
    assert _tennis("tennis predictions", at(20, 17, 53), starts, at(22, 14)) == "inactive"


@pytest.mark.parametrize("name", ["tennis prop lines", "tennis odds", "tennis predictions"])
def test_stopped_tennis_feed_still_alerts_in_a_challenger_only_week(name):
    starts = [NOW - timedelta(hours=1, minutes=30 * i) for i in range(20)]
    assert _tennis(name, NOW - timedelta(days=2), starts, NOW) == "stale"


@pytest.mark.parametrize("first_check_hours", range(24))
def test_stopped_match_ingest_alerts_on_daily_checks_alone(first_check_hours):
    """Match starts come from this feed, so an outage also ends them. GitHub may skip both backup checks."""
    last_known_start = NOW + timedelta(hours=1)
    statuses = [
        _tennis("tennis matches", NOW, [last_known_start], NOW + timedelta(hours=first_check_hours + 24 * day))
        for day in range(5)
    ]
    assert "stale" in statuses


def test_results_keep_rule_order():
    results = evaluate(
        [PROPS, ODDS],
        [FeedObservation(ODDS.name, NOW), FeedObservation(PROPS.name, NOW)],
        BOTH_PLAYING,
        NOW,
    )
    assert [r.rule.name for r in results] == ["nba prop lines", "nhl odds"]


def test_rule_without_an_observation_is_an_error():
    with pytest.raises(ValueError, match="nhl odds"):
        evaluate([ODDS], [], {"nhl": [NOW]}, NOW)


def test_naive_datetimes_are_rejected():
    with pytest.raises(ValueError):
        _one(ODDS, datetime(2026, 12, 1, 12, 0))
    with pytest.raises(ValueError):
        evaluate([ODDS], [FeedObservation(ODDS.name, None)], {}, NOW.replace(tzinfo=None))


def test_other_timezones_compare_by_instant():
    plus_two = timezone(timedelta(hours=2))
    newest = datetime(2026, 12, 1, 15, 0, tzinfo=plus_two)
    assert _one(ODDS, newest).age == timedelta(hours=1)


def test_has_failures_only_for_stale_or_missing():
    fresh = _one(ODDS, NOW)
    inactive = _one(ODDS, None, starts={})
    stale = _one(ODDS, NOW - timedelta(days=1))
    missing = _one(ODDS, None)
    assert not has_failures([fresh, inactive])
    assert has_failures([fresh, stale])
    assert has_failures([missing])
    assert not has_failures([])


def test_every_feed_has_exactly_one_query_and_a_unique_name():
    from app.repositories.data_freshness import FEED_QUERIES

    names = [rule.name for rule in FEEDS]
    assert len(names) == len(set(names))
    assert set(names) == set(FEED_QUERIES)
    assert {rule.sport for rule in FEEDS} == {"tennis", "nba", "nhl", "nfl", "soccer"}


def test_soccer_odds_feed_reads_soccer_rows_within_three_missed_runs():
    from app.repositories.data_freshness import FEED_QUERIES

    rule = _feed("soccer odds")
    assert (rule.sport, rule.max_age) == ("soccer", timedelta(hours=20))
    assert "sport_game_odds" in FEED_QUERIES["soccer odds"]
    assert "'soccer'" in FEED_QUERIES["soccer odds"]


def test_format_age():
    from app.ingest.data_freshness import format_age

    assert format_age(None) == "-"
    assert format_age(timedelta(minutes=5)) == "0h 05m"
    assert format_age(timedelta(hours=30)) == "1d 6h"
    assert format_age(timedelta(days=8)) == "8d 0h"
    assert format_age(timedelta(seconds=-30)) == "0h 00m"


def _report_results():
    return evaluate(
        [ODDS, PROPS],
        [FeedObservation(ODDS.name, NOW - timedelta(hours=9)), FeedObservation(PROPS.name, None)],
        {"nhl": [NOW]},
        NOW,
    )


def test_text_report_flags_failing_feeds_in_capitals():
    from app.ingest.data_freshness import format_report

    report = format_report(_report_results(), NOW, markdown=False)
    lines = report.splitlines()
    assert lines[0] == "Data freshness at 2026-12-01 14:00 UTC: 1 stale, 1 inactive"
    assert lines[2].split() == ["Feed", "Status", "Newest", "write", "(UTC)", "Age", "Allowed"]
    assert lines[3].split() == ["nhl", "odds", "STALE", "2026-12-01", "05:00", "9h", "00m", "8h", "00m"]
    assert lines[4].split() == ["nba", "prop", "lines", "inactive", "-", "-", "18h", "00m"]


def test_markdown_report_is_a_table_with_one_row_per_feed():
    from app.ingest.data_freshness import format_report

    lines = format_report(_report_results(), NOW, markdown=True).splitlines()
    assert lines[0] == "### Data freshness at 2026-12-01 14:00 UTC: 1 stale, 1 inactive"
    assert lines[2] == "| Feed | Status | Newest write (UTC) | Age | Allowed |"
    assert lines[3] == "|---|---|---|---|---|"
    assert lines[4] == "| nhl odds | STALE | 2026-12-01 05:00 | 9h 00m | 8h 00m |"
    assert lines[5] == "| nba prop lines | inactive | - | - | 18h 00m |"
