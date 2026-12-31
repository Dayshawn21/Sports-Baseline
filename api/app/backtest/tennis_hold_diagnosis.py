"""Why the match simulation's solved holds differ from played ones.

Read-only, run as `python -m app.backtest.tennis_match_sim --holds` on the
matches `--level` reads. The variants and the reading of them were fixed in the
tennis-sim-tiebreaks spec before the run: each starts from the exact tiebreak
and changes one thing, and none is added after seeing the table.

Two details the spec left open, also settled before the run: `Unclamped` is
read against the same tour's played rate as every other row, and breaks are per
player over matches where both box scores joined.
"""
from __future__ import annotations

import asyncio
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

from app.backtest.tennis_match_sim import LEVEL_THRESHOLDS, LevelMatch, load_level_matches
from app.core.box_score_join import BoxScoreCandidate
from app.core.odds import american_to_prob, devig_two_way
from app.core.prop_settlement import parse_sets
from app.core.tennis_match_chain import SET_EFFECT_SD, HoldSolution, solve_holds
from app.core.tennis_match_sim import MatchDraws, simulate_match
from app.repositories.matches import MarketTotal

VARIANTS = ("Base", "Even price", "No set effect", "Unclamped", "Played level")
_CAUSE_VARIANTS = ("Even price", "No set effect", "Unclamped")
HOLDS_AGREE = 0.02
GAP_CLOSED = 0.5


@dataclass(frozen=True)
class PlayedCounts:
    games: int
    sets: int
    tie_breaks: int
    service_games: int
    breaks: int | None
    """Both players' breaks, or None unless both box scores give them."""


@dataclass(frozen=True)
class HoldSim:
    solution: HoldSolution
    draws: MatchDraws


@dataclass(frozen=True)
class HoldSample:
    tour: str
    solved_hold: float
    clamped: bool
    games_bias: float
    sets_bias: float
    tie_break_bias: float
    breaks_bias: float | None


@dataclass(frozen=True)
class VariantRow:
    variant: str
    tour: str
    n: int
    solved_hold: float
    played_hold: float
    clamped_share: float
    games_bias: float
    sets_bias: float
    breaks_bias: float | None
    tie_break_bias: float

    @property
    def hold_gap(self) -> float:
        return self.solved_hold - self.played_hold


def played_counts(score: str, boxes: list[BoxScoreCandidate | None]) -> PlayedCounts:
    sets = parse_sets(score)
    games = sum(a + b for a, b in sets)
    tie_breaks = sum({a, b} == {6, 7} for a, b in sets)
    converted = [box.break_points_converted if box is not None else None for box in boxes]
    known = [count for count in converted if count is not None]
    breaks = sum(known) if len(known) == 2 else None
    return PlayedCounts(games, len(sets), tie_breaks, games - tie_breaks, breaks)


def played_hold(counts: list[PlayedCounts]) -> float:
    joined = [(c.breaks, c.service_games) for c in counts if c.breaks is not None]
    return 1.0 - sum(breaks for breaks, _ in joined) / sum(games for _, games in joined)


def simulate_variant(
    variant: str, *, win_prob: float, best_of: int, total_line: float, p_over: float, played_level: float, seed: int,
) -> HoldSim:
    effect_sd = 0.0 if variant == "No set effect" else SET_EFFECT_SD
    if variant == "Played level":
        solution = solve_holds(win_prob, best_of, stats_level=played_level, tiebreak="exact")
    else:
        solution = solve_holds(
            win_prob, best_of, total_line=total_line, p_over=0.5 if variant == "Even price" else p_over,
            effect_sd=effect_sd, tiebreak="exact",
        )
    # Ace and double-fault rates touch nothing this check reads.
    draws = simulate_match(
        solution.hold_a, solution.hold_b, best_of, 0.0, 0.0, 0.0, 0.0,
        seed=seed, effect_sd=effect_sd, tiebreak="exact",
    )
    return HoldSim(solution, draws)


