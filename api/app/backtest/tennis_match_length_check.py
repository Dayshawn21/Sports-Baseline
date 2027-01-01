"""The one-time 2021 test of the match-length correction chosen on 2022.

The rule is pre-registered in `docs/tennis-match-length-plan.md`; condition 1
was amended (D5) before any 2021 match length was read. Candidate C passes only
if all three conditions in `judge` hold.

`--score` runs once, ever. The stored files are verified and the whole model
side is computed first; `score.txt` is then reserved before the first 2021 score
is read, so its presence, finished or not, refuses another run. The default and
`--rehearse` modes never read a 2021 score: the first checks that the files can
be scored, the second runs the same steps on 2022, which C was fitted on.

Data: Valuebetennis open data (https://www.valuebetennis.com), CC BY 4.0, and
the stored TennisMyLife season files.

Run from api/: python -m app.backtest.tennis_match_length_check
[--rehearse | --score] [--data-dir DIR]
"""
from __future__ import annotations

import argparse
import hashlib
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.backtest.tennis_match_length import (
    CATEGORIES, CURRENT_SD, DATA_DIR, SCALE, SEASON, SERVE_FILES, WIN_PROBS, Cell, LengthMatch, Setting,
    clustered_difference, game_log_loss, game_table, in_cell, length_errors, length_means, load_holds, load_matches,
    odds_path, parse_matches, season_rows, worker_pool,
)
from app.core.valuebetennis import MAIN_DRAW_FIRST_ROUND, parse_row

CHECK_VERSION = "match-length-2021-v1"
TEST_SEASON = 2021
CHOSEN = "C"
VALUES = {"A": CURRENT_SD, CHOSEN: 0.80}
STANDARD_ERRORS = 2.0
BIAS_LIMITS = {"games": 0.25, "sets": 0.05, "tie_breaks": 0.05}
TOURS = ("ATP", "WTA")
# Their 2021 final sets were not decided by a tiebreak at 6-6.
EXCLUDED = frozenset({"WTA French Open - Paris", "WTA Wimbledon - London"})
ODDS_FILE_SHA256 = "818f722eecdfdfd4f7c1f0020623334755b44678a7a931888fa27e2005d51d34"
TEST_SERVE_FILES = {
    "ATP": "8acace297dfebc484294d600be19a0fe76f24682f33c44fd6f584f8b5bdc4dae",
    "WTA": "086cfe065bb55ad7537b13bde1e6ee8fc6400b5cc2ecb274dedab5d9f595543b",
}
REPORT_PATH = DATA_DIR / "tennis-match-length" / "score.txt"

Models = Mapping[tuple[str, Cell], tuple[np.ndarray, np.ndarray]]
"""(candidate, cell) to its total-games table and its (games, sets, tiebreaks) means, by win prob"""


@dataclass(frozen=True)
class Evidence:
    tour: np.ndarray
    tournament: np.ndarray
    loss_gap: np.ndarray
    """Each match's total-games log loss, C minus A."""
    errors: Mapping[str, Mapping[str, np.ndarray]]
    """Candidate to statistic to each match's model minus actual."""


@dataclass(frozen=True)
class Condition:
    passed: bool
    text: str


def is_included(match: LengthMatch) -> bool:
    return match.tournament not in EXCLUDED


def bias_limit(stat: str, error: float) -> float:
    return max(BIAS_LIMITS[stat], STANDARD_ERRORS * error)


def _tour_summary(evidence: Evidence, values: np.ndarray, tour: str) -> tuple[float, float]:
    rows = evidence.tour == tour
    return clustered_difference(values[rows], evidence.tournament[rows])


def judge(evidence: Evidence) -> list[Condition]:
    """The plan's three conditions, in order."""
    gap, gap_se = clustered_difference(evidence.loss_gap, evidence.tournament)
    bias = {
        name: float(np.mean([abs(_tour_summary(evidence, errors["games"], tour)[0]) for tour in TOURS]))
        for name, errors in evidence.errors.items()
    }
    first = Condition(
        gap <= STANDARD_ERRORS * gap_se and bias[CHOSEN] < bias["A"],
        f"loss C minus A {gap:+.4f} (se {gap_se:.4f}); average games bias C {bias[CHOSEN]:.3f}, A {bias['A']:.3f}",
    )

    tours = {tour: _tour_summary(evidence, evidence.loss_gap, tour) for tour in TOURS}
    second = Condition(
        all(mean <= STANDARD_ERRORS * error for mean, error in tours.values()),
        "loss C minus A " + ", ".join(f"{tour} {mean:+.4f} (se {error:.4f})" for tour, (mean, error) in tours.items()),
    )

    within, parts = True, []
    for tour in TOURS:
        for stat in BIAS_LIMITS:
            mean, error = _tour_summary(evidence, evidence.errors[CHOSEN][stat], tour)
            limit = bias_limit(stat, error)
            within = within and abs(mean) <= limit
            parts.append(f"{tour} {stat} {mean:+.3f} (limit {limit:.3f})")
    return [first, second, Condition(within, "bias of C: " + ", ".join(parts))]


def build_models(holds: Mapping[Cell, float]) -> Models:
    keys = [(name, cell) for name in VALUES for cell in sorted(holds)]
    settings = [Setting(holds[cell], SCALE[name], VALUES[name]) for name, cell in keys]
    with worker_pool() as pool:
        tables, means = pool.map(game_table, settings), pool.map(length_means, settings)
        return dict(zip(keys, zip(tables, means)))


