"""Offline tennis model comparison (75): simpler and market-aware models against LightGBM.

Rules are pre-registered in app/core/tennis_model_comparison.py. Study A (no price)
reads one frozen `train_model.py --export-only` CSV; Study B (against the close)
reads the Valuebetennis files 26c uses. The count modes never print or tally a
result, and the development modes drop every 2026 row before anything is fitted.
The verdict modes score 2026 once each, and each needs its own yes in chat.

Data: Valuebetennis open data (https://www.valuebetennis.com), CC BY 4.0.

Run from api/: python -m app.backtest.tennis_model_comparison [--count | --count-unpriced | --dev-a | --dev-b |
    --verdict-a | --verdict-b]
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import TypeVar

import numpy as np
import pandas as pd

from app.backtest import tennis_model_arms as arms
from app.backtest.tennis_closing_lines import (
    DATA_DIR, EXCLUSION_ORDER, FILE_PATTERN, build_cases, exclusion, load_valuebetennis,
)
from app.core import tennis_model_comparison as rules
from app.core.tennis_grading import PairedDifference, paired_loss_difference, score_component
from app.core.tennis_match_repeats import StoredMatch, best_copy_ids
from app.core.tennis_logit import CENTERED_INPUTS
from app.core.valuebetennis import VbtMatch
from app.ml.asof_features import HistoryIndex
from app.ml.elo_history import EloIndex
from app.repositories.predictions import GradedPrediction
from app.services.tennis.history_cache import asof_features
from train_model import ATP_FEATURES, WTA_FEATURES

EXPORT_PATH = Path(__file__).resolve().parents[2] / "data" / "tennis-model-comparison" / "export-best-copy-ranked.csv"
# Chosen on development data only; the verdict runs read these and nothing else.
SETTINGS_PATH = Path(__file__).resolve().parent / "data" / "tennis_model_comparison_settings.json"
TOURS = ("ATP", "WTA")
SCORED = "scored"
MISSING_ELO = "missing ELO"

# Scraped ELO starts 2026-01-05, after every fit window.
_SCRAPED_ELO = frozenset({"d_elo", "d_surface_elo", "has_p1_elo", "has_p2_elo", "has_both_elo"})


def _signed(features: Iterable[str]) -> tuple[str, ...]:
    """Inputs that flip sign when the players swap (percentages do once centered)."""
    return tuple(f for f in features if f.startswith("d_") or f in CENTERED_INPUTS)


# Matches before late August 2026 were stored with a later ranking, which already
# reflects their results.
_LATER_RANKING = frozenset({"d_rank_log"})
A_INPUTS: dict[str, tuple[str, ...]] = {
    tour: tuple(f for f in features if f not in _SCRAPED_ELO | _LATER_RANKING)
    for tour, features in (("ATP", ATP_FEATURES), ("WTA", WTA_FEATURES))
}
A_SIGNED_INPUTS = {tour: _signed(features) for tour, features in A_INPUTS.items()}

_HISTORY_INPUTS = (
    "d_elo_computed", "d_surface_elo_computed", "d_experience", "d_rest_days", "d_matches_10d",
    "d_matches_30d", "d_streak", "d_win_rate_last_20", "d_win_rate_last_3", "d_win_rate_surface",
    "h2h_total_matches", "h2h_p1_win_pct", "h2h_surface_matches", "h2h_surface_p1_win_pct",
)
_CONTEXT_INPUTS = ("is_wta", "is_clay", "is_grass", "is_grand_slam", "is_masters", "round_code", "best_of")
B_INPUTS = (*_HISTORY_INPUTS, *_CONTEXT_INPUTS)
B_SIGNED_INPUTS = _signed(B_INPUTS)

# Most restrained first, so `pick` settles a tie the pre-registered way.
MARKET_LGBM_GRID = tuple(product(rules.B_LGBM_LEAVES_GRID, rules.B_LGBM_ROUNDS_GRID))

Counts = Counter[tuple[int | str, str, str]]
Setting = TypeVar("Setting")


def match_inputs(
    history: HistoryIndex, elo: EloIndex, match: VbtMatch, p1_id: int, p2_id: int,
) -> dict[str, float | None]:
    """Study B inputs for p1 against p2, from results strictly before the match date."""
    oriented = _Oriented(match, p1_id, p2_id)
    return {
        **asof_features(history, elo, oriented),  # type: ignore[arg-type]
        "is_wta": float(match.tour == "WTA"),
        "is_clay": float(match.surface == "clay"),
        "is_grass": float(match.surface == "grass"),
        "is_grand_slam": float(match.category == "Grand Slam"),
        "is_masters": float(match.category == "Masters"),
        "round_code": float(match.round_code),
        "best_of": float(match.best_of),
    }


class _Oriented:
    """The four match fields asof_features reads, with the players in the case's order."""

    def __init__(self, match: VbtMatch, p1_id: int, p2_id: int) -> None:
        self.match_date = match.match_date
        self.surface = match.surface
        self.p1_id = p1_id
        self.p2_id = p2_id


