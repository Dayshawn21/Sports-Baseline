import csv
import hashlib
from datetime import date
from pathlib import Path

import pytest

from app.core.tennismylife import (
    SERVE_FIELDS, PlayerNameIndex, ServePoints, TmlBoxScore, missing_serve_columns, parse_rows, resolve_name,
)
from app.repositories.players import normalize_name


@pytest.fixture
def rows() -> list[dict[str, str]]:
    # Unaltered rows from https://stats.tennismylife.org/data/{2026,2000}.csv,
    # retrieved 2026-10-20: straight sets, tie-break, RET, W/O, no stats, Carpet.
    path = Path(__file__).parent / "fixtures" / "tennismylife.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_straight_sets_has_exact_player_oriented_counts(rows):
    winner, loser = parse_rows(rows[:1], "ATP")
    assert winner == TmlBoxScore(
        player_name="Sebastian Baez", tour="ATP",
        source_match_key=hashlib.sha256(b"tml-v1|2026-9900|RR|jaume munar").hexdigest(),
        match_date=date(2026, 1, 2), surface="Hard", result="W",
        aces=0, double_faults=2, service_games=10,
        break_points_faced=6, break_points_saved=4,
        break_chances_created=6, break_points_converted=4,
        opponent_name="Jaume Munar", round="RR", tournament="United Cup", score="6-4 6-4",
        serve=ServePoints(71, 46, 27, 15),
    )
    assert loser == TmlBoxScore(
        player_name="Jaume Munar", tour="ATP",
        source_match_key=hashlib.sha256(b"tml-v1|2026-9900|RR|sebastian baez").hexdigest(),
        match_date=date(2026, 1, 2), surface="Hard", result="L",
        aces=7, double_faults=0, service_games=10,
        break_points_faced=6, break_points_saved=2,
        break_chances_created=6, break_points_converted=2,
        opponent_name="Sebastian Baez", round="RR", tournament="United Cup", score="6-4 6-4",
        serve=ServePoints(52, 39, 25, 6),
    )


def test_tiebreak_score_stays_winner_first_on_both_sides(rows):
    winner, loser = parse_rows(rows[1:2], "ATP")
    assert winner.score == loser.score == "6-7(2) 7-6(3) 7-5"
    assert (winner.aces, loser.aces) == (12, 18)
    assert (winner.break_points_converted, loser.break_points_converted) == (1, 0)


def test_retirement_keeps_the_partial_stats_and_score(rows):
    winner, loser = parse_rows(rows[2:3], "ATP")
    assert winner.score == loser.score == "6-3 1-2 RET"
    assert (winner.aces, loser.aces) == (6, 6)
    assert (winner.service_games, loser.service_games) == (6, 6)


def test_walkover_is_skipped_even_if_counts_are_present(rows):
    assert parse_rows(rows[3:4], "ATP") == []
    row = dict(rows[3], w_ace="0", l_ace="0")
    assert parse_rows([row], "ATP") == []


def test_no_stats_is_skipped_per_side_and_zero_counts_are_kept(rows):
    assert parse_rows(rows[4:5], "ATP") == []
    row = dict(rows[4], w_ace="0")
    (winner,) = parse_rows([row], "ATP")
    assert winner.aces == 0
    assert winner.double_faults is None and winner.service_games is None


@pytest.mark.parametrize("surface, expected", [
    ("Hard", "Hard"), ("Clay", "Clay"), ("Grass", "Grass"), ("Carpet", None), ("", None),
])
def test_surface_mapping_and_tour_passthrough(rows, surface, expected):
    row = dict(rows[5], surface=surface)
    winner, loser = parse_rows([row], "WTA")
    assert winner.surface == loser.surface == expected
    assert winner.tour == loser.tour == "WTA"


@pytest.mark.parametrize("bad", [None, "", "NA", "NaN", "inf", "-1", "3.5", "bad"])
def test_bad_numbers_remain_missing_instead_of_zero(rows, bad):
    row = dict(rows[0], w_ace=bad, w_df=bad, w_bpFaced=bad, l_bpSaved=bad)
    winner, loser = parse_rows([row], "ATP")
    assert winner.aces is None and winner.double_faults is None
    assert winner.break_points_faced is None
    assert winner.break_points_converted is None
    assert loser.break_chances_created is None and loser.break_points_converted is None


