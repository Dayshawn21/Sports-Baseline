from __future__ import annotations

from dataclasses import replace

import pytest

from app.core.prop_projection import compute_stat_avg
from app.core.tennis_prop_evidence import BookLength, EvidenceInput, PropEvidence, build_evidence
from app.repositories.players import PlayerRollingStats

BOOK = BookLength(line=22.5, mean=23.5, priced=True)
HOLDS = {"player_hold", "opponent_hold"}
SERVE = {"match_length", "win_chance", *HOLDS}
ACES = {"ace_rate", "serve_points", "ace_opponent", "ace_court"}
DOUBLE_FAULTS = {"df_rate", "serve_points", "df_opponent", "df_court"}
BREAKS = {"break_conversion", "break_chances", "match_length", "win_chance"}
FANTASY = ACES | DOUBLE_FAULTS | SERVE
ALL_STATS = (
    "aces", "double_faults", "break_points_won", "total_games", "total_games_won", "1st_set_total_games",
    "1st_set_total_games_won", "total_sets", "total_tie_breaks", "fantasy_score",
)
NO_LENGTH_STATS = ("1st_set_total_games", "1st_set_total_games_won", "total_sets", "total_tie_breaks")


def stats(**changes: object) -> PlayerRollingStats:
    base: dict[str, object] = dict(
        player_id=1, surface="Hard", stat_period="last_52w", split_type=None, split_value=None,
        win_rate=0.61, svc_pts_won=0.66, ret_pts_won=0.38, aces_per_game=0.112, df_per_game=0.04,
        hold_pct=0.82, break_pct=0.41, matches_count=23, first_in_pct=0.62, first_won_pct=0.74,
        second_won_pct=0.53, allowed_aces_per_sp=0.06, allowed_df_per_sp=0.042,
        break_points_created_per_return_game=0.55, allowed_break_points_per_service_game=0.45,
    )
    return PlayerRollingStats(**{**base, **changes})  # type: ignore[arg-type]


PLAYER = stats()
OPPONENT = stats(player_id=2, first_won_pct=0.70)


def given(stat: str = "aces", **changes: object) -> EvidenceInput:
    """The input with its projection worked out the way the board does."""
    data = replace(EvidenceInput(
        stat_type=stat, projection=None, stats=PLAYER, opponent_stats=OPPONENT, win_prob=0.58,
        win_prob_source="forecast", surface="Hard", best_of=3, tour="ATP", book=BOOK,
    ), **changes)
    assert data.stats is not None
    return replace(data, projection=compute_stat_avg(
        stat, data.stats, data.opponent_stats, data.win_prob, data.surface,
        data.book.mean if data.book else None, data.best_of, data.tour,
    ))


def evidence(stat: str = "aces", **changes: object) -> PropEvidence:
    return build_evidence(given(stat, **changes))


def value(found: PropEvidence, key: str) -> float:
    [item] = [i for i in found.inputs if i.key == key]
    assert item.value is not None
    return item.value


def text(found: PropEvidence, key: str) -> str:
    [item] = [i for i in found.inputs if i.key == key]
    return item.text


def notes(found: PropEvidence) -> set[str]:
    return {note.key for note in found.notes}


@pytest.mark.parametrize(("stat", "with_book", "without_book"), [
    ("aces", ACES | SERVE, ACES | SERVE),
    ("double_faults", DOUBLE_FAULTS | SERVE, DOUBLE_FAULTS | SERVE),
    ("break_points_won", BREAKS, BREAKS | HOLDS),
    ("total_games", {"match_length", "win_chance"}, SERVE),
    ("total_games_won", SERVE, SERVE),
    ("1st_set_total_games", HOLDS, HOLDS),
    ("1st_set_total_games_won", HOLDS, HOLDS),
    ("total_sets", {"win_chance"}, {"win_chance"}),
    ("total_tie_breaks", {"player_hold", "win_chance"}, {"player_hold", "win_chance"}),
    ("fantasy_score", FANTASY, FANTASY),
])
def test_each_stat_lists_only_the_inputs_its_projection_uses(stat, with_book, without_book):
    for book, expected in ((BOOK, with_book), (None, without_book)):
        keys = [item.key for item in evidence(stat, book=book).inputs]
        assert len(keys) == len(set(keys))
        assert set(keys) == expected


@pytest.mark.parametrize("best_of", [3, 5])
@pytest.mark.parametrize("book", [BOOK, None])
@pytest.mark.parametrize(("stat", "factors"), [
    ("aces", ("ace_rate", "serve_points", "ace_opponent", "ace_court")),
    ("double_faults", ("df_rate", "serve_points", "df_opponent", "df_court")),
    ("break_points_won", ("break_conversion", "break_chances")),
    ("total_games", ("match_length",)),
])
def test_the_listed_values_rebuild_the_projection(stat, factors, book, best_of):
    data = given(stat, book=book, best_of=best_of, surface="Clay")
    found = build_evidence(data)
    product = 1.0
    for key in factors:
        product *= value(found, key)
    assert product == pytest.approx(data.projection)


