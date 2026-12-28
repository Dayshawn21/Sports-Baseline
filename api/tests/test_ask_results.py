import datetime as dt
import json

import pytest

from app.core.ask_results import (
    MAX_GAMES,
    SCORE_PENDING,
    ct_label,
    is_priced_best_bet,
    signal_for,
    trim_nba_gaps,
    trim_nba_slate,
    trim_nfl_slate,
    trim_nhl_picks,
    trim_nhl_slate,
    trim_tennis_picks,
    trim_tennis_slate,
    win_pcts_no_vig,
)

SIZE_BUDGET = 12_000
START = "2026-10-28T00:30:00Z"
NOW = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.UTC)


def _nba_game(game_id: int) -> dict:
    return {
        "game_id": game_id, "start_utc": START, "status": "scheduled", "away_team": "BOS", "home_team": "NYK",
        "away_score": None, "home_score": None, "away_record": {"wins": 2, "losses": 1},
        "home_record": {"wins": 1, "losses": 2}, "prop_line_count": 140,
        "moneyline": {"book": "draftkings", "home_odds": 120, "away_odds": -140, "home_win_probability": 0.43211},
        "spread": {"book": "draftkings", "home_line": 3.5}, "total": {"book": "draftkings", "line": 221.5},
        "line_movement": [{"market": "spread"}],
    }


def _nfl_game(game_id: int, model: bool = True) -> dict:
    return {
        "gameId": game_id, "startUtc": START, "status": "scheduled", "awayTeam": "KC", "homeTeam": "BUF",
        "awayContext": {"wins": 6, "losses": 1}, "homeContext": {"wins": 5, "losses": 2},
        "odds": {"book": "draftkings", "homeMoneyline": -130, "awayMoneyline": 110, "homeSpread": -2.5, "total": 47.5},
        "model": {"homeSpread": -1.04, "total": 45.88, "homeWinProbability": 0.5512} if model else None,
        "lines": [{"lineId": n} for n in range(300)],
    }


def _prediction(match_id: int, start: str = START) -> dict:
    return {
        "match_id": match_id, "start_utc": start, "p1_name": "Iga Swiatek", "p2_name": "Coco Gauff",
        "tour": "WTA", "tour_label": "WTA", "tournament": "Tokyo", "round": "QF", "surface": "hard",
        "p1_win_prob": 0.6123, "p2_win_prob": 0.3877, "p1_odds_american": -160, "p2_odds_american": 135,
        "feature_snapshot": {"x": 1.0},
    }


def _gap(rank: int, market: str = "points") -> dict:
    return {
        "game_id": 10 + rank, "away_team": "BOS", "home_team": "NYK", "start_utc": START, "player_id": rank,
        "player_name": f"Player {rank}", "market": market, "line": 20.5, "projection": 24.04, "gap": 3.54,
        "gap_share": 0.1727,
    }


def _pick(**over) -> dict:
    base = {"pick_type": "prop", "label": "Aces OVER 4.5", "pick": "OVER 4.5", "player_name": "Iga Swiatek",
            "confidence": "LEAN", "odds_american": -110, "ev_pct": 7.0, "kelly_fraction": 0.01,
            "model_prob": 0.56, "reasoning": "Serve form"}
    base.update(over)
    return base


def _match(match_id: int, picks: list[dict]) -> dict:
    return {"match_id": match_id, "p1_name": "Iga Swiatek", "p2_name": "Coco Gauff", "tour": "WTA",
            "tour_label": "WTA", "tournament": "Tokyo", "start_utc": START, "picks": picks}


def _assert_rows(rows: list[dict]) -> None:
    assert rows
    for row in rows:
        assert row["url"].startswith("/")
        assert row["signal"] in {"pick", "reference_only", "none"}
    assert len(json.dumps(rows)) < SIZE_BUDGET