def market_rows(matches: list[VbtMatch]) -> tuple[pd.DataFrame, Counts]:
    """Study B: 26c's scored cases with inputs, and why every other row is left out."""
    results = [(m.match_date, m.p1_id, m.p2_id, m.winner_id, m.surface) for m in matches]
    history, elo = HistoryIndex(results), EloIndex(results)
    counts: Counts = Counter()
    rows = []
    for match, case in zip(matches, build_cases(matches), strict=True):
        reason = exclusion(case)
        counts[case.season, case.tour, reason or SCORED] += 1
        if reason is not None:
            continue
        rows.append({
            "match_id": match.match_id, "match_date": case.match_date, "season": case.season, "tour": case.tour,
            "market_prob": case.market_prob, "elo_prob": case.elo_prob, "elo_reliable": case.elo_reliable,
            "p1_close": case.p1_close_decimal, "p2_close": case.p2_close_decimal,
            **match_inputs(history, elo, match, case.p1_id, case.p2_id),
            "label": float(case.p1_won),
        })
    return pd.DataFrame(rows), counts


def _window(day: pd.Timestamp) -> str:
    if day.date() <= rules.A_DEV_FIT_END:
        return "fit"
    return "development" if day.date() <= rules.A_DEV_END else "verdict"


def no_price_rows(path: Path) -> tuple[pd.DataFrame, Counts]:
    """Study A: exported matches where both players have a computed ELO."""
    frame = pd.read_csv(path, parse_dates=["match_date"])
    starts = pd.to_datetime(frame["start_utc"], utc=True)
    repeated = len(frame) - len(best_copy_ids(
        StoredMatch(match_id, None if pd.isna(start) else start, p1_id, p2_id, finished=True)
        for match_id, start, p1_id, p2_id in zip(frame["match_id"], starts, frame["p1_id"], frame["p2_id"])
    ))
    if repeated:
        raise ValueError(f"{path.name} holds {repeated} repeated matches; a later copy's inputs contain its own result")
    gap = frame["d_surface_elo_computed"].fillna(frame["d_elo_computed"])
    frame["elo_prob"] = 1 / (1 + 10 ** (-gap / 400))
    frame["window"] = frame["match_date"].map(_window)
    counts: Counts = Counter(
        (window, tour, SCORED if rated else MISSING_ELO)
        for window, tour, rated in zip(frame["window"], frame["tour"], gap.notna())
    )
    return frame[gap.notna()].reset_index(drop=True), counts


def _count_lines(counts: Counts, windows: Sequence[int | str], reasons: Sequence[str]) -> list[str]:
    lines = [f"  {'window':<12}{'tour':<5}" + "".join(f"{reason:>21}" for reason in reasons)]
    for window in windows:
        for tour in TOURS:
            lines.append(f"  {window:<12}{tour:<5}" + "".join(f"{counts[window, tour, r]:>21}" for r in reasons))
    return lines


