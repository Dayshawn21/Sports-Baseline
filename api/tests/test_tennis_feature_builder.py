"""Every difference the tennis model reads is player 1 minus player 2.

A flipped sign or a swapped column still yields a plausible number, so each expected
value here is worked out by hand from two players who differ on every stat.
"""
from dataclasses import replace
from datetime import date

import pytest

from app.repositories.matches import Match
from app.repositories.players import Player, PlayerElo, PlayerRollingStats
from app.services.tennis.feature_builder import build_features

MATCH_DATE = date(2026, 9, 25)


def _match(surface: str = "Clay") -> Match:
    return Match(
        id=1, match_key="k", match_date=MATCH_DATE, start_utc=None, tour="ATP", surface=surface,
        tournament="Test Open", round="R32", best_of=3, p1_id=1, p2_id=2, p1_rank=10, p2_rank=20,
        winner_id=None, status="scheduled", sofascore_id=None, livetennis_id=None,
    )


def _player(player_id: int, birth_date: date) -> Player:
    return Player(player_id, f"P{player_id}", f"p{player_id}", "ATP", None, None, birth_date, None, None)


def _stats(player_id: int, **values: float | int | None) -> PlayerRollingStats:
    base: dict[str, float | int | None] = dict.fromkeys(
        ("win_rate", "svc_pts_won", "ret_pts_won", "aces_per_game", "df_per_game", "hold_pct", "break_pct",
         "matches_count"),
    )
    return PlayerRollingStats(
        player_id=player_id, surface=None, stat_period="last_52w", split_type=None, split_value=None,
        **(base | values),
    )


P1_ELO = PlayerElo(1, MATCH_DATE, elo=1850.0, elo_hard=1880.0, elo_clay=1790.0, elo_grass=1755.0)
P2_ELO = PlayerElo(2, MATCH_DATE, elo=1720.0, elo_hard=1700.0, elo_clay=1810.0, elo_grass=1745.0)

P1_YEAR = _stats(
    1, win_rate=0.64, svc_pts_won=0.66, ret_pts_won=0.39, aces_per_game=0.70, df_per_game=0.25, hold_pct=0.84,
    break_pct=0.27, first_in_pct=0.62, first_won_pct=0.75, second_won_pct=0.53, dominance_ratio=1.20,
    matches_count=40,
)
P2_YEAR = _stats(
    2, win_rate=0.53, svc_pts_won=0.62, ret_pts_won=0.42, aces_per_game=0.41, df_per_game=0.18, hold_pct=0.76,
    break_pct=0.32, first_in_pct=0.68, first_won_pct=0.69, second_won_pct=0.51, dominance_ratio=1.05,
    matches_count=35,
)
P1_SURFACE = _stats(
    1, win_rate=0.70, svc_pts_won=0.68, ret_pts_won=0.41, aces_per_game=0.90, df_per_game=0.30, hold_pct=0.88,
    break_pct=0.29, first_won_pct=0.78, second_won_pct=0.55, dominance_ratio=1.32, matches_count=15,
)
P2_SURFACE = _stats(
    2, win_rate=0.50, svc_pts_won=0.61, ret_pts_won=0.36, aces_per_game=0.55, df_per_game=0.17, hold_pct=0.79,
    break_pct=0.22, first_won_pct=0.73, second_won_pct=0.56, dominance_ratio=1.08, matches_count=14,
)
P1_LAST90 = _stats(
    1, svc_pts_won=0.69, ret_pts_won=0.40, hold_pct=0.89, break_pct=0.25, dominance_ratio=1.30, matches_count=12,
)
P2_LAST90 = _stats(
    2, svc_pts_won=0.60, ret_pts_won=0.45, hold_pct=0.75, break_pct=0.33, dominance_ratio=1.00, matches_count=9,
)
P1_TOP20 = _stats(1, win_rate=0.45, svc_pts_won=0.60, ret_pts_won=0.35, dominance_ratio=0.95, matches_count=8)
P2_TOP20 = _stats(2, win_rate=0.30, svc_pts_won=0.57, ret_pts_won=0.37, dominance_ratio=0.88, matches_count=11)
P1_TOP50 = _stats(1, win_rate=0.58, dominance_ratio=1.10, matches_count=17)
P2_TOP50 = _stats(2, win_rate=0.41, dominance_ratio=0.97, matches_count=21)

