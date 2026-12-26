"""Offline tennis model comparison (75): simpler and market-aware models against LightGBM.

Rules are pre-registered in app/core/tennis_model_comparison.py. Study A (no price)
reads one frozen `train_model.py --export-only` CSV; Study B (against the close)
reads the Valuebetennis files 26c uses. No model runs here yet, and the count
modes never print or tally a result.

Data: Valuebetennis open data (https://www.valuebetennis.com), CC BY 4.0.

Run from api/: python -m app.backtest.tennis_model_comparison [--count | --count-unpriced]
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from app.backtest.tennis_closing_lines import (
    DATA_DIR, EXCLUSION_ORDER, FILE_PATTERN, build_cases, exclusion, load_valuebetennis,
)
from app.core import tennis_model_comparison as rules
from app.core.tennis_match_repeats import StoredMatch, best_copy_ids
from app.core.valuebetennis import VbtMatch
from app.ml.asof_features import HistoryIndex
from app.ml.elo_history import EloIndex
from app.repositories.predictions import GradedPrediction
from app.services.tennis.history_cache import asof_features
from train_model import ATP_FEATURES, WTA_FEATURES

EXPORT_PATH = Path(__file__).resolve().parents[2] / "data" / "tennis-model-comparison" / "export-best-copy-ranked.csv"
TOURS = ("ATP", "WTA")
SCORED = "scored"
MISSING_ELO = "missing ELO"

# Scraped ELO starts 2026-01-05, after every fit window.
_SCRAPED_ELO = frozenset({"d_elo", "d_surface_elo", "has_p1_elo", "has_p2_elo", "has_both_elo"})
_CENTERED = frozenset({"h2h_p1_win_pct", "h2h_surface_p1_win_pct"})


def _signed(features: Iterable[str]) -> tuple[str, ...]:
    """Inputs that flip sign when the players swap (percentages do once centered)."""
    return tuple(f for f in features if f.startswith("d_") or f in _CENTERED)


A_INPUTS: dict[str, tuple[str, ...]] = {
    tour: tuple(f for f in features if f not in _SCRAPED_ELO)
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

Counts = Counter[tuple[int | str, str, str]]


def logistic_matrix(frame: pd.DataFrame, inputs: Sequence[str]) -> np.ndarray:
    """Signed inputs with a missing value as no difference, so a swap negates the row."""
    columns = [frame[f] - 0.5 if f in _CENTERED else frame[f] for f in inputs]
    return pd.concat(columns, axis=1).astype(float).fillna(0.0).to_numpy()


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


def hash_lines(paths: Iterable[Path]) -> list[str]:
    return [f"  {path.name}  {hashlib.sha256(path.read_bytes()).hexdigest()}" for path in paths]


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


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare simpler and market-aware tennis models offline (75)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--count", action="store_true", help="count rows and hash the inputs (default)")
    mode.add_argument("--count-unpriced", action="store_true", help="read-only database count of matches with no price")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="the Valuebetennis folder")
    parser.add_argument("--export", type=Path, default=EXPORT_PATH, help="the frozen train_model.py export")
    args = parser.parse_args()

    if args.count_unpriced:
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        print(asyncio.run(_unpriced()))
        return
    matches, _ = load_valuebetennis(args.data_dir)
    print("Tennis model comparison (75) - COUNTS ONLY, no results read out")
    print("  Data: Valuebetennis open data (valuebetennis.com), CC BY 4.0. Pinnacle closing odds.\n")
    print(count_report(no_price_rows(args.export)[1], market_rows(matches)[1]))
    print("\nInput SHA-256")
    print("\n".join(hash_lines([args.export, *sorted(args.data_dir.glob(FILE_PATTERN))])))


if __name__ == "__main__":
    main()