class TestSignalRule:
    @pytest.mark.parametrize("sport", ["nba", "nfl"])
    def test_nba_and_nfl_model_numbers_are_never_picks(self, sport):
        assert signal_for(sport, "pick", priced_best_bet=True) == "reference_only"
        assert signal_for(sport, "model") == "reference_only"

    def test_only_a_priced_tennis_best_bet_is_a_pick(self):
        assert signal_for("tennis", "pick", priced_best_bet=True) == "pick"
        assert signal_for("tennis", "pick", priced_best_bet=False) == "reference_only"
        assert signal_for("tennis", "fact") == "none"

    def test_a_tennis_moneyline_is_never_a_priced_best_bet(self):
        assert not is_priced_best_bet(_pick(pick_type="moneyline", confidence="LOCK", ev_pct=40, kelly_fraction=0.2))

    @pytest.mark.parametrize(
        ("over", "priced"),
        [
            ({}, True),
            ({"ev_pct": 4.9}, False),
            ({"kelly_fraction": -0.01}, False),
            ({"odds_american": None}, False),
            ({"confidence": "STRONG", "ev_pct": 9.9, "kelly_fraction": 0.05}, False),
            ({"confidence": "STRONG", "ev_pct": 10, "kelly_fraction": 0.02}, True),
            ({"confidence": "LOCK", "ev_pct": 15, "kelly_fraction": 0.029}, False),
            ({"confidence": "PASS"}, False),
        ],
    )
    def test_priced_best_bet_matches_the_slate_rule(self, over, priced):
        assert is_priced_best_bet(_pick(**over)) is priced


class TestNhlSignal:
    def test_only_a_pick_the_server_adopted_is_a_pick(self):
        assert signal_for("nhl", "pick", adopted=True) == "pick"
        assert signal_for("nhl", "pick") == "reference_only"
        assert signal_for("nhl", "pick", priced_best_bet=True) == "reference_only"
        assert signal_for("nhl", "model", adopted=True) == "reference_only"
        assert signal_for("nhl", "fact") == "none"

    @pytest.mark.parametrize("sport", ["nba", "nfl", "tennis"])
    def test_adoption_never_makes_another_sport_a_pick(self, sport):
        assert signal_for(sport, "pick", adopted=True) == "reference_only"


def test_times_read_in_central():
    assert ct_label("2026-10-28T00:30:00Z") == "Tue Oct 27, 7:30 PM CT"
    assert ct_label(dt.datetime(2026, 1, 5, 18, 0, tzinfo=dt.UTC)) == "Mon Jan 5, 12:00 PM CT"
    assert ct_label(None) is None


def test_nba_slate_rows_are_facts_with_game_links():
    rows, truncated = trim_nba_slate([_nba_game(1)])
    _assert_rows(rows)
    assert not truncated
    assert rows[0]["url"] == "/nba/game/1" and rows[0]["signal"] == "none"
    assert rows[0]["away_record"] == "2-1"
    assert rows[0]["home_win_pct_no_vig"] == 43 and rows[0]["away_win_pct_no_vig"] == 57
    assert "market_home_win_probability" not in rows[0]


def test_the_denver_case_gives_the_favorite_its_no_vig_percent():
    # Live eval 2026-12-17: the model said Denver -242 was 68%, a number no tool returned.
    # Stored probabilities are de-vigged (GameMarket), so a home side at 0.322 leaves 68% for Denver.
    game = _nba_game(1)
    game["moneyline"] = {"book": "draftkings", "home_odds": 198, "away_odds": -242, "home_win_probability": 0.3217}
    [row], _ = trim_nba_slate([game])
    assert (row["away_win_pct_no_vig"], row["home_win_pct_no_vig"]) == (68, 32)


def test_win_percents_sum_to_100_after_rounding():
    assert win_pcts_no_vig(0.505) == {"home_win_pct_no_vig": 50, "away_win_pct_no_vig": 50}
    assert win_pcts_no_vig(0.125) == {"home_win_pct_no_vig": 12, "away_win_pct_no_vig": 88}


def test_no_moneyline_gives_no_percents():
    assert win_pcts_no_vig(None) == {"home_win_pct_no_vig": None, "away_win_pct_no_vig": None}


def test_nfl_slate_keeps_the_model_muted_and_drops_prop_detail():
    rows, _ = trim_nfl_slate([_nfl_game(5), _nfl_game(6, model=False)])
    _assert_rows(rows)
    assert rows[0]["signal"] == "reference_only" and rows[0]["model_not_a_pick"]["home_spread"] == -1.0
    assert rows[1]["signal"] == "none" and rows[1]["model_not_a_pick"] is None
    assert rows[0]["prop_lines"] == 300 and "lines" not in rows[0]


