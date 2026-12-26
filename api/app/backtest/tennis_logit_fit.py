"""Fit the served no-price logistic model from a frozen training export (76a).

75's recipe unchanged: the same inputs, rows and `C`, on every match through the
cutoff. Prints how the fit differs from 75's, never a score. Files are written only
with --write.

Run from api/: python -m app.backtest.tennis_logit_fit --export CSV --through YYYY-MM-DD
    [--baseline-export CSV] [--write]
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from app.backtest.tennis_model_arms import fit_logistic, predict_logistic
from app.backtest.tennis_model_comparison import SETTINGS_PATH, no_price_rows
from app.core import tennis_model_comparison as rules
from app.core.tennis_logit import INPUTS, MIN_TRAINING_ROWS, LogitModel, signed_matrix
from app.ml.tennis_logit_files import model_path, write_logit_model

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"


def fit_models(export: Path, through: date) -> dict[str, LogitModel]:
    frame, _ = no_price_rows(export)
    frame = frame[frame["match_date"] <= pd.Timestamp(through)]
    digest = hashlib.sha256(export.read_bytes()).hexdigest()
    chosen = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))["A"]["settings"]["logistic_c"]
    models = {}
    for tour, inputs in INPUTS.items():
        rows = frame[frame["tour"] == tour]
        if len(rows) < MIN_TRAINING_ROWS:
            raise ValueError(f"{tour}: {len(rows)} rows, below the {MIN_TRAINING_ROWS} minimum")
        beta = fit_logistic(rows, inputs, chosen[tour])
        models[tour] = LogitModel(tour, inputs, tuple(beta.tolist()), float(chosen[tour]), len(rows),
                                  rows["match_date"].min().date(), through, digest)
    return models


def comparison_report(models: Mapping[str, LogitModel], baseline: Mapping[str, LogitModel], export: Path) -> str:
    frame, _ = no_price_rows(export)
    lines = ["Tennis no-price logistic fit (76a) - no score read out"]
    for tour, new in models.items():
        old = baseline[tour]
        rows = frame[(frame["tour"] == tour) & (frame["match_date"] > pd.Timestamp(old.fit_through))]
        scale = np.sqrt(np.mean(signed_matrix(frame[frame["tour"] == tour], new.inputs) ** 2, axis=0))
        lines += [f"  {tour}  now {new.rows} rows through {new.fit_through}, 75 {old.rows} rows through {old.fit_through}",
                  f"    {'effect of a typical gap, log odds':<34}{'75':>9}{'now':>9}"]
        for name, size, before, after in zip(new.inputs, scale, old.coefficients, new.coefficients, strict=True):
            turned = "  SIGN CHANGED" if before * after < 0 else ""
            lines.append(f"    {name:<34}{before * size:>9.4f}{after * size:>9.4f}{turned}")
        moved = np.abs(predict_logistic(np.array(new.coefficients), rows, new.inputs)
                       - predict_logistic(np.array(old.coefficients), rows, new.inputs))
        lines.append(f"    probability moved on {len(rows)} later matches: mean {moved.mean():.4f}, "
                     f"95% under {np.quantile(moved, 0.95):.4f}, largest {moved.max():.4f}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fit the no-price tennis logistic model (76a)")
    parser.add_argument("--export", type=Path, required=True, help="a train_model.py --export-only CSV")
    parser.add_argument("--through", type=date.fromisoformat, required=True, help="last match date to fit")
    parser.add_argument("--baseline-export", type=Path, help="75's export, to compare with its fit through 2025")
    parser.add_argument("--write", action="store_true", help="write the model files the app loads")
    args = parser.parse_args()
    models = fit_models(args.export, args.through)
    baseline = fit_models(args.baseline_export or args.export, rules.A_FINAL_FIT_END)
    print(comparison_report(models, baseline, args.export))
    for tour, model in models.items():
        if args.write:
            write_logit_model(MODELS_DIR, model)
            print(f"  wrote {model_path(MODELS_DIR, tour).name}")


if __name__ == "__main__":
    main()
