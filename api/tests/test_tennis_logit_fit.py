"""Fitting and writing the served no-price model files, on synthetic matches (76a)."""
from __future__ import annotations

import hashlib
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.backtest import tennis_logit_fit as fitting
from app.backtest import tennis_model_arms as arms
from app.core import tennis_logit as logit
from app.ml.tennis_logit_files import load_logit_model, model_path, write_logit_model

THROUGH = date(2026, 12, 25)


def _export(folder: Path, name: str = "export.csv", per_tour: int = 8000, last: date = date(2026, 12, 28)) -> Path:
    rng = np.random.default_rng(76)
    frames = []
    for i, tour in enumerate(logit.INPUTS):
        columns = {f: rng.random(per_tour) if f in logit.CENTERED_INPUTS else rng.normal(size=per_tour)
                   for f in logit.INPUTS["WTA"]}
        frame = pd.DataFrame(columns)
        span = (last - logit.HISTORY_START).days
        frame["match_date"] = [logit.HISTORY_START + timedelta(days=int(d)) for d in np.linspace(0, span, per_tour)]
        frame["match_id"] = np.arange(per_tour) + i * per_tour
        frame["p1_id"], frame["p2_id"] = frame["match_id"] * 2, frame["match_id"] * 2 + 1
        frame["start_utc"] = pd.to_datetime(frame["match_date"], utc=True)
        frame["tour"] = tour
        frame["label"] = (rng.random(per_tour) < 1 / (1 + np.exp(-frame["d_elo_computed"]))).astype(float)
        frames.append(frame)
    path = folder / name
    pd.concat(frames).to_csv(path, index=False)
    return path


def test_the_fit_is_75s_recipe_on_every_match_up_to_the_cutoff(tmp_path: Path) -> None:
    path = _export(tmp_path)
    models = fitting.fit_models(path, THROUGH)
    frame = pd.read_csv(path, parse_dates=["match_date"])
    for tour, model in models.items():
        rows = frame[(frame["tour"] == tour) & (frame["match_date"] <= pd.Timestamp(THROUGH))]
        assert model.coefficients == pytest.approx(arms.fit_logistic(rows, logit.INPUTS[tour], 1.0))
        assert (model.rows, model.c, model.fit_through) == (len(rows), 1.0, THROUGH)
        assert model.fit_from == logit.HISTORY_START
        assert model.export_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_a_match_after_the_cutoff_changes_nothing(tmp_path: Path) -> None:
    path = _export(tmp_path)
    before = fitting.fit_models(path, THROUGH)["ATP"].coefficients
    frame = pd.read_csv(path)
    late = frame["match_date"] > THROUGH.isoformat()
    assert late.any()
    frame.loc[late, "label"] = 1 - frame.loc[late, "label"]
    frame.to_csv(path, index=False)
    assert fitting.fit_models(path, THROUGH)["ATP"].coefficients == pytest.approx(before, abs=1e-12)


def test_matches_with_no_computed_elo_are_left_out_as_in_75(tmp_path: Path) -> None:
    path = _export(tmp_path)
    frame = pd.read_csv(path)
    frame.loc[frame["match_id"] < 10, ["d_elo_computed", "d_surface_elo_computed"]] = np.nan
    frame.to_csv(path, index=False)
    full = (pd.to_datetime(frame[frame["tour"] == "ATP"]["match_date"]) <= pd.Timestamp(THROUGH)).sum()
    assert fitting.fit_models(path, THROUGH)["ATP"].rows == full - 10


def test_a_fit_too_thin_to_serve_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="minimum"):
        fitting.fit_models(_export(tmp_path, per_tour=600), THROUGH)


def test_written_files_load_back_and_repeat_exactly(tmp_path: Path) -> None:
    path = _export(tmp_path)
    written = []
    for _ in range(2):
        for tour, model in fitting.fit_models(path, THROUGH).items():
            write_logit_model(tmp_path, model)
            assert load_logit_model(tmp_path, tour) == model
        written.append([model_path(tmp_path, tour).read_bytes() for tour in logit.INPUTS])
    assert written[0] == written[1] and b"\r" not in written[0][0]


def test_the_report_flags_a_sign_change_and_no_score(tmp_path: Path) -> None:
    path = _export(tmp_path)
    models = fitting.fit_models(path, THROUGH)
    old = fitting.fit_models(path, date(2025, 12, 31))
    turned = {t: logit.LogitModel(**{**vars(m), "coefficients": (-m.coefficients[0], *m.coefficients[1:])})
              for t, m in old.items()}
    text = fitting.comparison_report(models, turned, path)
    line = next(x for x in text.splitlines() if "d_elo_computed" in x)
    assert "SIGN CHANGED" in line and "log loss" not in text.lower()
    assert "probability moved" in text