def test_break_conversion_is_floored_at_zero(rows):
    row = dict(rows[0], l_bpSaved="8", l_bpFaced="6")
    winner, _ = parse_rows([row], "ATP")
    assert winner.break_chances_created == 6
    assert winner.break_points_converted == 0


def test_key_ignores_counts_and_score_and_trims_and_lowercases_opponent(rows):
    before = parse_rows(rows[:1], "ATP")[0]
    row = dict(rows[0], loser_name="  JAUME MUNAR  ", w_ace="12", score="6-3 6-3")
    after = parse_rows([row], "ATP")[0]
    assert before.source_match_key == after.source_match_key


@pytest.mark.parametrize("column", ["tourney_id", "round", "loser_name"])
def test_different_match_identity_changes_the_key(rows, column):
    before = parse_rows(rows[:1], "ATP")[0]
    row = dict(rows[0])
    row[column] += "other"
    assert parse_rows([row], "ATP")[0].source_match_key != before.source_match_key


@pytest.mark.parametrize("column", [
    "tourney_id", "tourney_name", "tourney_date", "surface", "round", "score",
    "winner_name", "loser_name", "w_ace", "w_df", "w_SvGms", "w_bpSaved", "w_bpFaced",
    "l_ace", "l_df", "l_SvGms", "l_bpSaved", "l_bpFaced",
])
def test_missing_required_column_fails_loudly(rows, column):
    row = dict(rows[0])
    del row[column]
    with pytest.raises(ValueError, match=f"Missing TennisMyLife columns: {column}"):
        parse_rows([row], "ATP")


@pytest.mark.parametrize("column, value", [
    ("tourney_date", "20260230"), ("tourney_id", ""), ("round", " "), ("winner_name", ""),
])
def test_bad_date_or_empty_identity_raises_for_the_ingest_to_skip(rows, column, value):
    row = dict(rows[0])
    row[column] = value
    with pytest.raises(ValueError):
        parse_rows([row], "ATP")


@pytest.mark.parametrize("tour, expected", [("ATP", 11), ("WTA", 22), ("atp", 11)])
def test_resolve_name_keeps_same_name_players_on_different_tours(tour: str, expected: int) -> None:
    index = PlayerNameIndex(canonical={("alex smith", "ATP"): 11, ("alex smith", "WTA"): 22}, aliases={})
    assert resolve_name(index, "alex smith", tour) == expected


def test_resolve_name_prefers_the_canonical_name_over_an_alias() -> None:
    index = PlayerNameIndex(canonical={("alex smith", "ATP"): 11}, aliases={"alex smith": 22})
    assert resolve_name(index, "alex smith", "ATP") == 11


@pytest.mark.parametrize("tour", ["ATP", "WTA"])
def test_resolve_name_falls_back_to_the_global_alias_like_resolve_player(tour: str) -> None:
    index = PlayerNameIndex(canonical={("alexander smith", "ATP"): 11}, aliases={"a smith": 11})
    assert resolve_name(index, "a smith", tour) == 11


@pytest.mark.parametrize("name, tour", [("unknown player", "ATP"), ("alex smith", "WTA")])
def test_resolve_name_returns_none_for_a_miss_or_wrong_canonical_tour(name: str, tour: str) -> None:
    index = PlayerNameIndex(canonical={("alex smith", "ATP"): 11}, aliases={})
    assert resolve_name(index, name, tour) is None


@pytest.mark.parametrize("aliases", [{}, {"alex smith": 22}])
def test_an_atp_lookup_finds_a_challenger_labelled_player_before_any_alias(aliases: dict[str, int]) -> None:
    index = PlayerNameIndex(canonical={("alex smith", "CHALLENGER"): 11}, aliases=aliases)
    assert resolve_name(index, "alex smith", "ATP") == 11


