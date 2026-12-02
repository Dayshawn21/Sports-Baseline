from datetime import date

from app.core.soccer_records import SoccerRecord, SoccerResult, team_records

SLATE = date(2026, 11, 29)


def _result(home_score: int | None, away_score: int | None, **overrides: object) -> SoccerResult:
    fields: dict[str, object] = {
        "season": 2026, "competition": "eng.1", "game_type": "REG", "game_date": date(2026, 11, 22),
        "status": "final", "home_team": "359", "away_team": "363",
        "home_score": home_score, "away_score": away_score, **overrides,
    }
    return SoccerResult(**fields)  # type: ignore[arg-type]


def test_wins_draws_and_losses_from_the_ninety_minute_score() -> None:
    results = [_result(2, 0), _result(1, 1), _result(0, 3), _result(2, 1, home_team="363", away_team="359")]
    assert team_records(results, 2026, "eng.1", SLATE) == {
        "359": SoccerRecord(wins=1, draws=1, losses=2),
        "363": SoccerRecord(wins=2, draws=1, losses=1),
    }


def test_another_competition_does_not_count() -> None:
    promoted = _result(3, 0, competition="eng.2")
    assert team_records([promoted, _result(0, 0)], 2026, "eng.1", SLATE) == {
        "359": SoccerRecord(0, 1, 0), "363": SoccerRecord(0, 1, 0),
    }


def test_other_seasons_unfinished_and_later_matches_are_left_out() -> None:
    results = [
        _result(1, 0, season=2025), _result(None, None, status="scheduled"), _result(1, 0, status="postponed"),
        _result(1, 0, game_date=SLATE), _result(1, 0, game_date=date(2026, 12, 2)),
        _result(1, 0, game_type="PST"), _result(None, 1),
    ]
    assert team_records(results, 2026, "eng.1", SLATE) == {}


def test_a_team_with_no_match_is_absent_and_reads_as_zero() -> None:
    assert team_records([_result(1, 0)], 2026, "eng.1", SLATE).get("999", SoccerRecord()) == SoccerRecord(0, 0, 0)
