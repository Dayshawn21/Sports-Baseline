"""Which tennis matches the served no-price model answers for, and under what name (76a)."""
from __future__ import annotations

import math
import shutil
from pathlib import Path

import pytest

from app.core import tennis_logit as logit
from app.ml.registry import ModelRegistry
from app.ml.tennis_logit_files import load_logit_model, model_path
from app.services.tennis.ensemble import served_version

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
RATED = {"d_elo_computed": 80.0, "d_surface_elo_computed": 40.0, "d_age": -2.0}


@pytest.fixture(scope="module")
def registry() -> ModelRegistry:
    return ModelRegistry(MODELS_DIR)


@pytest.mark.parametrize("tour", ["ATP", "WTA", "wta"])
def test_atp_and_wta_get_the_committed_logistic_model(registry: ModelRegistry, tour: str) -> None:
    model = load_logit_model(MODELS_DIR, tour.upper())
    assert model is not None
    assert registry.predict_ml(tour, RATED) == logit.predict(model, RATED)
    assert registry.get_ml_version(tour) == "logit-v1"


def test_challenger_gets_no_number_and_keeps_its_stored_version(registry: ModelRegistry) -> None:
    assert registry.predict_ml("CHALLENGER", RATED) is None
    assert served_version("ensemble-v5", registry.get_ml_version("CHALLENGER")) == "ensemble-v5+lgbm-none"
    assert served_version("ensemble-v4", registry.get_ml_version("ATP")) == "ensemble-v4+logit-v1"


@pytest.mark.parametrize("gap", [{}, {"d_elo_computed": None, "d_surface_elo_computed": None},
                                 {"d_elo_computed": math.nan}])
def test_no_number_when_a_player_has_no_computed_elo(registry: ModelRegistry, gap: dict[str, float | None]) -> None:
    assert registry.predict_ml("ATP", {"d_age": 3.0, "d_streak": 2.0, **gap}) is None


def test_the_overall_gap_alone_is_enough(registry: ModelRegistry) -> None:
    assert registry.predict_ml("ATP", {"d_elo_computed": 80.0, "d_surface_elo_computed": None}) > 0.5


def test_a_missing_or_refused_file_means_no_number_never_v6(tmp_path: Path) -> None:
    for old in MODELS_DIR.glob("lgbm_tennis_v6_*"):
        shutil.copy(old, tmp_path)
    model_path(tmp_path, "WTA").write_text("{}", encoding="utf-8")
    registry = ModelRegistry(tmp_path)
    for tour in ("ATP", "WTA"):
        assert registry.serves_tour(tour)
        assert registry.predict_ml(tour, RATED) is None
        assert registry.get_ml_version(tour) is None