P1_HISTORY = {
    "rest_days": 2.0, "experience": 210.0, "matches_10d": 4.0, "matches_30d": 9.0, "streak": 3.0,
    "last_surface": "Clay",
}
P2_HISTORY = {
    "rest_days": 6.0, "experience": 150.0, "matches_10d": 1.0, "matches_30d": 5.0, "streak": -2.0,
    "last_surface": "Clay",
}


def _build(**overrides) -> tuple[dict, list[str]]:
    inputs = dict(
        match=_match(), p1=_player(1, date(2000, 9, 25)), p2=_player(2, date(1996, 9, 25)),
        p1_elo=P1_ELO, p2_elo=P2_ELO, p1_stats=P1_YEAR, p2_stats=P2_YEAR,
        p1_surf_stats=P1_SURFACE, p2_surf_stats=P2_SURFACE,
        h2h_p1_wins=3, h2h_p2_wins=1, h2h_surf_p1_wins=1, h2h_surf_p2_wins=2,
        p1_last90_stats=P1_LAST90, p2_last90_stats=P2_LAST90,
        p1_top20_stats=P1_TOP20, p2_top20_stats=P2_TOP20, p1_top50_stats=P1_TOP50, p2_top50_stats=P2_TOP50,
        p1_odds_american=-150, p2_odds_american=130, p1_history=P1_HISTORY, p2_history=P2_HISTORY,
    )
    return build_features(**(inputs | overrides))


def _assert_features(feat: dict, expected: dict[str, float]) -> None:
    assert {name: feat[name] for name in expected} == pytest.approx(expected)


@pytest.mark.parametrize(("surface", "surface_gap"), [("Hard", 180.0), ("Clay", -20.0), ("Grass", 10.0)])
def test_elo_gaps_use_the_overall_rating_and_the_match_surface(surface: str, surface_gap: float) -> None:
    feat, _ = _build(match=_match(surface))

    _assert_features(feat, {"d_elo": 130.0, "d_surface_elo": surface_gap, "has_both_elo": 1.0, "has_surface_elo": 1.0})


@pytest.mark.parametrize(("missing", "known", "flag"), [
    ("p1_elo", "has_p2_elo", "p1_elo_missing"),
    ("p2_elo", "has_p1_elo", "p2_elo_missing"),
])
def test_one_missing_rating_is_flagged_and_gives_no_gap(missing: str, known: str, flag: str) -> None:
    feat, flags = _build(**{missing: None})

    assert flags == [flag]
    assert feat[known] == 1.0
    assert "d_elo" not in feat and "d_surface_elo" not in feat


@pytest.mark.parametrize(("surface", "is_clay", "is_grass"), [("Hard", 0.0, 0.0), ("Clay", 1.0, 0.0), ("Grass", 0.0, 1.0)])
def test_the_match_surface_sets_its_own_flag(surface: str, is_clay: float, is_grass: float) -> None:
    feat, _ = _build(match=_match(surface))

    assert (feat["is_clay"], feat["is_grass"]) == (is_clay, is_grass)


@pytest.mark.parametrize(("best_of", "expected"), [(5, 5.0), (3, 3.0), (None, 3.0)])
def test_an_unknown_match_length_is_best_of_three(best_of: int | None, expected: float) -> None:
    feat, _ = _build(match=replace(_match(), best_of=best_of))

    assert feat["best_of"] == expected


def test_a_younger_first_player_has_a_negative_age_gap() -> None:
    feat, _ = _build()

    assert feat["d_age"] == pytest.approx(-4.0)


def test_history_gaps() -> None:
    feat, _ = _build()

    _assert_features(feat, {
        "d_rest_days": -4.0, "d_experience": 60.0, "d_matches_10d": 3.0, "d_matches_30d": 4.0, "d_streak": 5.0,
        # (4 * 1.5 + 9 * 0.3) - (1 * 1.5 + 5 * 0.3)
        "d_fatigue": 5.7,
    })


@pytest.mark.parametrize(("p1_last", "p2_last", "expected"), [
    ("Hard", "Clay", 1.0), ("Clay", "Hard", -1.0), ("Hard", "Grass", 0.0), ("Clay", "Clay", 0.0), (None, "Hard", -1.0),
])
def test_surface_switch_marks_who_is_changing_surface(p1_last: str | None, p2_last: str, expected: float) -> None:
    feat, _ = _build(p1_history=P1_HISTORY | {"last_surface": p1_last}, p2_history=P2_HISTORY | {"last_surface": p2_last})

    assert feat["d_surf_switch"] == expected


def test_head_to_head_is_the_first_players_share_of_wins() -> None:
    feat, _ = _build()

    _assert_features(feat, {
        "h2h_p1_win_pct": 0.75, "h2h_total_matches": 4.0,
        "h2h_surface_p1_win_pct": 1 / 3, "h2h_surface_matches": 3.0,
    })


