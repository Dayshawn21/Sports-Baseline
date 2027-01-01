"""Fit the set effect that sets match length, on 2022 only.

The matches, inputs, candidates and selection rule are pre-registered in
`docs/tennis-match-length-plan.md`. Running this module opens no 2021 file: that
season is the one-time test in `tennis_match_length_check`, which shares its
helpers.

Three details the plan left open, settled before the first fit:
- A fold is a tournament's CRC32 modulo 5, so it depends on nothing but the name.
- "Within one standard error of the best" uses the paired difference between C
  and the best candidate, clustered by tournament.
- If A, today's setting, scores best, no correction is chosen, however close C is.

Data: Valuebetennis open data (https://www.valuebetennis.com), CC BY 4.0, and
the stored TennisMyLife season files.

Run from api/: python -m app.backtest.tennis_match_length --fit [--data-dir DIR]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import zlib
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.core.prop_settlement import parse_sets
from app.core.tennis_match_chain import SET_EFFECT_SD, EffectScale, solve_holds
from app.core.tennis_match_sim import simulate_match
from app.core.valuebetennis import MAIN_DRAW_FIRST_ROUND, VbtMatch, parse_row

SEASON = 2022
CATEGORIES = frozenset({"Main tour", "Masters", "Grand Slam"})
FOLDS = 5
CURRENT_SD = SET_EFFECT_SD
CANDIDATES = ("A", "B", "C", "D")
SCALE: dict[str, EffectScale] = {"A": "probability", "B": "probability", "C": "log-odds", "D": "log-odds"}
_PER_TOUR = frozenset({"B", "D"})
GRIDS: dict[EffectScale, np.ndarray] = {
    "probability": np.round(np.arange(0.04, 0.301, 0.01), 2),
    "log-odds": np.round(np.arange(0.20, 1.801, 0.05), 2),
}
# A favorite is priced from 0.50 up; the last point covers the shortest prices.
WIN_PROBS = np.append(np.round(np.arange(0.50, 0.981, 0.02), 2), 0.99)
_MAX_GAMES = 39
_TIEBREAK_DRAWS = 20_000

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
# The latest stored 2022 season files, named by their SHA-256.
SERVE_FILES = {
    "ATP": "f844154bfcd5c0e4f606a9bd3611b8d09cb39d0fa489df73376a1933504ce1c3",
    "WTA": "cd8218464572aacc6d961a722d5366ca637f6839eb184ee6bf3df52cfd1cbcb0",
}
_SERVE_COLUMNS = ("w_SvGms", "l_SvGms", "w_bpFaced", "w_bpSaved", "l_bpFaced", "l_bpSaved")

Cell = tuple[str, str]
"""(tour, surface)"""


@dataclass(frozen=True)
class LengthMatch:
    tour: str
    surface: str
    tournament: str
    win_prob: float
    """The favorite's chance from the opening price."""
    games: int
    sets: int
    tie_breaks: int

    @property
    def cell(self) -> Cell:
        return self.tour, self.surface


@dataclass(frozen=True)
class Losses:
    """Each match's total-games log loss at every grid value of each scale."""
    tour: np.ndarray
    tournament: np.ndarray
    grids: Mapping[EffectScale, np.ndarray]
    by_scale: Mapping[EffectScale, np.ndarray]
    """(grid value, match)"""


@dataclass(frozen=True)
class BiasRow:
    label: str
    n: int
    games: float
    games_se: float
    sets: float
    sets_se: float
    tie_breaks: float
    tie_breaks_se: float


def length_match(match: VbtMatch, season: int = SEASON) -> LengthMatch | None:
    """The match's length and price, or None when the plan leaves it out."""
    if match.season != season:
        raise ValueError(f"this run reads {season} only, got a {match.season} match")
    if (
        match.category not in CATEGORIES or match.round_code < MAIN_DRAW_FIRST_ROUND or match.best_of != 3
        or not match.completed or match.truncated or match.surface is None
        or match.p1_open is None or match.p2_open is None
    ):
        return None
    sets = parse_sets(match.score)
    if len(sets) not in (2, 3) or any(max(games) > 7 for games in sets):
        return None
    favorite, underdog = sorted((1.0 / match.p1_open, 1.0 / match.p2_open), reverse=True)
    return LengthMatch(
        match.tour, match.surface, f"{match.tour} {match.tournament}", favorite / (favorite + underdog),
        sum(a + b for a, b in sets), len(sets), sum({a, b} == {6, 7} for a, b in sets),
    )