@pytest.mark.parametrize("stat", ALL_STATS)
def test_a_summary_is_at_most_four_inputs_and_only_products_have_a_formula(stat):
    found = evidence(stat)
    assert 1 <= sum(item.group == "summary" for item in found.inputs) <= 4
    assert (found.formula is not None) == (stat in {"aces", "double_faults", "break_points_won"})


def test_the_formula_shows_the_rounded_factors_in_order():
    data = given()
    found = build_evidence(data)
    points, matchup = value(found, "serve_points"), value(found, "ace_opponent")
    assert found.formula == f"11.2% × {points:.1f} × {matchup:.2f} × 1.00 = about {data.projection:.1f}"


@pytest.mark.parametrize("stat", NO_LENGTH_STATS)
def test_stats_that_ignore_match_length_never_claim_one(stat):
    for book in (BOOK, None):
        found = evidence(stat, book=book)
        assert (found.length_source, found.match_length) == (None, None)
        assert "no_book_total" not in notes(found)


def test_a_book_length_shows_the_line_and_the_average_it_implies():
    found = evidence()
    assert (found.length_source, found.match_length) == ("book", 23.5)
    assert text(found, "match_length") == "23.5 games on average, from the book's 22.5 line"
    even = evidence(book=replace(BOOK, priced=False))
    assert text(even, "match_length").endswith("with its missing prices treated as even")


def test_a_model_length_is_the_number_the_stat_used():
    plain, raised = evidence("total_games", book=None), evidence("aces", book=None)
    assert plain.length_source == raised.length_source == "model"
    assert plain.match_length is not None
    assert raised.match_length == pytest.approx(plain.match_length * 1.09)
    assert "raised by a fixed 9%" in text(raised, "match_length")
    assert "raised" not in text(plain, "match_length")
    assert "no_book_total" in notes(plain) & notes(raised)


@pytest.mark.parametrize(("changes", "expected"), [
    ({}, "aces this opponent allows"),
    ({"allowed_aces_per_sp": None}, "opponent's return points won"),
    ({"allowed_aces_per_sp": 0.2}, "held at its limit"),
    ({"allowed_aces_per_sp": None, "ret_pts_won": None}, "opponent has stats, but not the ones this needs"),
])
def test_the_opponent_adjustment_names_its_source(changes, expected):
    assert expected in text(evidence(opponent_stats=replace(OPPONENT, **changes)), "ace_opponent")


def test_an_opponent_without_the_needed_metrics_is_neutral_not_silent():
    bare = replace(OPPONENT, allowed_aces_per_sp=None, allowed_df_per_sp=None, ret_pts_won=None)
    for stat, key in (("aces", "ace_opponent"), ("double_faults", "df_opponent")):
        found = evidence(stat, opponent_stats=bare)
        assert value(found, key) == 1.0
        assert text(found, key).startswith("1.00×, no adjustment")
        assert "no_opponent_stats" not in notes(found)


def test_a_missing_opponent_uses_baselines_and_says_so():
    found = evidence(opponent_stats=None)
    assert text(found, "ace_opponent") == "1.00×, no adjustment: the opponent has no stats"
    assert text(found, "opponent_hold") == "78%, the default baseline"
    assert "no_opponent_stats" in notes(found)
    assert "no_opponent_stats" not in notes(evidence("total_sets", opponent_stats=None))
    assert "no_opponent_stats" not in notes(evidence("total_games", opponent_stats=None))


def test_each_hold_rate_names_where_it_came_from():
    assert "from serve results" in text(evidence(), "player_hold")
    percentage = replace(PLAYER, second_won_pct=None)
    assert text(evidence(stats=percentage), "player_hold") == "82%, from hold percentage"
    assert text(evidence(stats=replace(percentage, hold_pct=None)), "player_hold") == "78%, the default baseline"


def test_wta_first_set_shows_the_lowered_hold_of_the_weaker_server_only():
    atp, wta = evidence("1st_set_total_games"), evidence("1st_set_total_games", tour="WTA")
    assert value(wta, "opponent_hold") == pytest.approx(value(atp, "opponent_hold") - 0.0522)
    assert "lowered" in text(wta, "opponent_hold")
    assert value(wta, "player_hold") == value(atp, "player_hold")
    assert "lowered" not in text(wta, "player_hold")