def test_tennis_slate_sorts_by_start_and_caps_with_a_flag():
    predictions = [_prediction(n, f"2026-10-28T{n % 24:02d}:00:00Z") for n in range(MAX_GAMES + 5)]
    rows, truncated = trim_tennis_slate(predictions, NOW)
    _assert_rows(rows)
    assert truncated and len(rows) == MAX_GAMES
    assert [r["start_utc"] for r in rows] == sorted(r["start_utc"] for r in rows)
    assert all(r["signal"] == "reference_only" for r in rows)
    assert "feature_snapshot" not in rows[0]


def test_nba_gaps_keep_rank_and_stay_reference():
    items = [_gap(1), _gap(2, "assists"), _gap(3), *[_gap(n) for n in range(4, 30)]]
    rows, truncated = trim_nba_gaps(items, 5)
    _assert_rows(rows)
    assert truncated and len(rows) == 5
    assert [r["player"] for r in rows[:3]] == ["Player 1", "Player 2", "Player 3"]
    assert all(r["signal"] == "reference_only" for r in rows)
    assert rows[0]["gap_share_pct"] == 17.3


def test_tennis_picks_follow_the_digest_order_and_label_angles():
    matches = [
        _match(1, [_pick(label="Total Games OVER 21.5", ev_pct=6), _pick(label="Aces OVER 4.5")]),
        _match(2, [_pick(confidence="STRONG", ev_pct=2.0), _pick(label="Aces OVER 6.5")]),
    ]
    rows, truncated = trim_tennis_picks(matches, None, 10, NOW)
    _assert_rows(rows)
    assert not truncated
    assert [(r["game_id"], r["label"]) for r in rows] == [
        (1, "Total Games OVER 21.5"), (2, "Aces OVER 6.5"), (1, "Aces OVER 4.5"), (2, "Aces OVER 4.5"),
    ]
    assert [r["signal"] for r in rows] == ["pick", "pick", "pick", "reference_only"]
    assert rows[3]["kind"] == "angle, not a best bet"


def test_tennis_market_filter_matches_the_label():
    rows, _ = trim_tennis_picks([_match(1, [_pick(label="Total Games OVER 21.5"), _pick()])], "aces", 5, NOW)
    assert [r["label"] for r in rows] == ["Aces OVER 4.5"]


def test_tennis_slate_puts_started_matches_last():
    early, late = _prediction(1, "2026-10-27T09:00:00Z"), _prediction(2, "2026-10-27T18:00:00Z")
    rows, _ = trim_tennis_slate([early, late], NOW)
    assert [(r["game_id"], r["started"]) for r in rows] == [(2, False), (1, True)]


def test_tennis_picks_skip_pass_tier_and_started_matches():
    started = {**_match(1, [_pick()]), "start_utc": "2026-10-27T09:00:00Z"}
    upcoming = _match(2, [_pick(confidence="PASS"), _pick(label="Aces OVER 6.5")])
    rows, _ = trim_tennis_picks([started, upcoming], None, 10, NOW)
    assert [(r["game_id"], r["label"]) for r in rows] == [(2, "Aces OVER 6.5")]


def _nhl_game(game_id: int, **over) -> dict:
    return {
        "game_id": game_id, "start_utc": START, "status": "scheduled", "away_team": "PHI", "home_team": "CHI",
        "away_team_name": "Philadelphia Flyers", "home_team_name": "Chicago Blackhawks",
        "away_score": None, "home_score": None, "end_period": None,
        "away_record": {"wins": 15, "losses": 17, "ot_losses": 7}, "home_record": {"wins": 13, "losses": 21, "ot_losses": 2},
        "prop_line_count": 263,
        "moneyline": {"book": "fanduel", "home_odds": 132, "away_odds": -160, "home_win_probability": 0.4119},
        "spread": {"book": "fanduel", "home_line": 1.5}, "total": {"book": "fanduel", "line": 5.5},
        "context": {"injuries": {"away": [{"player_name": "x" * 500}]}},
    } | over


def _nhl_pick(player_id: int, start: str = START, market: str = "shots_on_goal") -> dict:
    return {
        "provider_prop_id": str(player_id), "side": "over", "probability": 0.8312, "break_even": 0.7576, "margin": 0.0736,
        "game_id": 6, "away_team": "PHI", "home_team": "CHI", "start_utc": start, "player_id": player_id,
        "player_name": f"Player {player_id}", "market": market, "odds_type": "goblin", "line": 1.5,
    }