def real_holds(rows: Iterable[Mapping[str, str]]) -> dict[str, float]:
    """Service games held by surface, over best-of-3 matches with serve stats."""
    served: dict[str, float] = defaultdict(float)
    broken: dict[str, float] = defaultdict(float)
    for row in rows:
        if row["best_of"] != "3":
            continue
        try:
            w_games, l_games, w_faced, w_saved, l_faced, l_saved = (float(row[c]) for c in _SERVE_COLUMNS)
        except ValueError:
            continue
        surface = row["surface"].lower()
        served[surface] += w_games + l_games
        broken[surface] += w_faced - w_saved + l_faced - l_saved
    return {surface: 1.0 - broken[surface] / games for surface, games in served.items() if games > 0}


def game_log_loss(pmf: np.ndarray, win_probs: np.ndarray, priced: np.ndarray, games: np.ndarray) -> np.ndarray:
    """-log P(played total), with the (win prob, games) table read linearly between win probs."""
    priced = np.clip(priced, win_probs[0], win_probs[-1])
    upper = np.clip(np.searchsorted(win_probs, priced), 1, len(win_probs) - 1)
    share = (priced - win_probs[upper - 1]) / (win_probs[upper] - win_probs[upper - 1])
    chance = (1.0 - share) * pmf[upper - 1, games] + share * pmf[upper, games]
    return -np.log(np.maximum(chance, 1e-12))


def fit_candidate(name: str, losses: Losses, rows: np.ndarray) -> dict[str, float]:
    """Each tour's grid value with the lowest mean loss over the chosen `rows`."""
    tours = [str(tour) for tour in np.unique(losses.tour)]
    if name == "A":
        return {tour: CURRENT_SD for tour in tours}
    scale = SCALE[name]
    table, grid = losses.by_scale[scale], losses.grids[scale]
    if name not in _PER_TOUR:
        best = float(grid[table[:, rows].mean(axis=1).argmin()])
        return {tour: best for tour in tours}
    return {tour: float(grid[table[:, rows & (losses.tour == tour)].mean(axis=1).argmin()]) for tour in tours}


def candidate_losses(name: str, losses: Losses, values: Mapping[str, float]) -> np.ndarray:
    scale = SCALE[name]
    grid = losses.grids[scale]
    picked = np.array([int(np.abs(grid - values[str(tour)]).argmin()) for tour in losses.tour])
    return losses.by_scale[scale][picked, np.arange(losses.tour.size)]


def fold_of(tournament: str) -> int:
    return zlib.crc32(tournament.encode()) % FOLDS


def cross_validated(
    name: str, losses: Losses, on_fit: Callable[[np.ndarray], None] | None = None,
) -> np.ndarray:
    """Each match's loss under the value fitted without its fold."""
    folds = np.array([fold_of(str(t)) for t in losses.tournament])
    scored = np.full(losses.tour.size, np.nan)
    for fold in range(FOLDS):
        train = folds != fold
        if on_fit is not None:
            on_fit(train)
        scored[~train] = candidate_losses(name, losses, fit_candidate(name, losses, train))[~train]
    return scored


def clustered_difference(values: np.ndarray, clusters: np.ndarray) -> tuple[float, float]:
    """The mean and its standard error with whole clusters as the independent unit."""
    mean = float(values.mean())
    names, index = np.unique(clusters, return_inverse=True)
    sums = np.bincount(index, weights=values - mean)
    groups = len(names)
    return mean, float(np.sqrt(groups / (groups - 1) * (sums ** 2).sum()) / values.size)


def choose(scored: Mapping[str, np.ndarray], tournaments: np.ndarray) -> str | None:
    """The plan's pick from cross-validated losses, or None when today's setting is best."""
    best = min(CANDIDATES, key=lambda name: float(scored[name].mean()))
    if best == "A":
        return None
    behind, error = clustered_difference(scored["C"] - scored[best], tournaments)
    return "C" if behind <= error else best


