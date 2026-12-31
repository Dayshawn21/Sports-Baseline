"""Point-in-time inputs and outcome-free counts for the tennis model comparison (75)."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from app.backtest import tennis_model_comparison as comparison
from app.backtest.tennis_closing_lines import build_cases
from app.core.tennis_logit import signed_matrix
from app.core.valuebetennis import VbtMatch
from app.ml.asof_features import HistoryIndex
from app.ml.elo_history import EloIndex
from app.repositories.predictions import GradedPrediction
from train_model import _mirror_feature

START = date(2022, 3, 1)
TARGET_DAY = START + timedelta(days=40)


def _match(match_id: int, p1: int, p2: int, winner: int, day: date, *, category: str = "Main tour",
           close: tuple[float, float] | None = (1.8, 2.1), surface: str = "clay") -> VbtMatch:
    return VbtMatch(
        match_id=match_id, tour="ATP", category=category, round_code=5, match_date=day, season=day.year,
        tournament="Test Open", surface=surface, best_of=3, p1_id=p1, p2_id=p2, winner_id=winner,
        score="6-4 6-4", completed=True, truncated=False, p1_open=None, p2_open=None,
        p1_close=close[0] if close else None, p2_close=close[1] if close else None,
    )


def _history() -> list[VbtMatch]:
    """1 wins every match, 2 wins half, and they meet twice, on two surfaces."""
    rows = []
    for g in range(12):
        day = START + timedelta(days=3 * g)
        rows.append(_match(100 + g, 1, 1000 + g, 1, day, close=None))
        rows.append(_match(200 + g, 2, 2000 + g, 2 if g % 2 else 2000 + g, day, close=None))
    rows.append(_match(300, 1, 2, 1, START + timedelta(days=5), close=None))
    rows.append(_match(301, 2, 1, 2, START + timedelta(days=8), close=None, surface="hard"))
    return rows


def _row(matches: list[VbtMatch], match_id: int) -> pd.Series:
    frame, _ = comparison.market_rows(matches)
    found = frame[frame["match_id"] == match_id]
    assert len(found) == 1
    return found.iloc[0]


def _flip(match: VbtMatch) -> VbtMatch:
    return replace(match, winner_id=match.p2_id if match.winner_id == match.p1_id else match.p1_id)


def test_own_and_same_day_results_never_reach_the_inputs() -> None:
    target = _match(1, 1, 2, 1, TARGET_DAY)
    same_day = [_match(2, 1, 3, 1, TARGET_DAY), _match(3, 2, 4, 4, TARGET_DAY)]
    later = _match(4, 1, 2, 2, TARGET_DAY + timedelta(days=1))
    known = [*comparison.B_INPUTS, "market_prob", "elo_prob"]
    base = _row([*_history(), target, *same_day, later], 1)
    changed = _row([*_history(), *map(_flip, [target, *same_day, later])], 1)
    pd.testing.assert_series_equal(base[known], changed[known])
    assert base["label"] != changed["label"]


def test_an_earlier_result_does_reach_the_inputs() -> None:
    history = _history()
    target = _match(1, 1, 2, 1, TARGET_DAY)
    base = _row([*history, target], 1)
    changed = _row([*map(_flip, history), target], 1)
    assert base["d_elo_computed"] != changed["d_elo_computed"]
    assert base["h2h_p1_win_pct"] == 0.5 and base["h2h_surface_p1_win_pct"] == 1.0


def test_swapping_the_players_mirrors_every_input() -> None:
    rows = [(m.match_date, m.p1_id, m.p2_id, m.winner_id, m.surface) for m in _history()]
    history, elo = HistoryIndex(rows), EloIndex(rows)
    target = _match(1, 1, 2, 1, TARGET_DAY)
    swapped = replace(target, p1_id=2, p2_id=1)
    straight = pd.DataFrame([comparison.match_inputs(history, elo, target, 1, 2)])
    other = pd.DataFrame([comparison.match_inputs(history, elo, swapped, 2, 1)])
    for name in comparison.B_INPUTS:
        expected = _mirror_feature(name, straight, list(comparison.B_INPUTS)).iloc[0]
        assert other[name].iloc[0] == pytest.approx(expected), name
    logistic = signed_matrix(straight, comparison.B_SIGNED_INPUTS)
    assert (logistic != 0).any()
    assert signed_matrix(other, comparison.B_SIGNED_INPUTS) == pytest.approx(-logistic)


def test_logistic_inputs_treat_missing_as_no_difference() -> None:
    frame = pd.DataFrame({"d_rest_days": [None, 2.0], "h2h_p1_win_pct": [None, 0.75]}, dtype=float)
    matrix = signed_matrix(frame, ("d_rest_days", "h2h_p1_win_pct"))
    assert matrix.tolist() == [[0.0, 0.0], [2.0, 0.25]]


def test_signed_inputs_leave_out_context_and_scraped_elo() -> None:
    for tour in ("ATP", "WTA"):
        assert not {"d_elo", "d_surface_elo", "has_p1_elo", "has_p2_elo", "has_both_elo"} & set(comparison.A_INPUTS[tour])
        assert not {"is_clay", "round_ordinal", "best_of", "h2h_total_matches"} & set(comparison.A_SIGNED_INPUTS[tour])
        assert {"d_age", "h2h_p1_win_pct"} <= set(comparison.A_SIGNED_INPUTS[tour])
        assert not [f for f in comparison.A_INPUTS[tour] if "rank" in f]


def test_market_rows_keep_26cs_scored_set_and_count_the_rest() -> None:
    matches = [
        *_history(),
        _match(1, 1, 2, 1, TARGET_DAY),
        _match(2, 1, 2, 1, TARGET_DAY, category="ITF"),
        _match(3, 1, 2, 1, TARGET_DAY, close=None),
        _match(4, 1, 9999, 1, TARGET_DAY),
    ]
    frame, counts = comparison.market_rows(matches)
    assert frame["match_id"].tolist() == [1]
    assert counts[2022, "ATP", "scored"] == 1
    assert counts[2022, "ATP", "category not scored"] == 1
    assert counts[2022, "ATP", "missing ELO"] == 1
    scored = next(c for m, c in zip(matches, build_cases(matches)) if m.match_id == 1)
    assert frame["market_prob"].iloc[0] == scored.market_prob
    assert frame["elo_prob"].iloc[0] == scored.elo_prob


EXPORT = pd.DataFrame({
    "match_id": [1, 2, 3, 4, 5],
    "match_date": ["2024-12-31", "2025-01-01", "2025-12-31", "2026-01-01", "2026-05-01"],
    "start_utc": ["2024-12-31T10:00:00+00:00", "2025-01-01T10:00:00+00:00", "2025-12-31T10:00:00+00:00",
                  None, "2026-05-01T22:00:00+00:00"],
    "tour": ["ATP", "ATP", "WTA", "WTA", "ATP"],
    "p1_id": [1, 7, 3, 5, 1],
    "p2_id": [2, 8, 4, 6, 2],
    "d_elo_computed": [100.0, 0.0, -50.0, None, 400.0],
    "d_surface_elo_computed": [None, 200.0, None, None, 0.0],
    "label": [1.0, 0.0, 1.0, 0.0, 1.0],
})


def _export(folder: Path, frame: pd.DataFrame = EXPORT) -> Path:
    path = folder / "export.csv"
    frame.to_csv(path, index=False)
    return path


def test_no_price_rows_take_surface_elo_first_and_need_a_rating(tmp_path: Path) -> None:
    frame, counts = comparison.no_price_rows(_export(tmp_path))
    assert frame["match_id"].tolist() == [1, 2, 3, 5]
    expected = [1 / (1 + 10 ** (-d / 400)) for d in (100.0, 200.0, -50.0, 0.0)]
    assert frame["elo_prob"].tolist() == pytest.approx(expected)
    assert counts["fit", "ATP", "scored"] == 1
    assert counts["development", "ATP", "scored"] == counts["development", "WTA", "scored"] == 1
    assert counts["verdict", "ATP", "scored"] == 1
    assert counts["verdict", "WTA", "missing ELO"] == 1


def test_an_export_with_a_repeated_match_is_refused(tmp_path: Path) -> None:
    repeated = pd.concat([EXPORT, EXPORT.iloc[[4]].assign(
        match_id=6, match_date="2026-05-02", start_utc="2026-05-02T01:00:00+00:00", p1_id=2, p2_id=1)])
    with pytest.raises(ValueError, match="1 repeated"):
        comparison.no_price_rows(_export(tmp_path, repeated))


def test_count_output_is_the_same_with_every_winner_flipped(tmp_path: Path) -> None:
    matches = [*_history(), _match(1, 1, 2, 1, TARGET_DAY), _match(2, 2, 1, 1, date(2026, 2, 1))]
    flipped_folder = tmp_path / "flipped"
    flipped_folder.mkdir()
    straight = comparison.count_report(
        comparison.no_price_rows(_export(tmp_path))[1], comparison.market_rows(matches)[1])
    flipped = comparison.count_report(
        comparison.no_price_rows(_export(flipped_folder, EXPORT.assign(label=1 - EXPORT["label"])))[1],
        comparison.market_rows([_flip(m) for m in matches])[1])
    assert straight == flipped
    assert "2026" in straight


def test_input_hashes_name_every_file(tmp_path: Path) -> None:
    (tmp_path / "valuebetennis-matchs-2021.csv").write_bytes(b"abc")
    lines = comparison.hash_lines([tmp_path / "valuebetennis-matchs-2021.csv"])
    assert lines == ["  valuebetennis-matchs-2021.csv  ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"]


def _prediction(tour: str, day: datetime, market: float | None, ml: float | None = 0.6) -> GradedPrediction:
    return GradedPrediction(
        match_id=1, tour=tour, start_utc=day, generated_at=day, model_version="v", p1_won=True,
        completed_score=True, elo_prob=0.5, ml_prob=ml, market_prob=market, ensemble_prob=0.5,
        market_book=None, closing_market_prob=None, served_market_prob=market,
    )


def test_unpriced_report_counts_2026_main_tours_only() -> None:
    in_2026, before = datetime(2026, 5, 1, tzinfo=timezone.utc), datetime(2025, 5, 1, tzinfo=timezone.utc)
    rows = [
        _prediction("ATP", in_2026, None), _prediction("ATP", in_2026, 0.4), _prediction("ATP", in_2026, None, ml=None),
        _prediction("WTA", in_2026, 0.4), _prediction("WTA", before, None), _prediction("CHALLENGER", in_2026, None),
    ]
    text = comparison.unpriced_report(rows)
    assert "ATP  settled      3  no price      2  of those with LightGBM      1" in text
    assert "WTA  settled      1  no price      0  of those with LightGBM      0" in text
    assert "CHALLENGER" not in text
    assert text == comparison.unpriced_report([replace(r, p1_won=False) for r in rows])
