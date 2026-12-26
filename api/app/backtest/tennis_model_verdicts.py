"""The one-time 2026 scoring runs of the tennis model comparison (75).

Settings come from the committed development file and the pass marks from
app/core/tennis_model_comparison.py; nothing is chosen here. A run refuses unless
the code, settings and inputs are the committed ones, and it runs once.
"""
from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from app.backtest import tennis_model_arms as arms
from app.backtest import tennis_model_comparison as comparison
from app.backtest.tennis_closing_lines import ROI_MIN_EDGE
from app.core import tennis_model_comparison as rules
from app.core.tennis_grading import calibration_bins, paired_loss_difference, score_component
from app.services.tennis.ensemble import EnsembleInput, blend

REPO_ROOT = Path(__file__).resolve().parents[3]
RESULTS_DIR = REPO_ROOT / "api" / "data" / "tennis-model-comparison"
MARKET_ARMS = ("market_logistic", "market_lgbm")
# Where most of 2026's unresolved repeats are.
_REPEAT_MONTHS = (3, 4, 5)
_CODE_PATHS = ("api/app", "api/models", "api/train_model.py")


class Refused(ValueError):
    """The run would not be the pre-registered one, so nothing was scored."""


def result_path(study: str) -> Path:
    return RESULTS_DIR / f"verdict-{study.lower()}.txt"


