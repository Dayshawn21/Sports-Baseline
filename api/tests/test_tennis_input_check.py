"""Served and training inputs for the no-price model must be the same numbers (76a)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from app.backtest import tennis_input_check as check
from app.core.tennis_logit import INPUTS
from train_model import ExportRead, build_export

BIRTHS = {1: date(1995, 3, 2), 2: date(2001, 7, 9), 3: date(1999, 1, 5), 4: None}
Played = tuple[int, date, int, int, int, str | None]
PLAYED: list[Played] = [
    (10, date(2026, 1, 5), 1, 2, 1, "Hard"), (11, date(2026, 1, 6), 3, 4, 4, "Hard"),
    (12, date(2026, 1, 20), 2, 1, 2, "Clay"), (13, date(2026, 2, 1), 1, 3, 3, None),
    (14, date(2026, 2, 3), 4, 2, 2, "Clay"), (15, date(2026, 2, 20), 1, 2, 1, "Hard"),
    (16, date(2026, 3, 1), 3, 1, 1, "Grass"),
]


def _start(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 15, tzinfo=timezone.utc)


def _read(played: list[Played], tour: str = "WTA") -> ExportRead:
    columns = ["match_id", "match_date", "start_utc", "tour", "surface", "tournament", "round", "best_of",
               "p1_id", "p2_id", "p1_rank", "p2_rank", "winner_id", "p1_birth_date", "p2_birth_date"]
    matches = pd.DataFrame([
        (i, day, _start(day), tour, surface, "Rome", "R32", 3, a, b, 10, 20, winner, BIRTHS[a], BIRTHS[b])
        for i, day, a, b, winner, surface in played], columns=columns, dtype=object)
    history = pd.DataFrame([
        (day, a, b, winner, surface, i, _start(day), "6-3 6-4", 3) for i, day, a, b, winner, surface in played],
        columns=["match_date", "p1_id", "p2_id", "winner_id", "surface", "id", "start_utc", "score", "best_of"], dtype=object)
    return ExportRead(list(matches.itertuples(index=False, name="Row")), columns,
                      list(history.itertuples(index=False, name="Row")), [])


def _served(played: list[Played]) -> check.ServedRead:
    return check.ServedRead([(day, a, b, winner, surface) for _, day, a, b, winner, surface in played],
                            {row[0] for row in played})


@pytest.mark.parametrize("tour", ["ATP", "WTA"])
def test_the_same_history_gives_the_same_inputs(tour: str) -> None:
    result = check.compare(_read(PLAYED, tour), _served(PLAYED))
    assert result.compared == {tour: len(PLAYED)}
    assert result.differences.empty and result.only_training == result.only_served == set()


def test_a_different_copy_of_a_match_is_reported_by_input() -> None:
    other_winner = [(*row[:4], 2, row[5]) if row[0] == 10 else row for row in PLAYED]
    result = check.compare(_read(PLAYED), _served(other_winner))
    assert set(result.differences["match_id"]) == {12, 13, 14, 15, 16}
    assert "d_streak" in set(result.differences["input"])
    assert set(result.differences["input"]) <= set(INPUTS["WTA"])


def test_a_match_only_one_side_keeps_is_listed() -> None:
    result = check.compare(_read(PLAYED), _served(PLAYED[1:]))
    assert (result.only_training, result.only_served) == ({10}, set())


def test_a_missing_value_and_no_difference_are_the_same_input() -> None:
    # Player 4 has no birth date: training stores nothing and serving fills in zero.
    frame = build_export(_read(PLAYED))
    assert frame.set_index("match_id")["d_age"].isna().loc[11]
    assert check.compare(_read(PLAYED), _served(PLAYED)).differences.empty


def test_the_report_shows_no_result() -> None:
    lines = check.report(check.compare(_read(PLAYED), _served(PLAYED)))
    assert "WTA  7 matches  0 with a different input" in lines
    assert "earliest match 2026-01-05" in lines
    flipped = [(*row[:4], row[3] if row[4] == row[2] else row[2], row[5]) for row in PLAYED]
    assert check.report(check.compare(_read(flipped), _served(flipped))) == lines


def test_a_repeat_a_day_later_is_dropped_before_comparing() -> None:
    copy = (99, PLAYED[0][1] + timedelta(days=1), 1, 2, 1, "Hard")
    read = _read([*PLAYED, copy])
    late = read.history[-1]._replace(start_utc=_start(PLAYED[0][1]) + timedelta(hours=5), score="6-3")
    result = check.compare(read._replace(history=[*read.history[:-1], late]), _served(PLAYED))
    assert result.compared == {"WTA": len(PLAYED)} and result.differences.empty