def test_year_long_stat_gaps() -> None:
    feat, _ = _build()

    _assert_features(feat, {
        "d_win_rate_last_20": 0.11, "d_svc_pts_w": 0.04, "d_ret_pts_w": -0.03, "d_ace_pg": 0.29,
        "d_bp_save": 0.08, "d_bp_win": -0.05, "d_first_in_pct": -0.06, "d_first_won_pct": 0.06,
        "d_second_won_pct": 0.02, "d_dominance_ratio": 0.15,
    })


def test_surface_stat_gaps() -> None:
    feat, _ = _build()

    _assert_features(feat, {
        "d_win_rate_surface": 0.20,
        "d_last10_hold": 0.09, "d_surf_last10_hold": 0.09,
        "d_last10_break": 0.07, "d_surf_last10_break": 0.07,
        "d_last10_aces_pg": 0.35, "d_surf_last10_aces_pg": 0.35,
        "d_last10_df_pg": 0.13, "d_surf_last10_df_pg": 0.13,
        "d_surf_dominance_ratio": 0.24, "d_surf_first_won_pct": 0.05, "d_surf_second_won_pct": -0.01,
    })


def test_matchup_sets_each_serve_against_the_other_players_return() -> None:
    feat, _ = _build()

    _assert_features(feat, {
        # (0.66 - 0.42) - (0.62 - 0.39)
        "d_matchup_srv_ret": 0.01,
        # (0.68 - 0.36) - (0.61 - 0.41)
        "d_matchup_surf_srv_ret": 0.12,
    })


def test_recent_form_compares_each_players_change_from_their_own_year() -> None:
    feat, _ = _build()

    _assert_features(feat, {
        # Serve: (0.69 - 0.66) - (0.60 - 0.62)
        "d_form_90d_minus_52w_spw": 0.05,
        "d_form_90d_minus_52w_rpw": -0.02,
        "d_form_90d_minus_52w_hold": 0.06,
        "d_form_90d_minus_52w_break": -0.03,
        "d_form_90d_minus_52w_dom": 0.15,
        "p1_last90_matches": 12.0, "p2_last90_matches": 9.0,
    })


def test_gaps_against_ranked_opponents() -> None:
    feat, _ = _build()

    _assert_features(feat, {
        "d_top20_win_rate": 0.15, "d_top20_spw": 0.03, "d_top20_rpw": -0.02, "d_top20_dom": 0.07,
        "p1_top20_matches": 8.0, "p2_top20_matches": 11.0,
        "d_top50_win_rate": 0.17, "d_top50_dom": 0.13, "p1_top50_matches": 17.0, "p2_top50_matches": 21.0,
    })


def test_moneyline_features_remove_the_vig() -> None:
    feat, _ = _build()

    # -150 implies 0.6 and +130 implies 1 / 2.3, which sum to 2.38 / 2.3.
    _assert_features(feat, {
        "has_moneyline": 1.0,
        "market_ml_p1_implied": 0.6, "market_ml_p2_implied": 1 / 2.3, "market_ml_overround": 0.08 / 2.3,
        "market_ml_p1_no_vig": 1.38 / 2.38, "market_ml_p2_no_vig": 1.0 / 2.38, "d_market_ml_no_vig": 0.38 / 2.38,
    })


def test_complete_inputs_raise_no_flags() -> None:
    assert _build()[1] == []


@pytest.mark.parametrize(("overrides", "flag"), [
    ({"p1_odds_american": -120, "p2_odds_american": -120}, "high_overround"),
    ({"odds_stale": True}, "stale_odds"),
    ({"p2_odds_american": None}, "market_missing"),
    ({"p2_surf_stats": None}, "ml_features_partial"),
    ({"p2_last90_stats": None}, "ctx_last90_missing"),
    ({"p2_top20_stats": None}, "ctx_top20_missing"),
    ({"p2_top50_stats": None}, "ctx_top50_missing"),
])
def test_each_gap_in_the_inputs_raises_its_own_flag(overrides: dict[str, object], flag: str) -> None:
    assert _build(**overrides)[1] == [flag]


def test_as_of_date_features_replace_computed_ones_and_unknown_ones_are_dropped() -> None:
    feat, _ = _build(asof={"d_win_rate_surface": -0.4, "d_streak": None})

    assert feat["d_win_rate_surface"] == -0.4
    assert "d_streak" not in feat