def count_report(no_price: Counts, market: Counts) -> str:
    seasons = [*rules.B_FINAL_FIT_SEASONS, rules.B_VERDICT_SEASON]
    return "\n".join([
        "Study A, no price (fit through 2024, development 2025, verdict 2026)",
        *_count_lines(no_price, ("fit", "development", "verdict"), (SCORED, MISSING_ELO)),
        "",
        "Study B, against the close (26c's scored set by season)",
        *_count_lines(market, seasons, (SCORED, *EXCLUSION_ORDER)),
    ])


def pick(scored: Sequence[tuple[Setting, float]]) -> Setting:
    """The lowest log loss; an exact tie goes to the setting listed first."""
    return min(scored, key=lambda item: item[1])[0]


def _outcomes(frame: pd.DataFrame) -> list[bool]:
    return (frame["label"] == 1).tolist()


def _loss(p: np.ndarray, frame: pd.DataFrame) -> float:
    return score_component(p.tolist(), _outcomes(frame)).log_loss


def _pm(d: PairedDifference) -> str:
    return f"{d.mean:+.4f} +/- {d.standard_error or 0.0:.4f}"


@dataclass(frozen=True)
class Development:
    text: str
    settings: dict[str, object]


def develop_no_price(frame: pd.DataFrame) -> Development:
    """Study A: fit through 2024, choose each tour's C by the shown blend's 2025 log loss."""
    lines = ["Study A development: fit through 2024, scored on 2025 (not evidence)",
             "  log loss of the no-price forecast, lower is better"]
    chosen: dict[str, float] = {}
    parts, forecasts = [], {"elo": [], "lgbm": [], "logistic": []}
    for tour in TOURS:
        rows = frame[frame["tour"] == tour]
        fit, dev = rows[rows["window"] == "fit"], rows[rows["window"] == "development"]
        elo = dev["elo_prob"].to_numpy(dtype=float)
        recipe = arms.fit_lgbm_recipe(fit, tour, A_INPUTS[tour], rules.A_DEV_FIT_END)
        lgbm = arms.no_price_blend(tour, elo, arms.predict_lgbm_recipe(recipe, dev, A_INPUTS[tour]))
        signed = A_SIGNED_INPUTS[tour]
        logistic = {c: arms.no_price_blend(tour, elo, arms.predict_logistic(arms.fit_logistic(fit, signed, c), dev, signed))
                    for c in rules.A_LOGISTIC_C_GRID}
        losses = [(c, _loss(p, dev)) for c, p in logistic.items()]
        chosen[tour] = pick(losses)
        lines.append(f"  {tour}  fit {len(fit)}  scored {len(dev)}  elo {_loss(elo, dev):.4f}  "
                     f"lgbm {_loss(lgbm, dev):.4f} ({recipe.best_iteration} rounds)  "
                     + "  ".join(f"logistic C={c:g} {loss:.4f}" for c, loss in losses) + f"  -> C={chosen[tour]:g}")
        parts.append(dev)
        for name, p in (("elo", elo), ("lgbm", lgbm), ("logistic", logistic[chosen[tour]])):
            forecasts[name].append(p)
    pooled = _outcomes(pd.concat(parts))
    joined = {name: np.concatenate(p).tolist() for name, p in forecasts.items()}
    lines.append(f"  ATP+WTA paired differences, n={len(pooled)} (negative favors the first)")
    for label, first, second in (("lgbm - elo", "lgbm", "elo"), ("logistic - elo", "logistic", "elo"),
                                 ("logistic - lgbm", "logistic", "lgbm")):
        lines.append(f"    {label:<17}{_pm(paired_loss_difference(joined[first], joined[second], pooled))}")
    return Development("\n".join(lines), {"logistic_c": chosen})


def fold_rows(frame: pd.DataFrame, fold: rules.Fold) -> tuple[pd.DataFrame, pd.DataFrame]:
    return frame[frame["season"].isin(fold.fit)], frame[frame["season"] == fold.predict]


