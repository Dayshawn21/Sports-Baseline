"""The logistic model for tennis matches with no price (76a), with 75's inputs and recipe.

Every input flips sign when the players swap and there is no intercept, so the
forecast becomes its complement. Pure math, no I/O.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from app.core import offset_logistic

LOGIT_VERSION = "logit-v1"
# The earliest result behind any fit or score. Reading earlier ones after a backfill
# would change every rating under the same version.
HISTORY_START = date(2023, 1, 1)
# v5 was trained on ~220 ATP / ~270 WTA rows (three weeks of ingest) and scored 0.56
# walk-forward AUC against v4's 0.76, so a fit that thin is never served.
MIN_TRAINING_ROWS = 5000
CENTERED_INPUTS = frozenset({"h2h_p1_win_pct", "h2h_surface_p1_win_pct"})

_ATP_INPUTS = (
    "d_elo_computed", "d_surface_elo_computed", "d_age", "d_experience", "d_rest_days", "d_matches_10d",
    "d_matches_30d", "d_streak", "d_win_rate_last_20", "d_win_rate_surface", "h2h_p1_win_pct",
    "h2h_surface_p1_win_pct",
)
# No ranking: ones stored before late August 2026 already reflect later results (75).
INPUTS: dict[str, tuple[str, ...]] = {"ATP": _ATP_INPUTS, "WTA": (*_ATP_INPUTS, "d_win_rate_last_3")}


@dataclass(frozen=True)
class LogitModel:
    tour: str
    inputs: tuple[str, ...]
    coefficients: tuple[float, ...]
    c: float
    rows: int
    fit_from: date
    fit_through: date
    export_sha256: str


def signed_matrix(columns: Mapping[str, Sequence[float | None]] | pd.DataFrame, inputs: Sequence[str]) -> np.ndarray:
    """One row per match, with a missing value as no difference, so a swap negates the row."""
    signed = [np.asarray(columns[f], dtype=float) - (0.5 if f in CENTERED_INPUTS else 0.0) for f in inputs]
    matrix = np.column_stack(signed)
    return np.where(np.isnan(matrix), 0.0, matrix)


def has_computed_elo(features: Mapping[str, float | None]) -> bool:
    """Whether both players have a computed ELO. 75 fitted and scored only such matches."""
    gaps = (features.get("d_surface_elo_computed"), features.get("d_elo_computed"))
    return any(gap is not None and not math.isnan(gap) for gap in gaps)


def predict(model: LogitModel, features: Mapping[str, float | None]) -> float:
    """P(p1 wins). An input the match lacks counts as missing."""
    x = signed_matrix({f: [features.get(f)] for f in model.inputs}, model.inputs)
    return float(offset_logistic.predict(x, np.array(model.coefficients), np.zeros(1))[0])


def _finite(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def parse_model(record: object, tour: str) -> LogitModel:
    """The model in a stored record, or ValueError when it cannot be shown safe to serve."""
    if not isinstance(record, dict):
        raise ValueError("model record must be an object")
    if record.get("version") != LOGIT_VERSION or record.get("tour") != tour:
        raise ValueError(f"expected {LOGIT_VERSION} for {tour}")
    inputs, coefficients = record.get("inputs"), record.get("coefficients")
    if not isinstance(inputs, list) or tuple(inputs) != INPUTS[tour]:
        raise ValueError("inputs differ from the ones the model was tested with")
    if not isinstance(coefficients, list) or len(coefficients) != len(inputs) or not all(map(_finite, coefficients)):
        raise ValueError("one finite coefficient per input required")
    c, rows, digest = record.get("c"), record.get("rows"), record.get("export_sha256")
    if not _finite(c) or c <= 0:
        raise ValueError("c must be a positive number")
    if not isinstance(rows, int) or isinstance(rows, bool) or rows < MIN_TRAINING_ROWS:
        raise ValueError(f"fit on {rows} rows, below the {MIN_TRAINING_ROWS} minimum")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("export SHA-256 required")
    fit_from = date.fromisoformat(str(record.get("fit_from")))
    fit_through = date.fromisoformat(str(record.get("fit_through")))
    if fit_from > fit_through:
        raise ValueError("fit window ends before it starts")
    return LogitModel(tour, INPUTS[tour], tuple(float(b) for b in coefficients), float(c), rows,
                      fit_from, fit_through, digest)
