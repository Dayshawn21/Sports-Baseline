"""The one-time 2026 scoring runs: every refusal, and the scoring on synthetic matches (75)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.backtest import tennis_model_comparison as comparison
from app.backtest import tennis_model_verdicts as verdicts
from app.core import tennis_model_comparison as rules
from app.core.tennis_grading import PairedDifference
from tests.test_tennis_model_arms import _flip_2026, _market, _no_price

A_SETTINGS = {"logistic_c": {"ATP": 1.0, "WTA": 0.1}}
B_SETTINGS = {
    "candidates": ["market_lgbm"], "market_lgbm": {"leaves": 4, "rounds": 25}, "market_logistic": {"c": 0.01},
}


@pytest.fixture
def ready(tmp_path: Path) -> dict[str, Path]:
    data = tmp_path / "input.csv"
    data.write_text("a,b\n1,2\n", encoding="utf-8")
    settings = tmp_path / "settings.json"
    for study, chosen in (("A", A_SETTINGS), ("B", B_SETTINGS)):
        comparison.save_settings(settings, study, chosen, comparison.input_hashes([data]))
    return {"data": data, "settings": settings, "result": tmp_path / "out" / "verdict.txt"}


def _approve(ready: dict[str, Path], study: str = "A", *, confirmed: bool = True, changes: str = "") -> dict[str, object]:
    return verdicts.approved_settings(
        study, [ready["data"]], confirmed=confirmed, changes=changes,
        settings_path=ready["settings"], result_path=ready["result"],
    )


def test_a_ready_run_gets_the_saved_settings(ready: dict[str, Path]) -> None:
    assert _approve(ready, "A") == A_SETTINGS
    assert _approve(ready, "B") == B_SETTINGS


def test_refuses_without_the_confirmation(ready: dict[str, Path]) -> None:
    with pytest.raises(verdicts.Refused, match="--confirm-read-2026"):
        _approve(ready, confirmed=False)


def test_refuses_uncommitted_changes(ready: dict[str, Path]) -> None:
    with pytest.raises(verdicts.Refused, match="uncommitted"):
        _approve(ready, changes=" M api/app/core/tennis_model_comparison.py")


def test_refuses_a_changed_input(ready: dict[str, Path]) -> None:
    ready["data"].write_text("a,b\n1,3\n", encoding="utf-8")
    with pytest.raises(verdicts.Refused, match="input"):
        _approve(ready)


def test_refuses_an_extra_or_missing_input(ready: dict[str, Path]) -> None:
    extra = ready["data"].with_name("extra.csv")
    extra.write_text("x\n", encoding="utf-8")
    for paths in ([ready["data"], extra], []):
        with pytest.raises(verdicts.Refused, match="input"):
            verdicts.approved_settings("A", paths, confirmed=True, changes="", settings_path=ready["settings"],
                                       result_path=ready["result"])


def test_refuses_a_second_run(ready: dict[str, Path]) -> None:
    verdicts.save_result(ready["result"], "first")
    with pytest.raises(verdicts.Refused, match="once"):
        _approve(ready)
    with pytest.raises(FileExistsError):
        verdicts.save_result(ready["result"], "second")
    assert ready["result"].read_text(encoding="utf-8") == "first\n"


def test_refuses_missing_settings(ready: dict[str, Path]) -> None:
    ready["settings"].write_text("{}", encoding="utf-8")
    with pytest.raises(verdicts.Refused, match="settings"):
        _approve(ready)


@pytest.mark.parametrize(("study", "chosen"), [
    ("A", {"logistic_c": {"ATP": 0.5, "WTA": 0.1}}),
    ("A", {"logistic_c": {"ATP": 0.1}}),
    ("B", {**B_SETTINGS, "market_lgbm": {"leaves": 16, "rounds": 25}}),
    ("B", {**B_SETTINGS, "candidates": ["market_logistic"], "market_logistic": {"c": 1.0}}),
    ("B", {**B_SETTINGS, "candidates": ["something_else"]}),
])
def test_refuses_settings_outside_the_registered_grids(
    ready: dict[str, Path], study: str, chosen: dict[str, object],
) -> None:
    comparison.save_settings(ready["settings"], study, chosen, comparison.input_hashes([ready["data"]]))
    with pytest.raises(verdicts.Refused, match="grid"):
        _approve(ready, study)


def test_market_run_refuses_when_no_arm_passed_its_gate(ready: dict[str, Path]) -> None:
    comparison.save_settings(ready["settings"], "B", {**B_SETTINGS, "candidates": []},
                             comparison.input_hashes([ready["data"]]))
    with pytest.raises(verdicts.Refused, match="no candidate"):
        _approve(ready, "B")


def test_uncommitted_changes_cover_edits_and_new_files(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=tmp_path,
                       check=True, capture_output=True)

    git("init", "-q")
    for name in ("api/app/a.py", "api/models/m.txt", "api/train_model.py", "docs/x.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "x")
    (tmp_path / "docs/x.md").write_text("2\n", encoding="utf-8")
    assert verdicts.uncommitted_changes(tmp_path) == ""
    (tmp_path / "api/app/new.py").write_text("1\n", encoding="utf-8")
    (tmp_path / "api/train_model.py").write_text("2\n", encoding="utf-8")
    assert "new.py" in verdicts.uncommitted_changes(tmp_path)
    assert "train_model.py" in verdicts.uncommitted_changes(tmp_path)


def test_no_price_scoring_fits_through_2025_and_scores_only_2026(monkeypatch: pytest.MonkeyPatch) -> None:
    frame = _no_price()
    fitted: list[pd.Series] = []
    recipe, logistic = verdicts.arms.fit_lgbm_recipe, verdicts.arms.fit_logistic
    monkeypatch.setattr(verdicts.arms, "fit_lgbm_recipe",
                        lambda rows, *a: (fitted.append(rows["match_date"]), recipe(rows, *a))[1])
    monkeypatch.setattr(verdicts.arms, "fit_logistic",
                        lambda rows, *a: (fitted.append(rows["match_date"]), logistic(rows, *a))[1])
    scored = verdicts.no_price_forecasts(frame, A_SETTINGS)
    assert len(fitted) == 4
    assert all(days.max().year == 2025 and days.min().year == 2023 for days in fitted)
    assert set(scored["match_date"].dt.year) == {2026}
    assert len(scored) == (frame["match_date"].dt.year == 2026).sum()
    flipped = verdicts.no_price_forecasts(_flip_2026(frame), A_SETTINGS)
    pd.testing.assert_frame_equal(scored[["elo", "lgbm", "logistic"]], flipped[["elo", "lgbm", "logistic"]])


def test_market_scoring_fits_through_2025_and_scores_only_candidates() -> None:
    frame = _market()
    scored = verdicts.market_forecasts(frame, B_SETTINGS)
    assert set(scored["season"]) == {2026}
    assert "market_lgbm" in scored and "market_logistic" not in scored
    flipped = verdicts.market_forecasts(_flip_2026(frame), B_SETTINGS)
    assert scored["market_lgbm"].tolist() == flipped["market_lgbm"].tolist()
    both = verdicts.market_forecasts(frame, {**B_SETTINGS, "candidates": ["market_logistic", "market_lgbm"]})
    assert {"market_logistic", "market_lgbm"} <= set(both.columns)


def _scored_no_price(lgbm: float, logistic: float, elo: float = 0.55) -> pd.DataFrame:
    n = 400
    label = np.tile([1.0, 1.0, 1.0, 0.0], n // 4)
    jitter = np.tile([0.0, 0.004, 0.008, 0.012, 0.016], n // 5)
    return pd.DataFrame({
        "tour": np.where(np.arange(n) % 2, "WTA", "ATP"), "label": label,
        "match_date": pd.to_datetime("2026-01-05") + pd.to_timedelta(np.arange(n) % 300, unit="D"),
        "elo": elo + jitter, "lgbm": lgbm + jitter, "logistic": logistic + jitter,
    })


def test_no_price_report_states_each_rule_and_the_follow_up() -> None:
    text = verdicts.no_price_report(_scored_no_price(lgbm=0.72, logistic=0.72))
    assert "A1 LightGBM helps" in text and "A3 logistic is as good" in text
    assert text.count("PASS") == 3
    assert "Follow-up: replace LightGBM with logistic" in text
    assert "without March to May" in text
    text = verdicts.no_price_report(_scored_no_price(lgbm=0.40, logistic=0.40))
    assert "Follow-up: remove LightGBM" in text


def test_market_report_uses_the_registered_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    frame = _market(per_season=300)
    scored = frame[frame["season"] == 2026].assign(
        market_lgbm=lambda f: f["market_prob"], p1_close=1.9, p2_close=1.9, elo_reliable=True)
    assert "market_lgbm: not shown to beat the close" in verdicts.market_report(scored, ["market_lgbm"])
    monkeypatch.setattr(verdicts, "paired_loss_difference", lambda *_: PairedDifference(300, -0.01, 0.004))
    text = verdicts.market_report(scored, ["market_lgbm"])
    assert "market_lgbm: beats the close" in text and "leakage audit" in text


def test_flat_stake_backs_the_side_the_model_prefers() -> None:
    frame = pd.DataFrame({
        "market_prob": [0.50, 0.50, 0.50, 0.50], "label": [1.0, 0.0, 0.0, 1.0],
        "p1_close": [2.0, 2.0, 2.0, 2.0], "p2_close": [1.8, 1.8, 1.8, 1.8],
    })
    returns = verdicts.flat_stakes(frame, np.array([0.55, 0.55, 0.45, 0.52]))
    assert returns == pytest.approx([1.0, -1.0, 0.8])


def test_the_verdict_season_matches_the_registered_window() -> None:
    assert rules.A_VERDICT_START.year == rules.B_VERDICT_SEASON == 2026
