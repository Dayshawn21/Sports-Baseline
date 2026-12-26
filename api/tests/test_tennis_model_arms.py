"""The five comparison arms and their development runs, on synthetic matches (75)."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.backtest import tennis_model_arms as arms
from app.backtest import tennis_model_comparison as comparison
from app.core import tennis_model_comparison as rules
from train_model import _mirror_feature


def _inputs(rng: np.random.Generator, n: int, names: tuple[str, ...]) -> dict[str, np.ndarray]:
    made = {}
    for name in names:
        if name.startswith("d_"):
            made[name] = rng.normal(scale=80 if "elo" in name else 1.0, size=n)
        elif name.endswith("win_pct"):
            made[name] = rng.random(n)
        else:
            made[name] = rng.integers(0, 2, n).astype(float)
    return made


def _no_price(per_year: int = 420) -> pd.DataFrame:
    rng = np.random.default_rng(75)
    frames = []
    for tour in comparison.TOURS:
        for year in (2023, 2024, 2025, 2026):
            names = comparison.A_INPUTS[tour]
            frame = pd.DataFrame(_inputs(rng, per_year, names))
            frame["match_date"] = pd.to_datetime([date(year, 1, 1) + timedelta(days=int(d)) for d in
                                                  np.linspace(0, 364, per_year)])
            frame["tour"] = tour
            frame["elo_prob"] = 1 / (1 + 10 ** (-frame["d_surface_elo_computed"] / 400))
            frame["label"] = (rng.random(per_year) < frame["elo_prob"]).astype(float)
            frames.append(frame)
    frame = pd.concat(frames, ignore_index=True)
    frame["window"] = frame["match_date"].map(comparison._window)
    return frame


def _market(per_season: int = 500) -> pd.DataFrame:
    rng = np.random.default_rng(76)
    frames = []
    for season in (2022, 2023, 2024, 2025, 2026):
        frame = pd.DataFrame(_inputs(rng, per_season, comparison.B_INPUTS))
        frame["season"] = season
        frame["match_date"] = [date(season, 1, 1) + timedelta(days=int(d)) for d in np.linspace(0, 364, per_season)]
        frame["tour"] = np.where(frame["is_wta"] == 1, "WTA", "ATP")
        frame["market_prob"] = rng.uniform(0.1, 0.9, per_season)
        frame["elo_prob"] = 0.5
        frame["label"] = (rng.random(per_season) < frame["market_prob"]).astype(float)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


@pytest.fixture(scope="module")
def no_price() -> pd.DataFrame:
    return _no_price()


@pytest.fixture(scope="module")
def market() -> pd.DataFrame:
    return _market()


def _mirror(frame: pd.DataFrame, inputs: tuple[str, ...]) -> pd.DataFrame:
    return frame.assign(**{f: _mirror_feature(f, frame, list(inputs)) for f in inputs})


def _flip_2026(frame: pd.DataFrame) -> pd.DataFrame:
    year = pd.to_datetime(frame["match_date"]).dt.year
    return frame.assign(label=frame["label"].where(year != 2026, 1 - frame["label"]))


def test_no_price_development_never_uses_2026(no_price: pd.DataFrame) -> None:
    straight = comparison.develop_no_price(no_price)
    assert straight == comparison.develop_no_price(_flip_2026(no_price))
    assert straight == comparison.develop_no_price(no_price[no_price["window"] != "verdict"])


def test_market_development_never_uses_2026(market: pd.DataFrame) -> None:
    straight = comparison.develop_market(market)
    assert straight == comparison.develop_market(_flip_2026(market))
    assert straight == comparison.develop_market(market[market["season"] != 2026])


def test_development_modes_drop_2026_matches_before_building_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int] = []
    monkeypatch.setattr(comparison, "market_rows", lambda matches: (seen.extend(m.season for m in matches), None))
    matches = [type("M", (), {"season": s})() for s in (2021, 2025, 2026)]
    comparison.development_market_rows(matches)
    assert seen == [2021, 2025]


def test_every_fold_fits_only_on_earlier_matches(market: pd.DataFrame) -> None:
    for fold in rules.B_FOLDS:
        fit, predict = comparison.fold_rows(market, fold)
        assert len(fit) and len(predict)
        assert fit["match_date"].max() < predict["match_date"].min()
        assert set(predict["season"]) == {fold.predict}


def test_market_lightgbm_with_no_rounds_is_the_close(market: pd.DataFrame) -> None:
    fit, predict = comparison.fold_rows(market, rules.B_FOLDS[0])
    model = arms.fit_market_lgbm(fit, comparison.B_INPUTS, leaves=4, rounds=25)
    p = arms.predict_market_lgbm(model, predict, comparison.B_INPUTS, rounds=0)
    assert p == pytest.approx(predict["market_prob"].to_numpy(), abs=1e-12)


def test_fewer_rounds_from_one_fit_equal_a_shorter_fit(market: pd.DataFrame) -> None:
    fit, predict = comparison.fold_rows(market, rules.B_FOLDS[0])
    long = arms.fit_market_lgbm(fit, comparison.B_INPUTS, leaves=4, rounds=60)
    short = arms.fit_market_lgbm(fit, comparison.B_INPUTS, leaves=4, rounds=25)
    assert arms.predict_market_lgbm(long, predict, comparison.B_INPUTS, 25) == pytest.approx(
        arms.predict_market_lgbm(short, predict, comparison.B_INPUTS, 25), abs=1e-12)


def test_every_model_gives_the_complement_when_players_swap(no_price: pd.DataFrame, market: pd.DataFrame) -> None:
    fit, predict = comparison.fold_rows(market, rules.B_FOLDS[0])
    swapped = _mirror(predict, comparison.B_INPUTS).assign(market_prob=1 - predict["market_prob"])
    model = arms.fit_market_lgbm(fit, comparison.B_INPUTS, leaves=4, rounds=25)
    beta = arms.fit_market_logistic(fit, comparison.B_SIGNED_INPUTS, c=0.01)
    pairs = [
        (lambda f: arms.predict_market_lgbm(model, f, comparison.B_INPUTS, 25), predict, swapped),
        (lambda f: arms.predict_market_logistic(beta, f, comparison.B_SIGNED_INPUTS), predict, swapped),
    ]
    atp = no_price[(no_price["tour"] == "ATP") & (no_price["window"] == "fit")]
    inputs, signed = comparison.A_INPUTS["ATP"], comparison.A_SIGNED_INPUTS["ATP"]
    recipe = arms.fit_lgbm_recipe(atp, "ATP", inputs, rules.A_DEV_FIT_END)
    plain = arms.fit_logistic(atp, signed, c=0.1)
    pairs += [
        (lambda f: arms.predict_lgbm_recipe(recipe, f, inputs), atp, _mirror(atp, inputs)),
        (lambda f: arms.predict_logistic(plain, f, signed), atp, _mirror(atp, inputs)),
    ]
    for predict_arm, straight, other in pairs:
        assert predict_arm(other) == pytest.approx(1 - predict_arm(straight), abs=1e-9)


def test_the_recipe_stops_early_on_the_last_120_days(no_price: pd.DataFrame) -> None:
    atp = no_price[(no_price["tour"] == "ATP") & (no_price["window"] == "fit")]
    train, stop = arms.early_stop_split(atp, rules.A_DEV_FIT_END)
    assert len(train) + len(stop) == len(atp)
    assert stop["match_date"].min().date() == rules.A_DEV_FIT_END - timedelta(days=119)
    assert train["match_date"].max() < stop["match_date"].min()


def test_the_no_price_forecast_is_the_served_blend_without_a_market() -> None:
    p = arms.no_price_blend("ATP", np.array([0.6]), np.array([0.8]))
    assert p[0] == pytest.approx((0.35 * 0.6 + 0.40 * 0.8) / 0.75)
    p = arms.no_price_blend("WTA", np.array([0.6]), np.array([0.8]))
    assert p[0] == pytest.approx((0.40 * 0.6 + 0.45 * 0.8) / 0.85)


def test_a_tie_goes_to_the_more_restrained_setting() -> None:
    assert comparison.pick([(0.01, 0.6), (0.1, 0.6), (1.0, 0.61)]) == 0.01
    assert comparison.pick([(0.01, 0.6), (0.1, 0.59), (1.0, 0.59)]) == 0.1
    grid = comparison.MARKET_LGBM_GRID
    assert grid[0] == (4, 25) and grid[4] == (8, 25) and len(grid) == 8


def test_settings_are_saved_per_study_without_losing_the_other(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    comparison.save_settings(path, "A", {"logistic_c": {"ATP": 0.1}}, {"export.csv": "aa"})
    comparison.save_settings(path, "B", {"candidates": []}, {"x.csv": "bb"})
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["A"] == {"settings": {"logistic_c": {"ATP": 0.1}}, "inputs": {"export.csv": "aa"}}
    assert saved["B"]["settings"] == {"candidates": []}
