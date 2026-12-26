"""Loads the served tennis models once at app startup."""
from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path

from app.core.tennis_logit import INPUTS, LOGIT_VERSION, LogitModel, has_computed_elo, predict
from app.ml.tennis_logit_files import load_logit_model

logger = logging.getLogger(__name__)


class ModelRegistry:
    def __init__(self, models_dir: Path) -> None:
        self._models: dict[str, LogitModel] = {}
        for tour in INPUTS:
            model = load_logit_model(models_dir, tour)
            if model is not None:
                self._models[tour] = model
        logger.info("ModelRegistry loaded: %s", ", ".join(self._models) or "no tennis model")

    @staticmethod
    def serves_tour(tour: str | None) -> bool:
        """Whether a model was fitted for this tour. It learned from ATP and WTA only, so a
        Challenger match is outside anything it has seen."""
        return (tour or "").upper() in INPUTS

    def get_ml_version(self, tour: str | None) -> str | None:
        return LOGIT_VERSION if (tour or "").upper() in self._models else None

    def predict_ml(self, tour: str | None, features: Mapping[str, float | None]) -> float | None:
        """P(p1 wins), or None when the tour has no model or a player has no computed ELO."""
        model = self._models.get((tour or "").upper())
        if model is None or not has_computed_elo(features):
            return None
        return predict(model, features)