def develop_market(frame: pd.DataFrame) -> Development:
    """Study B: pooled expanding folds choose one setting per arm, then the gate against the close."""
    folds = [fold_rows(frame, fold) for fold in rules.B_FOLDS]
    scored = pd.concat([predict for _, predict in folds])
    outcomes, close = _outcomes(scored), scored["market_prob"].tolist()
    logistic: dict[float, list[np.ndarray]] = {c: [] for c in rules.B_LOGISTIC_C_GRID}
    boosted: dict[tuple[int, int], list[np.ndarray]] = {setting: [] for setting in MARKET_LGBM_GRID}
    for fit, predict in folds:
        for c, forecasts in logistic.items():
            beta = arms.fit_market_logistic(fit, B_SIGNED_INPUTS, c)
            forecasts.append(arms.predict_market_logistic(beta, predict, B_SIGNED_INPUTS))
        for leaves in rules.B_LGBM_LEAVES_GRID:
            model = arms.fit_market_lgbm(fit, B_INPUTS, leaves, max(rules.B_LGBM_ROUNDS_GRID))
            for rounds in rules.B_LGBM_ROUNDS_GRID:
                boosted[leaves, rounds].append(arms.predict_market_lgbm(model, predict, B_INPUTS, rounds))

    lines = [f"Study B development: folds 2023, 2024, 2025 pooled, n={len(scored)} (not evidence)",
             f"  close log loss {score_component(close, outcomes).log_loss:.4f}"]
    candidates: list[str] = []
    settings: dict[str, object] = {}
    for arm, grid in (("market_logistic", logistic), ("market_lgbm", boosted)):
        pooled = {setting: np.concatenate(p) for setting, p in grid.items()}
        lines.append(f"  {arm}, minus the close (negative is better)")
        for setting, p in pooled.items():
            lines.append(f"    {_setting_label(setting):<22}{_pm(paired_loss_difference(p.tolist(), close, outcomes))}")
        best = pick([(setting, _loss(p, scored)) for setting, p in pooled.items()])
        difference = paired_loss_difference(pooled[best].tolist(), close, outcomes)
        passed = rules.passes_development_gate(difference)
        by_season = []
        for season, part in scored.assign(p=pooled[best]).groupby("season"):
            d = paired_loss_difference(part["p"].tolist(), part["market_prob"].tolist(), _outcomes(part))
            by_season.append(f"{season} {_pm(d)}")
        lines.append(f"    -> {_setting_label(best)}, gate {'passed' if passed else 'failed'}; " + "; ".join(by_season))
        settings[arm] = {"c": best} if arm == "market_logistic" else {"leaves": best[0], "rounds": best[1]}
        if passed:
            candidates.append(arm)
    lines.append(f"  Candidates for 2026: {', '.join(candidates) or 'no candidate'}")
    return Development("\n".join(lines), {**settings, "candidates": candidates})


def _setting_label(setting: float | tuple[int, int]) -> str:
    return f"{setting[0]} leaves, {setting[1]} rounds" if isinstance(setting, tuple) else f"C={setting:g}"


def development_market_rows(matches: Iterable[VbtMatch]) -> tuple[pd.DataFrame, Counts]:
    return market_rows([m for m in matches if m.season < rules.B_VERDICT_SEASON])