@pytest.mark.parametrize("label", ["ATP", "CHALLENGER"])
def test_a_wta_lookup_never_finds_a_men_s_row_by_name(label: str) -> None:
    index = PlayerNameIndex(canonical={("alex smith", label): 11}, aliases={})
    assert resolve_name(index, "alex smith", "WTA") is None


@pytest.mark.parametrize("name", ["  Joao\u00a0Sousa  ", "Jo\u00e3o Sousa"])
def test_resolve_name_accepts_names_normalized_by_the_repository(name: str) -> None:
    index = PlayerNameIndex(canonical={("joao sousa", "ATP"): 11}, aliases={})
    assert resolve_name(index, normalize_name(name), "ATP") == 11


def _serve_row(**serve: str) -> dict[str, str]:
    row = {
        "tourney_id": "2026-1", "tourney_name": "Synthetic Open", "tourney_date": "20260105", "surface": "Hard",
        "round": "R32", "score": "6-4 6-4", "winner_name": "Ana One", "loser_name": "Bea Two",
    }
    for side in "wl":
        row.update({f"{side}_ace": "5", f"{side}_df": "2", f"{side}_SvGms": "10", f"{side}_bpSaved": "1",
                    f"{side}_bpFaced": "2", f"{side}_svpt": "60", f"{side}_1stIn": "40",
                    f"{side}_1stWon": "30", f"{side}_2ndWon": "12"})
    return {**row, **serve}


def test_serve_points_are_read_for_each_side():
    winner, loser = parse_rows([_serve_row(l_svpt="71", l_1stIn="46", l_1stWon="27", l_2ndWon="15")], "WTA")
    assert winner.serve == ServePoints(60, 40, 30, 12)
    assert loser.serve == ServePoints(71, 46, 27, 15)


@pytest.mark.parametrize("serve", [
    {"w_svpt": "", "w_1stIn": "", "w_1stWon": "", "w_2ndWon": ""},
    {"w_1stWon": ""},
    {"w_svpt": "NA"},
    {"w_1stIn": "40.5"},
    {"w_2ndWon": "-1"},
    {"w_svpt": "0", "w_1stIn": "0", "w_1stWon": "0", "w_2ndWon": "0"},
    {"w_1stIn": "61"},
    {"w_1stWon": "41"},
    {"w_2ndWon": "21"},
    # One past what the SMALLINT column holds: storing it would abort the whole load.
    {"w_svpt": "32768"},
    {"w_svpt": "40000", "w_1stIn": "30", "w_1stWon": "20", "w_2ndWon": "10"},
])
def test_unusable_serve_points_stay_empty_and_keep_the_box_score(serve):
    winner, loser = parse_rows([_serve_row(**serve)], "ATP")
    assert winner.serve is None
    assert (winner.aces, winner.double_faults, winner.service_games) == (5, 2, 10)
    assert loser.serve == ServePoints(60, 40, 30, 12)


def test_a_real_zero_beside_recorded_serve_points_is_kept():
    winner, _ = parse_rows([_serve_row(w_svpt="4", w_1stIn="2", w_1stWon="0", w_2ndWon="0")], "ATP")
    assert winner.serve == ServePoints(4, 2, 0, 0)


def test_the_largest_storable_serve_total_is_kept():
    winner, _ = parse_rows([_serve_row(w_svpt="32767")], "ATP")
    assert winner.serve == ServePoints(32767, 40, 30, 12)


def test_serve_points_alone_do_not_create_a_box_score():
    assert len(parse_rows([_serve_row(w_ace="", w_df="", w_SvGms="")], "ATP")) == 1


def test_a_row_without_serve_columns_still_gives_its_box_score():
    row = {key: value for key, value in _serve_row().items() if key.partition("_")[2] not in SERVE_FIELDS}
    assert [(box.aces, box.serve) for box in parse_rows([row], "ATP")] == [(5, None), (5, None)]
    assert missing_serve_columns(row) == [f"{side}_{field}" for side in "lw" for field in sorted(SERVE_FIELDS)]