def test_break_chances_name_their_source_and_list_a_hold_only_when_it_is_used():
    assert "both players" in text(evidence("break_points_won"), "break_chances")
    no_rates = {"break_points_created_per_return_game": None, "allowed_break_points_per_service_game": None}
    one = evidence("break_points_won", stats=replace(PLAYER, break_points_created_per_return_game=None))
    assert "chances this opponent allows" in text(one, "break_chances")
    other = evidence("break_points_won", opponent_stats=replace(OPPONENT, allowed_break_points_per_service_game=None))
    assert "chances this player creates" in text(other, "break_chances")
    fallback = evidence("break_points_won", stats=replace(PLAYER, **no_rates), opponent_stats=replace(OPPONENT, **no_rates))
    assert "opponent's hold rate" in text(fallback, "break_chances")
    assert {i.key for i in fallback.inputs} == BREAKS | {"opponent_hold"}


def test_an_unknown_court_is_noted_and_gets_no_factor_line():
    for surface in (None, "Moon"):
        found = evidence(surface=surface)
        assert "ace_court" not in {i.key for i in found.inputs}
        assert "unknown_court" in notes(found)
        assert found.formula is not None and found.formula.count("×") == 2
    assert "unknown_court" not in notes(evidence("total_games", surface=None))


def test_the_win_chance_names_its_source():
    assert text(evidence(), "win_chance") == "58%, from the Lineform forecast"
    assert text(evidence(win_prob_source="market"), "win_chance") == "58%, from the betting market"


@pytest.mark.parametrize(("stat", "book", "expected"), [
    ("total_sets", None, "52-week win rate of 61%"),
    ("total_tie_breaks", None, "52-week win rate of 61%"),
    ("fantasy_score", BOOK, "52-week win rate of 61%"),
    ("total_games_won", BOOK, "even match"),
    ("aces", None, "even match"),
    ("aces", BOOK, "default spread"),
])
def test_a_missing_win_chance_says_what_replaced_it(stat, book, expected):
    found = evidence(stat, book=book, win_prob=None, win_prob_source=None)
    assert text(found, "win_chance").startswith("Unavailable")
    assert expected in text(found, "win_chance")


def test_a_missing_fantasy_rate_is_counted_as_zero():
    found = evidence("fantasy_score", stats=replace(PLAYER, aces_per_game=None))
    assert text(found, "ace_rate") == "Unavailable, so counted as zero"


def test_best_of_five_is_noted_only_where_the_set_count_assumes_three():
    for stat in ALL_STATS:
        assumed = stat in {"total_sets", "total_tie_breaks", "fantasy_score"}
        assert ("best_of_five" in notes(evidence(stat, best_of=5))) == assumed
        assert "best_of_five" not in notes(evidence(stat))


def test_no_projection_lists_nothing():
    empty = PropEvidence(None, None, None, (), ())
    assert build_evidence(replace(given(), projection=None)) == empty
    assert build_evidence(replace(given(), stats=None)) == empty


def test_stat_names_are_read_the_way_the_feed_writes_them():
    assert evidence("Total Games Won").inputs == evidence("total_games_won").inputs
    assert evidence("games_won").inputs == evidence("total_games_won").inputs
    assert evidence("break_points_converted").inputs == evidence("break_points_won").inputs


def test_a_doubtful_match_is_the_first_note_and_changes_no_input():
    sure = evidence("aces", book=None)
    doubtful = evidence("aces", book=None, match_doubtful=True)
    assert "doubtful_match" not in notes(sure)
    assert [note.key for note in doubtful.notes] == ["doubtful_match", "no_book_total"]
    assert (doubtful.inputs, doubtful.formula) == (sure.inputs, sure.formula)


LENGTH_STATS = sorted(set(ALL_STATS) - set(NO_LENGTH_STATS))


@pytest.mark.parametrize("stat", LENGTH_STATS)
def test_a_book_total_the_projection_rejects_is_explained_as_the_model(stat):
    low = BookLength(line=17.5, mean=16.99, priced=True)
    rejected, absent = evidence(stat, book=low, stored_total=17.5), evidence(stat, book=None)
    assert (rejected.length_source, rejected.match_length) == ("model", absent.match_length)
    assert (rejected.inputs, rejected.formula) == (absent.inputs, absent.formula)
    assert "unusable_book_total" in notes(rejected) and "no_book_total" not in notes(rejected)
    assert "no_book_total" in notes(absent) and "unusable_book_total" not in notes(absent)


def test_a_mean_exactly_at_the_floor_still_counts_as_the_book():
    found = evidence(book=BookLength(line=19.5, mean=17.0, priced=True), stored_total=19.5)
    assert (found.length_source, found.match_length) == ("book", 17.0)
    assert not {"unusable_book_total", "no_book_total"} & notes(found)


def test_a_stored_line_below_the_floor_is_unusable_not_absent():
    found = evidence(book=None, stored_total=16.5)
    assert "unusable_book_total" in notes(found) and "no_book_total" not in notes(found)