def length_errors(matches: list[LengthMatch], model: Mapping[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Model minus actual for each match's games, sets and tiebreaks."""
    return {
        "games": model["games"] - np.array([m.games for m in matches], dtype=float),
        "sets": model["sets"] - np.array([m.sets for m in matches], dtype=float),
        "tie_breaks": model["tie_breaks"] - np.array([m.tie_breaks for m in matches], dtype=float),
    }


def bias_rows(matches: list[LengthMatch], model: Mapping[str, np.ndarray]) -> list[BiasRow]:
    errors = length_errors(matches, model)
    labels: dict[str, list[int]] = defaultdict(list)
    for i, match in enumerate(matches):
        labels[match.tour].append(i)
        labels[f"{match.tour} {match.surface}"].append(i)
    clusters = np.array([m.tournament for m in matches])

    def summary(stat: str, picked: list[int]) -> tuple[float, float]:
        if len(set(clusters[picked])) < 2:
            return float(errors[stat][picked].mean()), float("nan")
        return clustered_difference(errors[stat][picked], clusters[picked])

    return [
        BiasRow(label, len(picked), *summary("games", picked), *summary("sets", picked), *summary("tie_breaks", picked))
        for label, picked in sorted(labels.items())
    ]


@dataclass(frozen=True)
class Setting:
    level: float
    scale: EffectScale
    sd: float


def game_table(setting: Setting) -> np.ndarray:
    """The total-games pmf at each win prob, with both holds averaging the real level."""
    table = np.zeros((WIN_PROBS.size, _MAX_GAMES + 1))
    for row, win_prob in enumerate(WIN_PROBS):
        solution = solve_holds(
            float(win_prob), 3, stats_level=setting.level, effect_sd=setting.sd, tiebreak="exact",
            effect_scale=setting.scale,
        )
        for games, chance in solution.distribution.total_games.items():
            table[row, games] = chance
    return table


def length_means(setting: Setting) -> np.ndarray:
    """(games, sets, tiebreaks) means at each win prob, simulated because the chain counts no tiebreaks."""
    means = np.zeros((3, WIN_PROBS.size))
    for i, win_prob in enumerate(WIN_PROBS):
        holds = solve_holds(
            float(win_prob), 3, stats_level=setting.level, effect_sd=setting.sd, tiebreak="exact",
            effect_scale=setting.scale,
        )
        draws = simulate_match(
            holds.hold_a, holds.hold_b, 3, 0.0, 0.0, 0.0, 0.0, draws=_TIEBREAK_DRAWS, seed=i,
            effect_sd=setting.sd, tiebreak="exact", effect_scale=setting.scale,
        )
        means[:, i] = draws.total_games.mean(), draws.sets_won.sum(axis=0).mean(), draws.tie_breaks.mean()
    return means


def odds_path(data_dir: Path, season: int) -> Path:
    return data_dir / "valuebetennis" / f"valuebetennis-matchs-{season}.csv"


def load_matches(data_dir: Path, season: int = SEASON) -> list[LengthMatch]:
    return parse_matches(odds_path(data_dir, season).read_bytes(), season)


def season_rows(contents: bytes, season: int) -> Iterator[dict[str, str]]:
    """Rows dated in `season`. Any other row is dropped on its date alone, before its score is parsed."""
    file = io.StringIO(contents.decode("utf-8-sig"), newline="")
    return (row for row in csv.DictReader(file, delimiter=";") if (row["date"] or "").strip()[:4] == str(season))


def parse_matches(contents: bytes, season: int) -> list[LengthMatch]:
    parsed = [parse_row(row) for row in season_rows(contents, season)]
    found = [length_match(match, season) for match in parsed if match is not None]
    return [match for match in found if match is not None]


def load_holds(data_dir: Path, files: Mapping[str, str] = SERVE_FILES) -> dict[Cell, float]:
    """Each tour and surface's real hold rate, from files named by their SHA-256."""
    holds: dict[Cell, float] = {}
    for tour, digest in files.items():
        contents = (data_dir / "tennismylife-elo" / "files" / f"{digest}.csv").read_bytes()
        if hashlib.sha256(contents).hexdigest() != digest:
            raise ValueError(f"the stored {tour} serve file {digest[:8]} changed")
        for surface, hold in real_holds(csv.DictReader(contents.decode("utf-8-sig").splitlines())).items():
            holds[(tour, surface)] = hold
    return holds


def worker_pool() -> ProcessPoolExecutor:
    return ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2))


def in_cell(matches: list[LengthMatch], cell: Cell) -> np.ndarray:
    return np.array([m.cell == cell for m in matches])


