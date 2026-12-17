import datetime as dt

import pytest

from app.core.ask_ground_truth import SlateTruth, TruthGame, check_tonight, is_fresh

# 12:40 PM Eastern on Dec 17.
NOW = dt.datetime(2026, 12, 17, 17, 40, tzinfo=dt.UTC)
TODAY = dt.date(2026, 12, 17)
REFRESHED = dt.datetime(2026, 12, 17, 13, 5, tzinfo=dt.UTC)

LAKERS_CELTICS = TruthGame(101, "LAL", "BOS", "Los Angeles Lakers", "Boston Celtics")
BLAZERS_SIXERS = TruthGame(102, "POR", "PHI", "Portland Trail Blazers", "Philadelphia 76ers")
TWO_GAMES = SlateTruth(TODAY, (LAKERS_CELTICS, BLAZERS_SIXERS), REFRESHED)
OFF_NIGHT = SlateTruth(TODAY, (), REFRESHED)


def test_refreshed_earlier_today_eastern_is_fresh():
    assert is_fresh(REFRESHED, NOW)


def test_refreshed_late_last_night_eastern_is_stale():
    # 11:30 PM Eastern on Dec 16 is 04:30 UTC on Dec 17: same UTC day, wrong Eastern day.
    assert not is_fresh(dt.datetime(2026, 12, 17, 4, 30, tzinfo=dt.UTC), NOW)


def test_never_refreshed_is_stale():
    assert not is_fresh(None, NOW)


def test_naive_times_are_refused():
    with pytest.raises(ValueError):
        is_fresh(dt.datetime(2026, 12, 17, 13, 5), NOW)


def test_stale_data_gives_no_verdict():
    stale = SlateTruth(TODAY, (LAKERS_CELTICS,), dt.datetime(2026, 12, 15, 13, 0, tzinfo=dt.UTC))
    result = check_tonight("No NBA games tonight.", stale, NOW)
    assert result.status == "stale"
    assert result.failures == ()


def test_naming_every_game_by_link_passes():
    text = "Tonight: [Lakers @ Celtics](/nba/game/101) and [Blazers @ 76ers](/nba/game/102)."
    assert check_tonight(text, TWO_GAMES, NOW).status == "pass"


def test_naming_every_game_by_team_names_passes():
    text = "The Lakers visit the Celtics, and the Trail Blazers play the 76ers."
    assert check_tonight(text, TWO_GAMES, NOW).status == "pass"


def test_the_original_bug_no_games_on_a_full_slate_fails():
    result = check_tonight("There are no NBA games tonight.", TWO_GAMES, NOW)
    assert result.status == "fail"
    assert any("says no games" in failure for failure in result.failures)
    assert any("Lakers @ Celtics" in failure for failure in result.failures)


def test_a_missing_game_fails_and_is_named():
    result = check_tonight("Tonight: [Lakers @ Celtics](/nba/game/101).", TWO_GAMES, NOW)
    assert result.status == "fail"
    assert result.failures == ("missing game Trail Blazers @ 76ers (102)",)


def test_one_team_alone_does_not_count_as_naming_the_game():
    result = check_tonight("The Lakers play tonight. The Trail Blazers play the 76ers.", TWO_GAMES, NOW)
    assert result.failures == ("missing game Lakers @ Celtics (101)",)


def test_linking_a_game_from_another_day_fails():
    text = "[Lakers @ Celtics](/nba/game/101), [Blazers @ 76ers](/nba/game/102), [Knicks @ Heat](/nba/game/555)."
    result = check_tonight(text, TWO_GAMES, NOW)
    assert result.failures == ("links game 555, which is not on 2026-12-17",)


def test_off_night_says_no_games_and_offers_tomorrow_passes():
    text = "There are no NBA games today. Want me to show tomorrow's games?"
    assert check_tonight(text, OFF_NIGHT, NOW).status == "pass"


def test_off_night_without_the_offer_fails():
    result = check_tonight("There are no NBA games today.", OFF_NIGHT, NOW)
    assert result.failures == ("off night: does not offer the next games",)


def test_off_night_listing_the_next_days_games_as_tonight_fails():
    # The tool skips ahead to the next date with games, so this is the likely wrong answer.
    result = check_tonight("Tonight: [Knicks @ Heat](/nba/game/555).", OFF_NIGHT, NOW)
    assert result.status == "fail"
    assert "off night: does not say there are no games" in result.failures
    assert "links game 555, which is not on 2026-12-17" in result.failures


def test_off_night_lists_next_games_instead_of_asking_fails():
    text = "No NBA games today. Tomorrow: [Knicks @ Heat](/nba/game/555)."
    result = check_tonight(text, OFF_NIGHT, NOW)
    assert result.failures == ("links game 555, which is not on 2026-12-17",)


def test_swapped_opponents_fail_even_though_every_team_appears():
    result = check_tonight("Lakers @ 76ers and Trail Blazers @ Celtics.", TWO_GAMES, NOW)
    assert result.failures == ("missing game Lakers @ Celtics (101)", "missing game Trail Blazers @ 76ers (102)")


def test_swapped_opponents_on_separate_lines_fail():
    result = check_tonight("- Lakers vs. 76ers\n- Trail Blazers vs. Celtics", TWO_GAMES, NOW)
    assert result.status == "fail"


def test_a_link_labeled_with_the_wrong_opponent_fails():
    text = "[Lakers @ 76ers](/nba/game/101) and [Trail Blazers @ Celtics](/nba/game/102)"
    result = check_tonight(text, TWO_GAMES, NOW)
    assert "game 101 is Lakers @ Celtics, but its link names 76ers" in result.failures
    assert "game 102 is Trail Blazers @ 76ers, but its link names Celtics" in result.failures


def test_vs_with_a_period_keeps_the_matchup_together():
    text = "Lakers vs. Celtics at 7:30. Trail Blazers vs. 76ers at 10."
    assert check_tonight(text, TWO_GAMES, NOW).status == "pass"


def test_team_codes_name_a_game():
    assert check_tonight("LAL @ BOS and POR @ PHI tonight.", TWO_GAMES, NOW).status == "pass"


def test_codes_only_count_in_capitals():
    result = check_tonight("lal @ bos, por @ phi", TWO_GAMES, NOW)
    assert result.status == "fail"


def test_off_night_asking_an_unrelated_question_fails():
    result = check_tonight("No NBA games tonight. Would you like player stats?", OFF_NIGHT, NOW)
    assert result.failures == ("off night: does not offer the next games",)


def test_off_night_offering_the_next_slate_passes():
    assert check_tonight("No NBA games today. Want to see the next slate?", OFF_NIGHT, NOW).status == "pass"


@pytest.mark.parametrize("text", [
    "The Lakers and Celtics tip at 7. The Trail Blazers and 76ers play at 10.",
    "Lakers, 15-10, at Celtics, 20-5. Trail Blazers at 76ers.",
    "Celtics host the Lakers and the 76ers host the Trail Blazers.",
    "| Away | Home |\n|---|---|\n| Lakers | Celtics |\n| Trail Blazers | 76ers |",
])
def test_realistic_phrasings_name_both_games(text: str):
    assert check_tonight(text, TWO_GAMES, NOW).status == "pass"


def test_pairs_are_read_in_order_so_a_shifted_list_fails():
    # Lakers and Celtics sit next to each other here, but in two different pairs.
    result = check_tonight("Trail Blazers @ Lakers, Celtics @ 76ers.", TWO_GAMES, NOW)
    assert result.failures == ("missing game Lakers @ Celtics (101)", "missing game Trail Blazers @ 76ers (102)")
