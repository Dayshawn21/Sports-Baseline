"""The no-price logistic model: its inputs, its file format and what gets refused (76a)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.backtest import tennis_model_comparison as comparison
from app.core import tennis_logit as logit
from app.ml.tennis_logit_files import load_logit_model, model_path

FEATURES = {
    "d_elo_computed": 85.0, "d_surface_elo_computed": -20.0, "d_age": 3.5, "d_experience": 40.0,
    "d_rest_days": -2.0, "d_matches_10d": 1.0, "d_matches_30d": 3.0, "d_streak": 2.0,
    "d_win_rate_last_20": 0.15, "d_win_rate_surface": 0.05, "d_win_rate_last_3": 0.33,
    "h2h_p1_win_pct": 0.75, "h2h_surface_p1_win_pct": 1.0,
}


def _record(tour: str = "ATP", **changes: object) -> dict[str, object]:
    inputs = list(logit.INPUTS[tour])
    return {
        "version": logit.LOGIT_VERSION, "tour": tour, "inputs": inputs,
        "coefficients": [0.01 * (i + 1) for i in range(len(inputs))], "c": 1.0, "rows": 16000,
        "fit_from": "2023-01-01", "fit_through": "2026-12-20", "export_sha256": "a" * 64, **changes,
    }


def _write(directory: Path, record: dict[str, object], tour: str = "ATP") -> None:
    model_path(directory, tour).write_text(json.dumps(record), encoding="utf-8")


@pytest.mark.parametrize("tour", ["ATP", "WTA"])
def test_the_served_inputs_are_the_ones_75_scored(tour: str) -> None:
    assert logit.INPUTS[tour] == comparison.A_SIGNED_INPUTS[tour]
    assert not [name for name in logit.INPUTS[tour] if "rank" in name]


@pytest.mark.parametrize("tour", ["ATP", "WTA"])
def test_swapping_the_players_gives_the_complement(tour: str) -> None:
    model = logit.parse_model(_record(tour), tour)
    swapped = {k: 1 - v if k in logit.CENTERED_INPUTS else -v for k, v in FEATURES.items()}
    p = logit.predict(model, FEATURES)
    assert 0.5 < p < 1
    assert logit.predict(model, swapped) == pytest.approx(1 - p, abs=1e-12)


@pytest.mark.parametrize("name", logit.INPUTS["WTA"])
@pytest.mark.parametrize("missing", ["absent", None, math.nan])
def test_a_missing_input_equals_no_difference(name: str, missing: object) -> None:
    model = logit.parse_model(_record("WTA"), "WTA")
    level = {**FEATURES, name: 0.5 if name in logit.CENTERED_INPUTS else 0.0}
    gap = {k: v for k, v in FEATURES.items() if k != name} if missing == "absent" else {**FEATURES, name: missing}
    assert logit.predict(model, gap) == logit.predict(model, level)  # type: ignore[arg-type]


def test_no_inputs_at_all_is_an_even_match() -> None:
    assert logit.predict(logit.parse_model(_record(), "ATP"), {}) == 0.5


def test_one_match_and_a_training_frame_give_the_same_probability() -> None:
    model = logit.parse_model(_record(), "ATP")
    frame = pd.DataFrame([FEATURES, {**FEATURES, "h2h_p1_win_pct": None, "d_age": None}])
    batch = 1 / (1 + np.exp(-logit.signed_matrix(frame, model.inputs) @ np.array(model.coefficients)))
    single = [logit.predict(model, row) for row in (FEATURES, {**FEATURES, "h2h_p1_win_pct": None, "d_age": None})]
    assert batch.tolist() == pytest.approx(single, abs=1e-12)


def test_a_training_frame_without_an_input_column_is_an_error() -> None:
    with pytest.raises(KeyError):
        logit.signed_matrix(pd.DataFrame([{"d_age": 1.0}]), ("d_age", "d_streak"))


ATP = list(logit.INPUTS["ATP"])


@pytest.mark.parametrize("changes", [
    {"inputs": [*ATP[:-1], "d_rank_log"]},
    {"inputs": [*ATP[:-1], ATP[0]]},
    {"inputs": ATP[:-1], "coefficients": [0.1] * (len(ATP) - 1)},
    {"inputs": ATP[::-1]},
    {"coefficients": [0.1] * (len(ATP) - 1)},
    {"coefficients": [math.nan] * len(ATP)},
    {"coefficients": [math.inf] * len(ATP)},
    {"coefficients": ["0.1"] * len(ATP)},
    {"coefficients": [True] * len(ATP)},
    {"rows": logit.MIN_TRAINING_ROWS - 1},
    {"rows": "16000"},
    {"c": 0},
    {"c": math.nan},
    {"tour": "WTA"},
    {"version": "logit-v0"},
    {"export_sha256": "abc"},
    {"fit_through": "soon"},
    {"fit_from": "2027-01-01"},
])
def test_an_unsafe_record_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        logit.parse_model(_record(**changes), "ATP")


@pytest.mark.parametrize("field", sorted(_record()))
def test_a_record_missing_any_field_is_refused(field: str) -> None:
    with pytest.raises(ValueError):
        logit.parse_model({k: v for k, v in _record().items() if k != field}, "ATP")


def test_the_row_floor_itself_is_accepted() -> None:
    assert logit.parse_model(_record(rows=logit.MIN_TRAINING_ROWS), "ATP").rows == logit.MIN_TRAINING_ROWS


def test_a_good_file_loads(tmp_path: Path) -> None:
    _write(tmp_path, _record("WTA"), "WTA")
    model = load_logit_model(tmp_path, "WTA")
    assert model == logit.parse_model(_record("WTA"), "WTA")


@pytest.mark.parametrize("text", [None, "{not json", "[]", json.dumps(_record(rows=10)), json.dumps(_record("WTA"))])
def test_a_missing_or_refused_file_loads_nothing(tmp_path: Path, text: str | None) -> None:
    if text is not None:
        model_path(tmp_path, "ATP").write_text(text, encoding="utf-8")
    assert load_logit_model(tmp_path, "ATP") is None


def test_challenger_has_no_model(tmp_path: Path) -> None:
    assert load_logit_model(tmp_path, "CHALLENGER") is None