def save_settings(path: Path, study: str, settings: Mapping[str, object], inputs: Mapping[str, str]) -> None:
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    saved[study] = {"settings": settings, "inputs": inputs}
    path.write_text(json.dumps(saved, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def input_hashes(paths: Iterable[Path]) -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def hash_lines(paths: Iterable[Path]) -> list[str]:
    return [f"  {name}  {digest}" for name, digest in input_hashes(paths).items()]


def unpriced_report(rows: Iterable[GradedPrediction]) -> str:
    """How often v6 can matter: settled matches with no moneyline when last predicted."""
    recent = [r for r in rows if r.start_utc.year == rules.B_VERDICT_SEASON]
    lines = ["Settled 2026 matches by whether a moneyline existed at the last pre-start prediction"]
    for tour in TOURS:
        settled = [r for r in recent if r.tour == tour]
        unpriced = [r for r in settled if r.market_prob is None]
        lines.append(f"  {tour}  settled {len(settled):>6}  no price {len(unpriced):>6}  "
                     f"of those with LightGBM {sum(r.ml_prob is not None for r in unpriced):>6}")
    return "\n".join(lines)


async def _unpriced() -> str:
    from sqlalchemy import text

    from app.db.pool import SessionLocal
    from app.repositories.predictions import get_graded_predictions

    async with SessionLocal() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        return unpriced_report(await get_graded_predictions(db))


def _finish_development(study: str, result: Development, inputs: list[Path], save: bool) -> None:
    print("Tennis model comparison (75) - DEVELOPMENT, no 2026 match is fitted or scored")
    print("  Study B data: Valuebetennis open data (valuebetennis.com), CC BY 4.0.\n")
    print(result.text)
    print(f"\nSettings {json.dumps(result.settings, sort_keys=True)}")
    if save:
        save_settings(SETTINGS_PATH, study, result.settings, input_hashes(inputs))


def _verdict(args: argparse.Namespace, price_files: list[Path]) -> None:
    # Imported here because that module imports this one.
    from app.backtest import tennis_model_verdicts as verdicts

    try:
        if args.verdict_a:
            print(verdicts.run("A", [args.export], confirmed=args.confirm_read_2026,
                               load=lambda: no_price_rows(args.export)[0]))
        else:
            print(verdicts.run("B", price_files, confirmed=args.confirm_read_2026,
                               load=lambda: market_rows(load_valuebetennis(args.data_dir)[0])[0]))
    except verdicts.Refused as refusal:
        sys.exit(f"Refused, nothing scored: {refusal}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare simpler and market-aware tennis models offline (75)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--count", action="store_true", help="count rows and hash the inputs (default)")
    mode.add_argument("--count-unpriced", action="store_true", help="read-only database count of matches with no price")
    mode.add_argument("--dev-a", action="store_true", help="Study A development on 2025; never reads 2026")
    mode.add_argument("--dev-b", action="store_true", help="Study B development on 2023-2025; never reads 2026")
    mode.add_argument("--verdict-a", action="store_true", help="score Study A on 2026; runs once")
    mode.add_argument("--verdict-b", action="store_true", help="score Study B on 2026; runs once")
    parser.add_argument("--confirm-read-2026", action="store_true", help="required by the verdict modes")
    parser.add_argument("--save-settings", action="store_true", help="store the chosen settings for the verdict runs")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="the Valuebetennis folder")
    parser.add_argument("--export", type=Path, default=EXPORT_PATH, help="the frozen train_model.py export")
    args = parser.parse_args()

    if args.count_unpriced:
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        print(asyncio.run(_unpriced()))
        return
    if args.dev_a:
        frame, _ = no_price_rows(args.export)
        _finish_development("A", develop_no_price(frame[frame["window"] != "verdict"]), [args.export], args.save_settings)
        return
    price_files = sorted(args.data_dir.glob(FILE_PATTERN))
    if args.verdict_a or args.verdict_b:
        _verdict(args, price_files)
        return
    matches, _ = load_valuebetennis(args.data_dir)
    if args.dev_b:
        frame, _ = development_market_rows(matches)
        _finish_development("B", develop_market(frame), price_files, args.save_settings)
        return
    print("Tennis model comparison (75) - COUNTS ONLY, no results read out")
    print("  Data: Valuebetennis open data (valuebetennis.com), CC BY 4.0. Pinnacle closing odds.\n")
    print(count_report(no_price_rows(args.export)[1], market_rows(matches)[1]))
    print("\nInput SHA-256")
    print("\n".join(hash_lines([args.export, *price_files])))


if __name__ == "__main__":
    main()
