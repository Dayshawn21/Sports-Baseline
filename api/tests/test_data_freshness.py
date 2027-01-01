from datetime import datetime, timedelta, timezone

import pytest

from app.core.data_freshness import (
    FEEDS,
    ActivityWindow,
    FeedObservation,
    FeedRule,
    evaluate,
    has_failures,
    preseason_key,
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


@pytest.mark.parametrize(("check", "status"), [
    (datetime(2027, 1, 7, 0, tzinfo=timezone.utc), "fresh"),
    (datetime(2027, 1, 7, 14, tzinfo=timezone.utc), "stale"),
], ids=["two-runs-missed", "past-three-days"])
def test_challenger_elo_alerts_when_the_daily_ratings_stop(check, status):
    assert _tennis("tennis challenger elo", datetime(2027, 1, 4, tzinfo=timezone.utc), [check], check) == status


def test_challenger_elo_stays_quiet_until_matches_are_near():
    rated = datetime(2026, 12, 28, tzinfo=timezone.utc)
    assert _tennis("tennis challenger elo", rated, [], datetime(2027, 1, 4, 14, tzinfo=timezone.utc)) == "inactive"


def test_the_challenger_elo_query_reads_the_served_mens_ratings():
    from app.repositories.data_freshness import FEED_QUERIES
    from app.repositories.tennis_elo import SOURCE

    query = FEED_QUERIES["tennis challenger elo"]
    assert f"source = '{SOURCE}'" in query and "provider_namespace = 'ATP'" in query


@pytest.mark.parametrize("first_check_hours", range(24))
def test_stopped_match_ingest_alerts_on_daily_checks_alone(first_check_hours):
    """Match starts come from this feed, so an outage also ends them. GitHub may skip both backup checks."""
    last_known_start = NOW + timedelta(hours=1)
    statuses = [
        _tennis("tennis matches", NOW, [last_known_start], NOW + timedelta(hours=first_check_hours + 24 * day))
        for day in range(5)
    ]
    assert "stale" in statuses


def _utc(month, day, hour, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=timezone.utc)


def _odds_status(sport, newest, starts, now):
    return _one(_feed(f"{sport} odds"), newest, {sport: starts}, now).status


# No NHL games were played on 2026-12-23, 24 or 25 Eastern.
NHL_BREAK = [_utc(12, 23, 0), _utc(12, 23, 3), _utc(12, 26, 23), _utc(12, 27, 0)]
NHL_LAST_WRITE_BEFORE_BREAK = _utc(12, 23, 1, 44)


@pytest.mark.parametrize("now", [_utc(12, 24, 19, 52), _utc(12, 24, 22, 42)])
def test_nhl_odds_do_not_alert_during_the_christmas_break(now):
    """The 2026-12-24 false alarm: the odds job had no game in its next two days."""
    assert _odds_status("nhl", NHL_LAST_WRITE_BEFORE_BREAK, NHL_BREAK, now) == "inactive"


# The job reads a rolling window, so the 12-26 23:00 game comes into range at 12-24 23:00.
@pytest.mark.parametrize("hours_in_range", range(28))
def test_nhl_odds_get_their_full_allowed_age_once_games_are_back_in_range(hours_in_range):
    now = _utc(12, 24, 23) + timedelta(hours=hours_in_range)
    assert _odds_status("nhl", NHL_LAST_WRITE_BEFORE_BREAK, NHL_BREAK, now) != "stale"


@pytest.mark.parametrize("last_write", [_utc(12, 22, 10, 45), _utc(12, 25, 1, 47)], ids=["before", "during"])
def test_nhl_odds_outage_around_a_break_alerts_before_the_first_game_back(last_write):
    assert _odds_status("nhl", last_write, NHL_BREAK, _utc(12, 26, 19, 50)) == "stale"


# Eastern evening slates on consecutive nights, checked at the times GitHub really runs the check.
@pytest.mark.parametrize("sport", ["nhl", "nba"])
@pytest.mark.parametrize("check", [_utc(12, 10, 14), _utc(12, 10, 19, 50), _utc(12, 10, 22, 45), _utc(12, 11, 2, 20)])
def test_stopped_odds_feed_alerts_on_ordinary_game_days(sport, check):
    starts = [_utc(12, day, hour) for day in range(8, 14) for hour in (0, 1, 3)]
    assert _odds_status(sport, check - timedelta(hours=41), starts, check) == "stale"


# An example All-Star gap: last tip 02-12 03:30 UTC, first game back 02-20 Eastern at noon (17:00 UTC). The job
# compares dates, so that game comes into range at 00:00 UTC on 02-18.
NBA_BREAK = [_utc(2, 12, 0), _utc(2, 12, 3, 30), _utc(2, 20, 17), _utc(2, 21, 0)]
NBA_LAST_WRITE_BEFORE_BREAK = _utc(2, 12, 2, 40)


@pytest.mark.parametrize("hours_after_last_write", range(41, 178, 4))
def test_nba_odds_do_not_alert_during_a_break_or_their_allowed_age_after_it(hours_after_last_write):
    """From the last write until 40 hours after a game is back in range."""
    now = NBA_LAST_WRITE_BEFORE_BREAK + timedelta(hours=hours_after_last_write)
    assert _odds_status("nba", NBA_LAST_WRITE_BEFORE_BREAK, NBA_BREAK, now) != "stale"


def test_nba_odds_outage_during_a_break_alerts_before_the_first_game_back():
    assert _odds_status("nba", NBA_LAST_WRITE_BEFORE_BREAK, NBA_BREAK, _utc(2, 20, 14)) == "stale"


def test_nba_preseason_games_count_for_the_games_feed_but_not_for_odds():
    """The odds job skips preseason games; the preseason job still loads them."""
    now = _utc(10, 6, 19, 50)
    starts = {preseason_key("nba"): [_utc(10, 7, 0)]}
    old = _utc(6, 15, 2)
    assert _one(_feed("nba odds"), old, starts, now).status == "inactive"
    assert _one(_feed("nba games"), old, starts, now).status == "stale"


def test_nba_odds_outage_alerts_on_opening_night():
    starts = {preseason_key("nba"): [_utc(10, 17, 0)], "nba": [_utc(10, 20, 23, 30)]}
    assert _one(_feed("nba odds"), _utc(6, 15, 2), starts, _utc(10, 20, 14)).status == "stale"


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


def test_every_requested_book_is_watched_in_each_sport():
    from app.config import Settings
    from app.core.bookmakers import stored_book_keys
    from app.services.nfl.odds_source import NflOddsIoSource
    from app.services.nhl.odds_source import NhlOddsSource

    requested = {
        "tennis": stored_book_keys(Settings.model_fields["live_odds_bookmakers"].default),
        "nfl": list(NflOddsIoSource.bookmakers.values()),
        "nhl": list(NhlOddsSource.bookmakers.values()),
    }
    watched = {(rule.sport, rule.name.split()[1]) for rule in FEEDS if rule.name.endswith(" book")}
    assert watched == {(sport, book) for sport, books in requested.items() for book in books}


@pytest.mark.parametrize(("sport", "starts"), [
    ("tennis", [NOW - timedelta(hours=3)] * 12), ("nfl", [NOW + timedelta(hours=50)]), ("nhl", [NOW + timedelta(hours=9)]),
])
def test_one_silent_book_alerts_while_the_sports_odds_stay_fresh(sport, starts):
    games = {sport: starts}
    assert _one(_feed(f"{sport} odds"), NOW - timedelta(hours=1), games).status == "fresh"
    assert _one(_feed(f"{sport} fanduel book"), NOW - timedelta(hours=37), games).status == "stale"
    assert _one(_feed(f"{sport} fanduel book"), NOW - timedelta(hours=36), games).status == "fresh"


def test_a_book_already_known_to_be_lost_is_listed_but_does_not_fail():
    games = {"nfl": [NOW + timedelta(hours=50)]}
    gone = _one(_feed("nfl draftkings book"), NOW - timedelta(days=20), games)
    never = _one(_feed("nfl draftkings book"), None, games)
    assert (gone.status, never.status) == ("known lost", "known lost")
    assert not has_failures([gone, never])
    assert _one(_feed("nfl draftkings book"), NOW, games).status == "fresh"


def test_nfl_books_are_not_judged_once_the_last_game_has_been_played():
    last_game = {"nfl": [NOW - timedelta(hours=40)]}
    assert _one(_feed("nfl fanduel book"), NOW - timedelta(hours=41), last_game).status == "inactive"


# Week 18 of 2026: the last regular-season game kicks off Sunday night, 2027-01-10 Eastern.
NFL_LAST_WEEK = [datetime(2027, 1, day, hour, tzinfo=timezone.utc) for day, hour in ((9, 21), (10, 1), (10, 18), (10, 21))]
NFL_LAST_KICKOFF = datetime(2027, 1, 11, 1, 20, tzinfo=timezone.utc)
NFL_SEASON_END = [*NFL_LAST_WEEK, NFL_LAST_KICKOFF]


@pytest.mark.parametrize("hours_after_kickoff", range(1, 97, 4))
def test_nfl_odds_do_not_alert_after_the_last_regular_season_game(hours_after_kickoff):
    """The odds jobs store no playoff games, so the last write is just before the last kickoff."""
    now = NFL_LAST_KICKOFF + timedelta(hours=hours_after_kickoff)
    assert _odds_status("nfl", NFL_LAST_KICKOFF - timedelta(hours=1), NFL_SEASON_END, now) == "inactive"


def test_nfl_odds_outage_in_the_last_week_alerts_before_the_last_game():
    last_write, check = datetime(2027, 1, 8, 12, tzinfo=timezone.utc), datetime(2027, 1, 9, 14, tzinfo=timezone.utc)
    assert _odds_status("nfl", last_write, NFL_SEASON_END, check) == "stale"


# Thursday night, Sunday and Monday night kickoffs for two ordinary weeks.
NFL_WEEKS = [_utc(12, day + week, hour) for week in (0, 7) for day, hour in ((4, 1), (6, 18), (6, 21), (7, 1), (8, 1))]


@pytest.mark.parametrize("day", range(2, 9))
def test_stopped_nfl_odds_alert_on_every_day_of_an_ordinary_week(day):
    check = _utc(12, day, 14)
    assert _odds_status("nfl", check - timedelta(hours=21), NFL_WEEKS, check) == "stale"


@pytest.mark.parametrize("name", ["nfl odds", "nfl fanduel book"])
@pytest.mark.parametrize("day", [5, 6, 7])
def test_stopped_nfl_odds_alert_in_the_long_gap_before_the_last_week(name, day):
    """Until the league sets Week 18 times, every game is stored for Sunday, over five days after Week 17 ends."""
    starts = [datetime(2027, 1, 5, 1, 15, tzinfo=timezone.utc), datetime(2027, 1, 10, 18, tzinfo=timezone.utc)]
    check = datetime(2027, 1, day, 14, tzinfo=timezone.utc)
    assert _one(_feed(name), check - timedelta(hours=37), {"nfl": starts}, check).status == "stale"


def test_nfl_scores_outage_still_alerts_after_the_last_game():
    """The games feed has work to do once the last game ends, so it keeps the lookback."""
    last_write = NFL_LAST_KICKOFF - timedelta(hours=12)
    check = datetime(2027, 1, 12, 14, tzinfo=timezone.utc)
    assert _one(_feed("nfl games"), last_write, {"nfl": NFL_SEASON_END}, check).status == "stale"


def test_tennis_books_are_not_judged_on_a_thin_slate():
    few = {"tennis": [NOW - timedelta(hours=3)] * 11}
    assert _one(_feed("tennis fanduel book"), NOW - timedelta(days=3), few).status == "inactive"


def test_the_headline_counts_known_lost_books():
    from app.ingest.data_freshness import headline

    lost = _one(_feed("nfl draftkings book"), None, {"nfl": [NOW + timedelta(hours=50)]})
    assert headline([lost], NOW).endswith("UTC: 1 known lost")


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