def gather(matches: list[LengthMatch], models: Models) -> Evidence:
    priced = np.array([m.win_prob for m in matches])
    games = np.array([m.games for m in matches])
    loss = {name: np.zeros(len(matches)) for name in VALUES}
    model = {name: np.zeros((3, len(matches))) for name in VALUES}
    for cell in sorted({m.cell for m in matches}):
        rows = in_cell(matches, cell)
        for name in VALUES:
            table, means = models[(name, cell)]
            loss[name][rows] = game_log_loss(table, WIN_PROBS, priced[rows], games[rows])
            for k in range(3):
                model[name][k, rows] = np.interp(priced[rows], WIN_PROBS, means[k])
    return Evidence(
        np.array([m.tour for m in matches]), np.array([m.tournament for m in matches]), loss[CHOSEN] - loss["A"],
        {name: length_errors(matches, dict(zip(("games", "sets", "tie_breaks"), model[name]))) for name in VALUES},
    )


def score_lines(matches: list[LengthMatch], models: Models) -> list[str]:
    counts = Counter(m.tour for m in matches)
    conditions = judge(gather(matches, models))
    return [
        f"  {len(matches)} matches: " + ", ".join(f"{tour} {counts[tour]}" for tour in TOURS),
        *(f"  {i}. {'PASS' if c.passed else 'FAIL'}  {c.text}" for i, c in enumerate(conditions, 1)),
        f"  VERDICT: {'PASS' if all(c.passed for c in conditions) else 'FAIL'}",
    ]


def verify_files(data_dir: Path) -> bytes:
    """The registered season's bytes, once every match is known to have a model cell. Scores are blanked.

    Callers score these bytes, never the path again, so the file cannot change in between.
    """
    contents = odds_path(data_dir, TEST_SEASON).read_bytes()
    if hashlib.sha256(contents).hexdigest() != ODDS_FILE_SHA256:
        raise ValueError(f"the stored {TEST_SEASON} odds file changed")
    missing = set(possible_cells(contents)) - set(load_holds(data_dir, TEST_SERVE_FILES))
    if missing:
        raise ValueError(f"no hold rate for {sorted(missing)}")
    return contents


def possible_cells(contents: bytes) -> Counter[Cell]:
    """Priced main-draw best-of-3 matches by tour and surface, including unfinished ones."""
    cells: Counter[Cell] = Counter()
    for row in season_rows(contents, TEST_SEASON):
        match = parse_row({**row, "score": ""})
        if (
            match is not None and match.category in CATEGORIES
            and match.round_code >= MAIN_DRAW_FIRST_ROUND and match.best_of == 3 and match.surface is not None
            and match.p1_open is not None and match.p2_open is not None
            and f"{match.tour} {match.tournament}" not in EXCLUDED
        ):
            cells[(match.tour, match.surface)] += 1
    return cells


def prepare(data_dir: Path) -> Models:
    return build_models(load_holds(data_dir, TEST_SERVE_FILES))


def load_test_matches(contents: bytes) -> list[LengthMatch]:
    return [match for match in parse_matches(contents, TEST_SEASON) if is_included(match)]


def score_once(data_dir: Path, path: Path = REPORT_PATH) -> str:
    already = SystemExit(f"{CHECK_VERSION} was already scored or reserved; see {path}")
    if path.exists():
        raise already
    contents = verify_files(data_dir)
    models = prepare(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = path.open("x", encoding="utf-8", newline="\n")
    except FileExistsError:
        raise already from None
    with handle:
        reserved = (
            f"RESERVED {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC before any {TEST_SEASON} score was read: "
            f"{CHECK_VERSION}, odds file SHA-256 {ODDS_FILE_SHA256}\n"
        )
        handle.write(reserved)
        handle.flush()
        report = "\n".join(score_lines(load_test_matches(contents), models)) + "\n"
        handle.write(report)
    return reserved + report


def readiness(data_dir: Path, path: Path = REPORT_PATH) -> str:
    cells = possible_cells(verify_files(data_dir))
    holds = load_holds(data_dir, TEST_SERVE_FILES)
    lines = [f"{CHECK_VERSION}: {'already scored or reserved' if path.exists() else 'not run'}; no score was read"]
    lines.append(f"  at most {sum(cells.values())} matches, before unfinished ones are dropped")
    lines += [f"  {tour} {surface:<6} {n:>5}  hold {holds[(tour, surface)]:.3f}" for (tour, surface), n in sorted(cells.items())]
    return "\n".join(lines) + "\n"


def rehearse(data_dir: Path) -> str:
    models = build_models(load_holds(data_dir, SERVE_FILES))
    return "\n".join([
        f"REHEARSAL on {SEASON}, the season C was fitted on: not evidence", *score_lines(load_matches(data_dir), models),
    ]) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=f"One-time {TEST_SEASON} test {CHECK_VERSION}")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rehearse", action="store_true", help=f"run the same steps on {SEASON}")
    mode.add_argument("--score", action="store_true", help=f"read {TEST_SEASON} and give the verdict; runs once, ever")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="the folder holding both data sets")
    args = parser.parse_args()
    run = score_once if args.score else rehearse if args.rehearse else readiness
    print(run(args.data_dir), end="")


if __name__ == "__main__":
    main()
