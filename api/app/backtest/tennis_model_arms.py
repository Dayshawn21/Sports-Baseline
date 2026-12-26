"""The arms of the tennis model comparison (75): fit and predict, nothing saved or served.

Every forecast is p1's win probability and becomes its complement when the players swap.
"""
from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from app.core import offset_logistic
from app.core import tennis_model_comparison as rules
from app.core.tennis_market_blend import logit
from app.services.tennis.ensemble import EnsembleInput, hand_set_blend
from train_model import _augment_mirrored, _get_monotone_constraints, _mirror_feature

_MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
_REPRODUCIBLE = {"seed": 75, "deterministic": True, "force_row_wise": True, "num_threads": 1, "verbosity": -1}
# train_model.py's round limit and patience, which v6 was built with.
_RECIPE_MAX_ROUNDS = 1500
_RECIPE_PATIENCE = 100
CENTERED_INPUTS = frozenset({"h2h_p1_win_pct", "h2h_surface_p1_win_pct"})
# Named d_ so mirroring negates it with the other differences.
_OFFSET = "d_market_logit"


def logistic_matrix(frame: pd.DataFrame, inputs: Sequence[str]) -> np.ndarray:
    """Signed inputs with a missing value as no difference, so a swap negates the row."""
    columns = [frame[f] - 0.5 if f in CENTERED_INPUTS else frame[f] for f in inputs]
    return pd.concat(columns, axis=1).astype(float).fillna(0.0).to_numpy()


def _market_logit(frame: pd.DataFrame) -> np.ndarray:
    return frame["market_prob"].map(logit).to_numpy(dtype=float)


def _outcomes(frame: pd.DataFrame) -> np.ndarray:
    return frame["label"].to_numpy(dtype=float)


def _matrix(frame: pd.DataFrame, inputs: Sequence[str]) -> np.ndarray:
    return frame[list(inputs)].to_numpy(dtype=float)


def _mirrored(frame: pd.DataFrame, inputs: Sequence[str]) -> pd.DataFrame:
    names = list(inputs)
    return pd.DataFrame({f: _mirror_feature(f, frame, names) for f in names})


def fit_logistic(frame: pd.DataFrame, inputs: Sequence[str], c: float) -> np.ndarray:
    return offset_logistic.fit(logistic_matrix(frame, inputs), _outcomes(frame), np.zeros(len(frame)), c)


def predict_logistic(beta: np.ndarray, frame: pd.DataFrame, inputs: Sequence[str]) -> np.ndarray:
    return offset_logistic.predict(logistic_matrix(frame, inputs), beta, np.zeros(len(frame)))


def fit_market_logistic(frame: pd.DataFrame, inputs: Sequence[str], c: float) -> np.ndarray:
    return offset_logistic.fit(logistic_matrix(frame, inputs), _outcomes(frame), _market_logit(frame), c)


def predict_market_logistic(beta: np.ndarray, frame: pd.DataFrame, inputs: Sequence[str]) -> np.ndarray:
    return offset_logistic.predict(logistic_matrix(frame, inputs), beta, _market_logit(frame))


def early_stop_split(frame: pd.DataFrame, fit_end: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(training rows, the last 120 days of the fit window)."""
    first_stop_day = pd.Timestamp(fit_end - timedelta(days=rules.A_EARLY_STOP_DAYS - 1))
    stopping = frame["match_date"] >= first_stop_day
    return frame[~stopping], frame[stopping]


def fit_lgbm_recipe(frame: pd.DataFrame, tour: str, inputs: Sequence[str], fit_end: date) -> lgb.Booster:
    """v6's recipe on an earlier window: its stored parameters, mirrored rows, early stopping."""
    names = list(inputs)
    meta = json.loads((_MODELS_DIR / f"lgbm_tennis_v6_{tour.lower()}_meta.json").read_text(encoding="utf-8"))
    params = {**meta["params"], **_REPRODUCIBLE, "monotone_constraints": _get_monotone_constraints(names)}
    train, stop = (_augment_mirrored(part, names) for part in early_stop_split(frame, fit_end))
    fit_set = lgb.Dataset(_matrix(train, names), label=_outcomes(train), feature_name=names)
    stop_set = lgb.Dataset(_matrix(stop, names), label=_outcomes(stop), reference=fit_set)
    return lgb.train(params, fit_set, num_boost_round=_RECIPE_MAX_ROUNDS, valid_sets=[stop_set],
                     callbacks=[lgb.early_stopping(_RECIPE_PATIENCE, verbose=False)])


def predict_lgbm_recipe(model: lgb.Booster, frame: pd.DataFrame, inputs: Sequence[str]) -> np.ndarray:
    straight = model.predict(_matrix(frame, inputs), num_threads=1)
    swapped = model.predict(_matrix(_mirrored(frame, inputs), inputs), num_threads=1)
    return (straight + 1 - swapped) / 2


def fit_market_lgbm(frame: pd.DataFrame, inputs: Sequence[str], leaves: int, rounds: int) -> lgb.Booster:
    """Boosting that starts from the close, so its trees hold only a correction."""
    names = list(inputs)
    rows = _augment_mirrored(frame.assign(**{_OFFSET: _market_logit(frame)}), [*names, _OFFSET])
    params = {
        "objective": "binary", "learning_rate": rules.B_LGBM_LEARNING_RATE, "num_leaves": leaves,
        "min_data_in_leaf": rules.B_LGBM_MIN_LEAF_ROWS, "boost_from_average": False, **_REPRODUCIBLE,
    }
    fit_set = lgb.Dataset(_matrix(rows, names), label=_outcomes(rows), init_score=rows[_OFFSET].to_numpy(dtype=float),
                          feature_name=names)
    return lgb.train(params, fit_set, num_boost_round=rounds)


def predict_market_lgbm(model: lgb.Booster, frame: pd.DataFrame, inputs: Sequence[str], rounds: int) -> np.ndarray:
    offset = _market_logit(frame)

    def correction(rows: pd.DataFrame) -> np.ndarray:
        if rounds == 0:
            return np.zeros(len(rows))
        return model.predict(_matrix(rows, inputs), raw_score=True, num_iteration=rounds, num_threads=1)

    straight = 1 / (1 + np.exp(-(offset + correction(frame))))
    swapped = 1 / (1 + np.exp(-(-offset + correction(_mirrored(frame, inputs)))))
    return (straight + 1 - swapped) / 2


def no_price_blend(tour: str, elo: np.ndarray, model: np.ndarray) -> np.ndarray:
    """What the app shows with no market: its hand-set ELO and model weights."""
    blended = [hand_set_blend(EnsembleInput(tour=tour, elo_prob=float(e), ml_prob=float(m)))
               for e, m in zip(elo, model, strict=True)]
    return np.array([b.p1_win_prob for b in blended if b is not None])