def match_losses(matches: list[LengthMatch], holds: Mapping[Cell, float], pool: ProcessPoolExecutor) -> Losses:
    cells = sorted({m.cell for m in matches})
    priced = np.array([m.win_prob for m in matches])
    games = np.array([m.games for m in matches])
    settings = [
        (cell, Setting(holds[cell], scale, float(sd))) for cell in cells for scale, grid in GRIDS.items() for sd in grid
    ]
    tables = dict(zip(settings, pool.map(game_table, [setting for _, setting in settings], chunksize=4)))
    by_scale = {}
    for scale, grid in GRIDS.items():
        table = np.zeros((grid.size, len(matches)))
        for cell in cells:
            rows = in_cell(matches, cell)
            for i, sd in enumerate(grid):
                pmf = tables[(cell, Setting(holds[cell], scale, float(sd)))]
                table[i, rows] = game_log_loss(pmf, WIN_PROBS, priced[rows], games[rows])
        by_scale[scale] = table
    return Losses(np.array([m.tour for m in matches]), np.array([m.tournament for m in matches]), GRIDS, by_scale)


def model_means(
    name: str, values: Mapping[str, float], matches: list[LengthMatch], holds: Mapping[Cell, float],
    pool: ProcessPoolExecutor,
) -> dict[str, np.ndarray]:
    cells = sorted({m.cell for m in matches})
    priced = np.array([m.win_prob for m in matches])
    out = np.zeros((3, len(matches)))
    settings = [Setting(holds[cell], SCALE[name], values[cell[0]]) for cell in cells]
    for cell, means in zip(cells, pool.map(length_means, settings)):
        rows = in_cell(matches, cell)
        for k in range(3):
            out[k, rows] = np.interp(priced[rows], WIN_PROBS, means[k])
    return {"games": out[0], "sets": out[1], "tie_breaks": out[2]}


def _at_edge(name: str, values: Mapping[str, float]) -> bool:
    grid = GRIDS[SCALE[name]]
    return name != "A" and any(value in (float(grid[0]), float(grid[-1])) for value in values.values())


def run_fit(data_dir: Path) -> str:
    matches, holds = load_matches(data_dir), load_holds(data_dir)
    lines = [f"Match length fit, {SEASON} only: {len(matches)} matches"]
    lines.append("  real holds: " + ", ".join(
        f"{tour} {surface} {holds[(tour, surface)]:.3f}" for tour, surface in sorted({m.cell for m in matches})
    ))
    with worker_pool() as pool:
        losses = match_losses(matches, holds, pool)
        everyone = np.ones(len(matches), dtype=bool)
        fitted = {name: fit_candidate(name, losses, everyone) for name in CANDIDATES}
        scored = {name: cross_validated(name, losses) for name in CANDIDATES}
        lines.append(f"  {'':<3}{'scale':<13}{'ATP':>6}{'WTA':>6}{'CV loss':>10}{'vs A':>10}{'se':>9}")
        for name in CANDIDATES:
            difference, error = clustered_difference(scored[name] - scored["A"], losses.tournament)
            lines.append(
                f"  {name:<3}{SCALE[name]:<13}{fitted[name]['ATP']:>6.2f}{fitted[name]['WTA']:>6.2f}"
                f"{scored[name].mean():>10.4f}{difference:>+10.4f}{error:>9.4f}"
                + ("  AT GRID EDGE" if _at_edge(name, fitted[name]) else "")
            )
        chosen = choose(scored, losses.tournament)
        best = min(CANDIDATES, key=lambda name: float(scored[name].mean()))
        behind, error = clustered_difference(scored["C"] - scored[best], losses.tournament)
        lines.append(f"  best {best}; C minus best {behind:+.4f} (se {error:.4f}); chosen: {chosen or 'no correction'}")
        for name in CANDIDATES:
            lines.append(f"\n  {name} bias, model minus actual (in sample)")
            lines.append(f"  {'':<11}{'n':>6}{'games':>8}{'se':>6}{'sets':>8}{'tiebreaks':>11}")
            for row in bias_rows(matches, model_means(name, fitted[name], matches, holds, pool)):
                lines.append(
                    f"  {row.label:<11}{row.n:>6,}{row.games:>+8.2f}{row.games_se:>6.2f}"
                    f"{row.sets:>+8.3f}{row.tie_breaks:>+11.3f}"
                )
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fit the match-length set effect on 2022")
    parser.add_argument("--fit", action="store_true", required=True, help="fit and compare the four candidates")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="the folder holding both data sets")
    print(run_fit(parser.parse_args().data_dir))
