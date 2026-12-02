import datetime as dt

import pytest

from app.backtest.soccer_closing_lines import (
    ClosingRow,
    count_report,
    decode_csv,
    file_url,
    join_closing_rows,
    local_path,
    parse_closing_file,
    season_code,
)
from app.core.soccer_records import SoccerResult

HEADER = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,PSH,PSD,PSA,PSCH,PSCD,PSCA\n"
# Arsenal 359, Man United 360, Chelsea 363 in ESPN ids.
ROWS = (
    "E0,05/08/2022,20:00,Arsenal,Man United,2,0,H,2.0,3.5,4.0,1.95,3.6,4.2\n"
    "E0,06/08/2022,12:30,Chelsea,Arsenal,1,1,D,2.5,3.3,3.0,2.4,3.4,3.1\n"
    "E0,07/08/2022,15:00,Man United,Chelsea,0,1,A,2.2,3.4,3.3,,3.5,3.2\n"
    "E0,08/08/2022,15:00,Man United,Atlantis FC,0,1,A,2.2,3.4,3.3,2.1,3.5,3.2\n"
    "E0,09/08/2022,15:00,Chelsea,Man United,3,0,H,2.2,3.4,3.3,1.0,3.5,3.2\n"
)


def _result(home: str, away: str, home_score: int, away_score: int, season: int = 2022) -> SoccerResult:
    return SoccerResult(season, "eng.1", "REG", dt.date(2022, 8, 5), "final", home, away, home_score, away_score)


def test_season_code_and_paths(tmp_path):
    assert season_code(2022) == "2223"
    assert season_code(2009) == "0910"
    assert file_url("eng.1", 2024) == "https://www.football-data.co.uk/mmz4281/2425/E0.csv"
    assert file_url("fra.1", 2023) == "https://www.football-data.co.uk/mmz4281/2324/F1.csv"
    assert local_path(tmp_path, "ger.1", 2022) == tmp_path / "2223" / "D1.csv"


def test_unknown_competition_is_refused():
    with pytest.raises(ValueError):
        file_url("usa.1", 2022)


def test_decode_strips_a_bom_and_falls_back_to_latin1():
    assert decode_csv("﻿Div".encode("utf-8")) == "Div"
    assert decode_csv("Div,Köln".encode("latin-1")) == "Div,Köln"


def test_parse_maps_names_and_keeps_only_full_closing_prices():
    rows, skips = parse_closing_file(HEADER + ROWS, "eng.1", 2022)
    assert [r.home_id for r in rows] == ["359", "363", "360", "363"]
    assert [r.away_id for r in rows] == ["360", "359", "363", "360"]
    assert rows[0].close == (1.95, 3.6, 4.2)
    assert rows[0].home_goals == 2 and rows[0].away_goals == 0
    assert rows[2].close is None
    assert rows[3].close is None
    assert skips["missing_close"] == 1
    assert skips["close_at_or_below_one"] == 1
    assert skips["unmapped_name"] == 1
    assert skips.unmapped == {"Atlantis FC"}


def test_parse_skips_blank_trailing_lines():
    rows, _ = parse_closing_file(HEADER + ROWS + ",,,,,,,,,,,,,\n\n", "eng.1", 2022)
    assert len(rows) == 4


def test_parse_refuses_a_file_without_the_closing_columns():
    with pytest.raises(ValueError):
        parse_closing_file("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\n", "eng.1", 2022)


def test_parse_refuses_a_duplicate_fixture():
    duplicate = HEADER + ROWS.splitlines(keepends=True)[0] * 2
    with pytest.raises(ValueError):
        parse_closing_file(duplicate, "eng.1", 2022)


def test_join_matches_on_competition_season_and_both_teams():
    rows, _ = parse_closing_file(HEADER + ROWS, "eng.1", 2022)
    results = [
        _result("359", "360", 2, 0),
        _result("363", "359", 2, 1),
        _result("360", "363", 0, 1),
        _result("363", "360", 3, 0),
        _result("360", "359", 1, 1),
    ]
    joined = join_closing_rows(rows, results)
    assert len(joined.matched) == 4
    assert joined.unjoined == []
    assert [r.home_team + "-" + r.away_team for r in joined.finals_without_row] == ["360-359"]
    assert joined.score_mismatches == [(rows[1], results[1])]


def test_join_lists_a_closing_row_with_no_stored_final():
    rows, _ = parse_closing_file(HEADER + ROWS, "eng.1", 2022)
    joined = join_closing_rows(rows, [_result("359", "360", 2, 0)])
    assert [(r.home_id, r.away_id) for r in joined.unjoined] == [("363", "359"), ("360", "363"), ("363", "360")]


def test_join_refuses_a_duplicate_stored_final():
    rows, _ = parse_closing_file(HEADER + ROWS, "eng.1", 2022)
    with pytest.raises(ValueError):
        join_closing_rows(rows, [_result("359", "360", 2, 0), _result("359", "360", 2, 0)])


def test_count_report_never_compares_holdout_scores():
    rows, skips = parse_closing_file(HEADER + ROWS, "eng.1", 2024)
    results = [_result("359", "360", 9, 9, season=2024)]
    text = count_report({("eng.1", 2024): (5, rows, skips)}, results, holdout_seasons={2024})
    assert "score mismatches" not in text.split("eng.1 2024", 1)[1]


def test_count_report_compares_development_scores():
    rows, skips = parse_closing_file(HEADER + ROWS, "eng.1", 2022)
    results = [_result("359", "360", 2, 0), _result("363", "359", 2, 1)]
    text = count_report({("eng.1", 2022): (5, rows, skips)}, results, holdout_seasons={2024})
    assert "score mismatches 1" in text
    assert "Atlantis FC" in text


def test_closing_row_has_no_probability_fields():
    assert set(ClosingRow.__dataclass_fields__) == {
        "competition", "season", "match_date", "home_name", "away_name",
        "home_id", "away_id", "home_goals", "away_goals", "close",
    }