def hold_sample(tour: str, sim: HoldSim, played: PlayedCounts) -> HoldSample:
    draws, solution = sim.draws, sim.solution
    breaks_bias = None
    if played.breaks is not None:
        breaks_bias = (float(draws.breaks.sum(axis=0).mean()) - played.breaks) / 2.0
    return HoldSample(
        tour, (solution.hold_a + solution.hold_b) / 2.0, solution.clamped,
        float(draws.total_games.mean()) - played.games,
        float(draws.sets_won.sum(axis=0).mean()) - played.sets,
        float(draws.tie_breaks.mean()) - played.tie_breaks,
        breaks_bias,
    )


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def variant_row(variant: str, tour: str, samples: list[HoldSample], played: float) -> VariantRow:
    """One variant's averages for a tour; `samples` are Base's for `Unclamped`."""
    rows = [s for s in samples if s.tour == tour and not (variant == "Unclamped" and s.clamped)]
    breaks = [s.breaks_bias for s in rows if s.breaks_bias is not None]
    return VariantRow(
        variant, tour, len(rows), _mean([s.solved_hold for s in rows]), played,
        _mean([float(s.clamped) for s in rows]), _mean([s.games_bias for s in rows]),
        _mean([s.sets_bias for s in rows]), _mean(breaks) if breaks else None,
        _mean([s.tie_break_bias for s in rows]),
    )


def finding(rows: list[VariantRow]) -> str:
    """The spec's reading of one tour's rows."""
    by_variant = {row.variant: row for row in rows}
    base, played = by_variant["Base"], by_variant["Played level"]
    if abs(base.hold_gap) <= HOLDS_AGREE:
        return f"{base.tour}: solved and played holds agree within {HOLDS_AGREE:.2f}, so the holds are not the problem"
    causes = [
        name for name in _CAUSE_VARIANTS
        if abs(by_variant[name].hold_gap) <= (1.0 - GAP_CLOSED) * abs(base.hold_gap)
        and abs(by_variant[name].games_bias) <= abs(base.games_bias)
    ]
    if causes:
        return f"{base.tour}: cause: {', '.join(causes)}"
    near = abs(played.games_bias) <= LEVEL_THRESHOLDS["total_games"]
    where = "book-total target" if near else "simulated match structure"
    return (
        f"{base.tour}: no single cause; Played level misses total games by {played.games_bias:+.2f}, "
        f"so look at the {where}"
    )


def diagnosis_report(rows: list[VariantRow], unfinished: int) -> str:
    lines = [
        f"Hold diagnosis, exact tiebreak ({unfinished} unfinished matches left out); biases are model minus actual",
        f"  {'variant':<15}{'tour':<5}{'n':>5}{'solved':>8}{'played':>8}{'gap':>8}{'clamped':>9}"
        f"{'games':>8}{'sets':>7}{'breaks':>8}{'tiebreaks':>11}",
    ]
    for row in rows:
        breaks = f"{row.breaks_bias:+.2f}" if row.breaks_bias is not None else "n/a"
        lines.append(
            f"  {row.variant:<15}{row.tour:<5}{row.n:>5}{row.solved_hold:>8.3f}{row.played_hold:>8.3f}"
            f"{row.hold_gap:>+8.3f}{row.clamped_share:>9.1%}{row.games_bias:>+8.2f}{row.sets_bias:>+7.2f}"
            f"{breaks:>8}{row.tie_break_bias:>+11.2f}"
        )
    tours = sorted({row.tour for row in rows})
    return "\n".join([*lines, *(finding([row for row in rows if row.tour == tour]) for tour in tours)])


@dataclass(frozen=True)
class _Task:
    item: LevelMatch
    counts: PlayedCounts
    played_level: float


def _match_samples(task: _Task) -> dict[str, HoldSample]:
    match = task.item.match
    win_prob, _ = devig_two_way(american_to_prob(match.p1_odds), american_to_prob(match.p2_odds))
    total = MarketTotal(match.total_line, match.over_odds, match.under_odds)
    samples = {}
    for variant in VARIANTS:
        if variant == "Unclamped":
            continue
        sim = simulate_variant(
            variant, win_prob=win_prob, best_of=match.best_of or 3, total_line=total.line,
            p_over=total.p_over if total.p_over is not None else 0.5,
            played_level=task.played_level, seed=match.match_id,
        )
        samples[variant] = hold_sample(match.tour, sim, task.counts)
    samples["Unclamped"] = samples["Base"]
    return samples


def run_holds() -> str:
    items, unfinished = asyncio.run(load_level_matches())
    counts = [played_counts(item.match.score, list(item.boxes.values())) for item in items]
    tours = sorted({item.match.tour for item in items})
    played = {tour: played_hold([c for i, c in zip(items, counts) if i.match.tour == tour]) for tour in tours}
    tasks = [_Task(item, count, played[item.match.tour]) for item, count in zip(items, counts)]
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as pool:
        results = list(pool.map(_match_samples, tasks, chunksize=8))
    rows = [
        variant_row(variant, tour, [result[variant] for result in results], played[tour])
        for tour in tours for variant in VARIANTS
    ]
    return diagnosis_report(rows, unfinished)