class TestNhlSlate:
    def test_rows_are_facts_with_overtime_losses_and_the_books_win_percents(self):
        rows, truncated = trim_nhl_slate([_nhl_game(6)], NOW)
        _assert_rows(rows)
        assert not truncated
        assert rows[0]["url"] == "/nhl/game/6" and rows[0]["signal"] == "none"
        assert (rows[0]["away_record"], rows[0]["home_record"]) == ("15-17-7", "13-21-2")
        assert (rows[0]["home_win_pct_no_vig"], rows[0]["away_win_pct_no_vig"]) == (41, 59)
        assert (rows[0]["home_puck_line"], rows[0]["total"]) == (1.5, 5.5)
        assert "context" not in rows[0]

    @pytest.mark.parametrize("period", ["REG", "OT", "SO"])
    def test_a_final_says_how_it_ended(self, period):
        rows, _ = trim_nhl_slate([_nhl_game(6, status="final", away_score=3, home_score=2, end_period=period)], NOW)
        assert (rows[0]["away_score"], rows[0]["home_score"], rows[0]["ended_in"]) == (3, 2, period)

    def test_a_game_with_no_odds_keeps_its_row(self):
        rows, _ = trim_nhl_slate([_nhl_game(6, moneyline=None, spread=None, total=None)], NOW)
        assert rows[0]["matchup"] == "PHI @ CHI"
        assert rows[0]["book"] is None and rows[0]["home_win_pct_no_vig"] is None

    def test_a_full_night_stays_in_budget(self):
        rows, truncated = trim_nhl_slate([_nhl_game(n) for n in range(1, MAX_GAMES + 2)], NOW)
        assert len(rows) == MAX_GAMES and truncated
        _assert_rows(rows)


class TestNhlLateScores:
    BEFORE, AFTER = dt.datetime(2026, 10, 28, 0, 29, tzinfo=dt.UTC), dt.datetime(2026, 10, 28, 0, 30, tzinfo=dt.UTC)

    def test_a_started_game_with_no_score_never_reads_as_scheduled(self):
        assert trim_nhl_slate([_nhl_game(6)], self.BEFORE)[0][0]["status"] == "scheduled"
        assert trim_nhl_slate([_nhl_game(6)], self.AFTER)[0][0]["status"] == SCORE_PENDING

    @pytest.mark.parametrize("status", ["completed", "postponed", "canceled"])
    def test_any_other_status_is_left_alone(self, status):
        assert trim_nhl_slate([_nhl_game(6, status=status)], self.AFTER)[0][0]["status"] == status

    def test_a_game_with_no_start_time_stays_scheduled(self):
        assert trim_nhl_slate([_nhl_game(6, start_utc=None)], self.AFTER)[0][0]["status"] == "scheduled"


class TestNhlPicks:
    def test_a_pick_carries_its_side_probability_and_break_even_and_no_tier_or_odds(self):
        rows, total = trim_nhl_picks([_nhl_pick(1)], None, 5, NOW)
        _assert_rows(rows)
        assert total == 1
        assert rows[0]["signal"] == "pick" and rows[0]["url"] == "/nhl/player/1"
        assert (rows[0]["side"], rows[0]["line"], rows[0]["payout_type"]) == ("over", 1.5, "goblin")
        assert (rows[0]["model_probability"], rows[0]["break_even"], rows[0]["margin"]) == (0.831, 0.758, 0.074)
        assert not {"tier", "odds", "ev_pct"} & set(rows[0])

    def test_a_started_game_has_no_picks(self):
        started = "2026-10-27T11:59:00Z"
        rows, total = trim_nhl_picks([_nhl_pick(1, start=started), _nhl_pick(2)], None, 5, NOW)
        assert [row["player_id"] for row in rows] == [2] and total == 1

    def test_the_server_order_is_kept_and_the_full_count_reported(self):
        rows, total = trim_nhl_picks([_nhl_pick(n) for n in (9, 3, 7)], None, 2, NOW)
        assert [row["player_id"] for row in rows] == [9, 3] and total == 3

    def test_the_market_filter_applies_before_the_limit(self):
        picks = [_nhl_pick(1), _nhl_pick(2, market="points"), _nhl_pick(3, market="points")]
        rows, total = trim_nhl_picks(picks, "points", 1, NOW)
        assert [row["player_id"] for row in rows] == [2] and total == 2
