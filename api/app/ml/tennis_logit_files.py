"""Loads and writes the no-price logistic model files (76a)."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from app.core.tennis_logit import INPUTS, LOGIT_VERSION, LogitModel, parse_model

logger = logging.getLogger(__name__)


def model_path(models_dir: Path, tour: str) -> Path:
    return models_dir / f"logit_tennis_v1_{tour.lower()}.json"


def write_logit_model(models_dir: Path, model: LogitModel) -> None:
    record = {
        "version": LOGIT_VERSION, "tour": model.tour, "inputs": model.inputs, "coefficients": model.coefficients,
        "c": model.c, "rows": model.rows, "fit_from": model.fit_from.isoformat(),
        "fit_through": model.fit_through.isoformat(), "export_sha256": model.export_sha256,
    }
    text = json.dumps(record, indent=2) + "\n"
    parse_model(json.loads(text), model.tour)
    model_path(models_dir, model.tour).write_text(text, encoding="utf-8", newline="\n")


def load_logit_model(models_dir: Path, tour: str) -> LogitModel | None:
    """The tour's model, or None with a warning when its file is missing or refused."""
    if tour not in INPUTS:
        return None
    path = model_path(models_dir, tour)
    try:
        return parse_model(json.loads(path.read_text(encoding="utf-8")), tour)
    except (OSError, ValueError) as exc:
        logger.warning("No %s logistic model from %s: %s", tour, path.name, exc)
        return None