def save_result(path: Path, text: str) -> None:
    """Written before it is printed, and never overwritten: the file marks the run as used."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(text + "\n")


def uncommitted_changes(repo: Path = REPO_ROOT) -> str:
    done = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", *_CODE_PATHS],
                          cwd=repo, check=True, capture_output=True, text=True)
    return done.stdout.rstrip()


def current_commit(repo: Path = REPO_ROOT) -> str:
    done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def _in_grid(study: str, settings: Mapping[str, object]) -> bool:
    if study == "A":
        chosen = settings.get("logistic_c")
        return (isinstance(chosen, dict) and set(chosen) == set(comparison.TOURS)
                and all(c in rules.A_LOGISTIC_C_GRID for c in chosen.values()))
    logistic, boosted, candidates = (settings.get(k) for k in ("market_logistic", "market_lgbm", "candidates"))
    return (isinstance(logistic, dict) and logistic.get("c") in rules.B_LOGISTIC_C_GRID
            and isinstance(boosted, dict)
            and (boosted.get("leaves"), boosted.get("rounds")) in comparison.MARKET_LGBM_GRID
            and isinstance(candidates, list) and set(candidates) <= set(MARKET_ARMS))


def approved_settings(
    study: str, inputs: Sequence[Path], *, confirmed: bool, changes: str,
    settings_path: Path = comparison.SETTINGS_PATH, result_path: Path,
) -> dict[str, object]:
    """The saved settings, or Refused before any 2026 result is read."""
    if not confirmed:
        raise Refused("this scores 2026 once: pass --confirm-read-2026 after a yes in chat")
    if result_path.exists():
        raise Refused(f"2026 is scored once per study and {result_path.name} already holds that run")
    if changes:
        raise Refused(f"uncommitted changes in the code this run depends on:\n{changes}")
    saved = json.loads(settings_path.read_text(encoding="utf-8")).get(study)
    if saved is None:
        raise Refused(f"no saved settings for Study {study}: run its development mode first")
    if saved["inputs"] != comparison.input_hashes(inputs):
        raise Refused("the input files are not the ones the settings were chosen with")
    settings = saved["settings"]
    if not _in_grid(study, settings):
        raise Refused("the saved settings are outside the registered grid")
    if study == "B" and not settings["candidates"]:
        raise Refused("no candidate: neither arm passed its development gate")
    return settings


def no_price_forecasts(frame: pd.DataFrame, settings: Mapping[str, object]) -> pd.DataFrame:
    """Study A: fit through 2025, forecast 2026 with each arm inside the no-price blend."""
    chosen = settings["logistic_c"]
    parts = []
    for tour in comparison.TOURS:
        rows = frame[frame["tour"] == tour]
        fit, scored = rows[rows["window"] != "verdict"], rows[rows["window"] == "verdict"]
        inputs, signed = comparison.A_INPUTS[tour], comparison.A_SIGNED_INPUTS[tour]
        elo = scored["elo_prob"].to_numpy(dtype=float)
        recipe = arms.fit_lgbm_recipe(fit, tour, inputs, rules.A_FINAL_FIT_END)
        beta = arms.fit_logistic(fit, signed, chosen[tour])
        parts.append(scored.assign(
            elo=elo,
            lgbm=arms.no_price_blend(tour, elo, arms.predict_lgbm_recipe(recipe, scored, inputs)),
            logistic=arms.no_price_blend(tour, elo, arms.predict_logistic(beta, scored, signed)),
        ))
    return pd.concat(parts, ignore_index=True)


def market_forecasts(frame: pd.DataFrame, settings: Mapping[str, object]) -> pd.DataFrame:
    """Study B: fit each surviving arm on 2022-2025 and forecast 2026."""
    fit = frame[frame["season"].isin(rules.B_FINAL_FIT_SEASONS)]
    scored = frame[frame["season"] == rules.B_VERDICT_SEASON]
    forecasts: dict[str, np.ndarray] = {}
    if "market_logistic" in settings["candidates"]:
        beta = arms.fit_market_logistic(fit, comparison.B_SIGNED_INPUTS, settings["market_logistic"]["c"])
        forecasts["market_logistic"] = arms.predict_market_logistic(beta, scored, comparison.B_SIGNED_INPUTS)
    if "market_lgbm" in settings["candidates"]:
        leaves, rounds = (settings["market_lgbm"][k] for k in ("leaves", "rounds"))
        model = arms.fit_market_lgbm(fit, comparison.B_INPUTS, leaves, rounds)
        forecasts["market_lgbm"] = arms.predict_market_lgbm(model, scored, comparison.B_INPUTS, rounds)
    return scored.assign(**forecasts).reset_index(drop=True)


def _outcomes(frame: pd.DataFrame) -> list[bool]:
    return (frame["label"] == 1).tolist()


def _score_lines(frame: pd.DataFrame, columns: Sequence[str]) -> list[str]:
    lines = [f"  {'group':<9}{'n':>6}" + "".join(f"{c + ' LL / Brier':>32}" for c in columns)]
    for group, rows in (("ATP+WTA", frame), *((t, frame[frame["tour"] == t]) for t in comparison.TOURS)):
        scores = [score_component(rows[c].tolist(), _outcomes(rows)) for c in columns]
        lines.append(f"  {group:<9}{len(rows):>6}" + "".join(f"{s.log_loss:>23.4f} / {s.brier:.4f}" for s in scores))
    return lines


def _calibration_lines(frame: pd.DataFrame, columns: Sequence[str]) -> list[str]:
    return [f"  {c}: " + "  ".join(
        f"{b.low:.1f}-{b.high:.1f} {b.mean_predicted:.2f}/{b.actual_rate:.2f} (n={b.n})"
        for b in calibration_bins(frame[c].tolist(), _outcomes(frame))) for c in columns]


_A_COMPARISONS = (("lgbm - elo", "lgbm", "elo"), ("logistic - elo", "logistic", "elo"),
                  ("logistic - lgbm", "logistic", "lgbm"))


def _difference_lines(frame: pd.DataFrame) -> list[str]:
    return [f"    {label:<17}" + comparison._pm(paired_loss_difference(
        frame[first].tolist(), frame[second].tolist(), _outcomes(frame))) for label, first, second in _A_COMPARISONS]


def no_price_report(scored: pd.DataFrame) -> str:
    lgbm, logistic, between = (
        paired_loss_difference(scored[first].tolist(), scored[second].tolist(), _outcomes(scored))
        for _, first, second in _A_COMPARISONS)
    results = (
        ("A1 LightGBM helps", lgbm, rules.helps(lgbm)),
        ("A2 logistic helps", logistic, rules.helps(logistic)),
        ("A3 logistic is as good", between, rules.as_good(between)),
    )
    follow_up = rules.follow_up(*(passed for _, _, passed in results), beats_close=False)
    lines = [f"Study A, no price: 2026, ATP+WTA, n={len(scored)} (log loss, negative favors the first)"]
    lines += [f"  {name:<24}{comparison._pm(d)}  {'PASS' if passed else 'fail'}" for name, d, passed in results]
    lines += [f"  Follow-up: {follow_up.no_price}", "", "Context only, never decisive"]
    lines += _score_lines(scored, ("elo", "lgbm", "logistic"))
    outside = scored[~scored["match_date"].dt.month.isin(_REPEAT_MONTHS)]
    groups = [(t, scored[scored["tour"] == t]) for t in comparison.TOURS]
    for title, rows in (*groups, ("without March to May", outside)):
        lines += [f"  {title}, n={len(rows)}", *_difference_lines(rows)]
    lines += ["Calibration (bin, mean predicted / actual p1 win rate)",
              *_calibration_lines(scored, ("elo", "lgbm", "logistic"))]
    return "\n".join(lines)


def flat_stakes(frame: pd.DataFrame, p: np.ndarray) -> list[float]:
    """Units per one-unit bet at the close, on the side the model favors by ROI_MIN_EDGE or more."""
    edge = p - frame["market_prob"].to_numpy(dtype=float)
    units = []
    for gap, won, p1_close, p2_close in zip(edge, _outcomes(frame), frame["p1_close"], frame["p2_close"], strict=True):
        if abs(gap) < ROI_MIN_EDGE:
            continue
        on_p1 = gap > 0
        units.append(float(p1_close if on_p1 else p2_close) - 1.0 if won == on_p1 else -1.0)
    return units


def _served_blend(frame: pd.DataFrame) -> list[float]:
    return [blend(EnsembleInput(tour=tour, elo_prob=elo, market_prob=market, elo_unreliable=not reliable)).p1_win_prob
            for tour, elo, market, reliable in zip(frame["tour"], frame["elo_prob"], frame["market_prob"],
                                                   frame["elo_reliable"], strict=True)]


def market_report(scored: pd.DataFrame, candidates: Sequence[str]) -> str:
    outcomes, close = _outcomes(scored), scored["market_prob"].tolist()
    lines = [f"Study B, against the close: 2026, ATP+WTA, n={len(scored)} (log loss, negative beats the close)"]
    winners = []
    for arm in candidates:
        difference = paired_loss_difference(scored[arm].tolist(), close, outcomes)
        verdict = rules.verdict_vs_close(difference)
        lines.append(f"  {arm}: {verdict}  {comparison._pm(difference)}")
        if verdict == "beats the close":
            winners.append(arm)
    if winners:
        lines.append(f"  Next: a leakage audit of {', '.join(winners)} before any 2027 shadow")
    with_served = scored.assign(close=close, served_v3=_served_blend(scored))
    lines += ["", "Context only, never decisive", *_score_lines(with_served, ("close", "served_v3", *candidates))]
    for tour in comparison.TOURS:
        rows = scored[scored["tour"] == tour]
        for arm in candidates:
            d = paired_loss_difference(rows[arm].tolist(), rows["market_prob"].tolist(), _outcomes(rows))
            lines.append(f"  {tour} {arm} - close {comparison._pm(d)}")
    lines += ["Calibration (bin, mean predicted / actual p1 win rate)",
              *_calibration_lines(with_served, ("close", *candidates))]
    for arm in candidates:
        units = flat_stakes(scored, scored[arm].to_numpy(dtype=float))
        roi = f"  units {sum(units):+.2f}  ROI {sum(units) / len(units):+.1%}" if units else ""
        lines.append(f"Flat stakes at the close, {arm}, {ROI_MIN_EDGE * 100:.0f}+ points: bets {len(units)}{roi}")
    return "\n".join(lines)


def run(study: str, inputs: Sequence[Path], *, confirmed: bool, load: Callable[[], pd.DataFrame]) -> str:
    """Check, score once, save, and return the report. Rows are loaded only after every check."""
    path = result_path(study)
    settings = approved_settings(study, inputs, confirmed=confirmed, changes=uncommitted_changes(), result_path=path)
    if study == "A":
        report = no_price_report(no_price_forecasts(load(), settings))
    else:
        report = market_report(market_forecasts(load(), settings), settings["candidates"])
    text = "\n".join([
        f"Tennis model comparison (75) - VERDICT, Study {study}, 2026 scored once",
        f"  commit {current_commit()}", f"  settings {json.dumps(settings, sort_keys=True)}",
        "  Study B data: Valuebetennis open data (valuebetennis.com), CC BY 4.0.", "", report,
    ])
    save_result(path, text)
    return text
