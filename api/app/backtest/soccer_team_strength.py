"""Soccer team-strength backtest harness (23e).

`--count` prints closing-price coverage, `--develop` picks the rating grid
point and fits the blend weights on 2022-23 and 2023-24, and `--score` scores
the frozen blend. Only `--score --holdout --season 2024` reads the holdout, once.

Usage:
  python -m app.backtest.soccer_team_strength --count
  python -m app.backtest.soccer_team_strength --develop
  python -m app.backtest.soccer_team_strength --score --season 2024 --holdout
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import log
from pathlib import Path

from app.backtest.soccer_closing_lines import DATA_DIR, ClosingRow, join_closing_rows, load_files, run_count
from app.core import soccer_rating_backtest as rule
from app.core.odds import devig_n_way
from app.core.outcome_blend import log_linear_pool
from app.core.soccer_rating import RatedMatch, replay
from app.core.soccer_rating_backtest import (
    DEVELOPMENT_SEASONS,
    GATE_SE,
    HOLDOUT_SEASON,
    MIN_HOLDOUT_MATCHES,
    OUTCOMES,
    SOCCER_RATING_FIRST_SEASON,
    SOCCER_RATING_VERSION,
    PoolFit,
    PoolRow,
    RatingParams,
    SoccerVerdict,
    development_gate,
    fit_pool_weights,
    paired_three_way_difference,
    rating_grid,
    soccer_adoption_verdict,
    three_way_log_loss,
)
from app.core.soccer_records import SoccerResult
from app.core.tennis_grading import PairedDifference

PREREGISTRATION_COMMIT = "632f6574c742fe4afff7415c0b221ad0d00d0d0d"
RULE_TEXT = (
    "Read the holdout only if the development fit gives b - 2 SE(b) > 0. Adopt only with >= "
    f"{MIN_HOLDOUT_MATCHES} holdout matches and a paired three-way log-loss difference (blend minus "
    "the de-vigged Pinnacle close) with mean + 2 SE < 0."
)
EARLY_SEASON_DAYS = 35
# More than this share of holdout rows disagreeing with the stored score stops the run before scoring.
MAX_HOLDOUT_MISMATCH_SHARE = 0.005

Triple = tuple[float, float, float]
GridRow = tuple[RatingParams, int, float]


@dataclass(frozen=True)
class Case:
    competition: str
    season: int
    season_day: int
    market: Triple
    model: Triple
    prices: Triple
    outcome: int


@dataclass(frozen=True)
class DevelopOutcome:
    grid_rows: list[GridRow]
    pick: RatingParams
    fit: PoolFit
    gate_passed: bool
    cases: list[Case]


@dataclass(frozen=True)
class ScoreOutcome:
    holdout: bool
    weights: tuple[float, float]
    cases: list[Case]
    difference: PairedDifference | None
    verdict: SoccerVerdict | None


def check_score_season(season: int, *, holdout: bool, holdout_spent: str | None) -> None:
    if holdout:
        if season != HOLDOUT_SEASON:
            raise ValueError(f"--holdout accepts season {HOLDOUT_SEASON} only")
        if holdout_spent is not None:
            raise ValueError(f"the holdout was read on {holdout_spent}; it is never read again")
        return
    if not SOCCER_RATING_FIRST_SEASON <= season <= max(DEVELOPMENT_SEASONS):
        raise ValueError(f"season {season} needs --holdout (2024 only) or is never read by 23e")


def _triple(values: Sequence[float]) -> Triple:
    return float(values[0]), float(values[1]), float(values[2])


def build_cases(rated: Iterable[RatedMatch], closing: Iterable[ClosingRow]) -> list[Case]:
    """Rated matches that have a full Pinnacle close, joined on competition, season and both teams."""
    prices = {
        (r.competition, r.season, r.home_id, r.away_id): r.close for r in closing if r.close is not None
    }
    cases = []
    for match in rated:
        close = prices.get((match.competition, match.season, match.home_team, match.away_team))
        if close is None:
            continue
        market = _triple(devig_n_way([1 / price for price in close]))
        cases.append(Case(match.competition, match.season, match.season_day, market, match.probs, close, match.outcome))
    return cases


def _mean_loss(probs: Iterable[Sequence[float]], outcomes: Iterable[int]) -> float:
    losses = [three_way_log_loss(p, o) for p, o in zip(probs, outcomes)]
    return sum(losses) / len(losses)


def pick_grid_point(rows: Sequence[GridRow]) -> RatingParams:
    """Lowest rating-alone loss; `min` keeps the first of equal values, which is the earlier grid point."""
    return min(rows, key=lambda row: row[2])[0]


def _pooled(case: Case, weights: tuple[float, float]) -> Triple:
    return _triple(log_linear_pool(case.market, case.model, weights[0], weights[1]))


def develop(results: Sequence[SoccerResult], closing: Sequence[ClosingRow], grid: Sequence[RatingParams]) -> DevelopOutcome:
    if any(r.season > max(DEVELOPMENT_SEASONS) for r in results) or any(r.season > max(DEVELOPMENT_SEASONS) for r in closing):
        raise ValueError("development reads only seasons up to 2023-24")
    grid_rows: list[GridRow] = []
    cases_by_point: dict[RatingParams, list[Case]] = {}
    for params in grid:
        cases = build_cases(replay(results, params, DEVELOPMENT_SEASONS), closing)
        cases_by_point[params] = cases
        grid_rows.append((params, len(cases), _mean_loss((c.model for c in cases), (c.outcome for c in cases))))
    pick = pick_grid_point(grid_rows)
    cases = cases_by_point[pick]
    fit = fit_pool_weights([PoolRow(c.market, c.model, c.outcome) for c in cases])
    return DevelopOutcome(grid_rows, pick, fit, development_gate(fit.model_weight, fit.model_se), cases)


def score(cases: Sequence[Case], weights: tuple[float, float], *, holdout: bool) -> ScoreOutcome:
    if holdout and len(cases) < MIN_HOLDOUT_MATCHES:
        return ScoreOutcome(holdout, weights, list(cases), None, soccer_adoption_verdict(True, len(cases), None))
    difference = paired_three_way_difference(
        [_pooled(c, weights) for c in cases], [c.market for c in cases], [c.outcome for c in cases],
    )
    verdict = soccer_adoption_verdict(True, len(cases), difference) if holdout else None
    return ScoreOutcome(holdout, weights, list(cases), difference, verdict)


def _brier(probs: Sequence[float], outcome: int) -> float:
    return sum((p - (1.0 if i == outcome else 0.0)) ** 2 for i, p in enumerate(probs))


def _arms(cases: Sequence[Case], weights: tuple[float, float]) -> dict[str, list[Triple]]:
    return {
        "close": [c.market for c in cases],
        "rating": [c.model for c in cases],
        "blend": [_pooled(c, weights) for c in cases],
    }


def _loss_line(label: str, cases: Sequence[Case], weights: tuple[float, float]) -> str:
    outcomes = [c.outcome for c in cases]
    losses = {name: _mean_loss(probs, outcomes) for name, probs in _arms(cases, weights).items()}
    return (
        f"  {label:<22}{len(cases):>7}  close {losses['close']:.4f}  rating {losses['rating']:.4f}  "
        f"blend {losses['blend']:.4f}  blend-close {losses['blend'] - losses['close']:+.4f}"
    )


def _roi_line(cases: Sequence[Case], weights: tuple[float, float]) -> str:
    bets = profit = 0.0
    for case in cases:
        for i, (p, price) in enumerate(zip(_pooled(case, weights), case.prices)):
            if p * price > 1:
                bets += 1
                profit += price - 1 if i == case.outcome else -1
    roi = profit / bets if bets else 0.0
    return f"  flat-stake ROI at the close, blend edge > 0: {int(bets)} bets, ROI {roi:+.2%}"


def context_lines(cases: Sequence[Case], weights: tuple[float, float]) -> list[str]:
    """Context only, never decisive: per league, early season, Brier, calibration and ROI."""
    lines = ["Context (never decisive): mean three-way log loss", _loss_line("all", cases, weights)]
    by_league: dict[str, list[Case]] = defaultdict(list)
    for case in cases:
        by_league[case.competition].append(case)
    lines += [_loss_line(league, by_league[league], weights) for league in sorted(by_league)]
    early = [c for c in cases if c.season_day < EARLY_SEASON_DAYS]
    if early:
        lines.append(_loss_line("first five weeks", early, weights))
    arms = _arms(cases, weights)
    lines.append("  Brier: " + ", ".join(
        f"{name} {sum(_brier(p, c.outcome) for p, c in zip(probs, cases)) / len(cases):.4f}"
        for name, probs in arms.items()
    ))
    lines.append("  calibration (mean predicted vs actual rate):")
    for i, outcome in enumerate(OUTCOMES):
        actual = sum(1 for c in cases if c.outcome == i) / len(cases)
        predicted = ", ".join(f"{name} {sum(p[i] for p in probs) / len(cases):.4f}" for name, probs in arms.items())
        lines.append(f"    {outcome:<5} actual {actual:.4f}; {predicted}")
    lines.append(_roi_line(cases, weights))
    return lines


def _header(title: str) -> list[str]:
    return [title, f"Version {SOCCER_RATING_VERSION}. Pre-registered in commit {PREREGISTRATION_COMMIT}.", RULE_TEXT]


def develop_report(outcome: DevelopOutcome) -> str:
    lines = _header("Soccer team-strength backtest, development (2022-23 and 2023-24; ratings from 2021-22)")
    lines.append("Grid: mean three-way log loss of the rating alone (k, carry, promoted offset, rho)")
    for params, n, loss in outcome.grid_rows:
        lines.append(f"  {params.k:.2f} {params.carry:.1f} {params.promoted_offset:.2f} {params.rho:+.2f}  n {n}  {loss:.5f}")
    p, fit = outcome.pick, outcome.fit
    lines.append(f"Pick: k {p.k}, carry {p.carry}, promoted offset {p.promoted_offset}, rho {p.rho}")
    lines.append(
        f"Fit (n {fit.n}): market weight a {fit.market_weight:.4f} (SE {fit.market_se:.4f}), "
        f"model weight b {fit.model_weight:.4f} (SE {fit.model_se:.4f})"
    )
    lines.append(
        f"Development gate b - {GATE_SE:g} SE = {fit.model_weight - GATE_SE * fit.model_se:+.4f}: "
        + ("passed, the holdout may be read once" if outcome.gate_passed else "failed, verdict 'no candidate'; the holdout is never read")
    )
    lines.append("IN-SAMPLE: the weights were fitted on these matches, so the losses below are not a verdict.")
    lines += context_lines(outcome.cases, (fit.market_weight, fit.model_weight))
    return "\n".join(lines)


def score_report(outcome: ScoreOutcome, *, mismatches: int, joined: int) -> str:
    seasons = sorted({c.season for c in outcome.cases})
    label = "HOLDOUT" if outcome.holdout else "IN-SAMPLE (development season; not a verdict)"
    lines = _header(f"Soccer team-strength backtest, score {seasons} {label}")
    lines.append(f"Frozen weights: a {outcome.weights[0]:.4f}, b {outcome.weights[1]:.4f}")
    lines.append(f"Stored score mismatches: {mismatches} of {joined} joined rows")
    lines.append(f"Scored matches: {len(outcome.cases)}")
    if outcome.difference is not None:
        d = outcome.difference
        se = d.standard_error if d.standard_error is not None else float("nan")
        lines.append(f"Blend minus close, paired log loss: mean {d.mean:+.5f}, SE {se:.5f}, mean + 2 SE {d.mean + GATE_SE * se:+.5f}")
    if outcome.verdict is not None:
        lines.append(f"Verdict: {outcome.verdict}")
    if outcome.difference is not None:
        lines += context_lines(outcome.cases, outcome.weights)
    return "\n".join(lines)


def frozen_blend() -> tuple[RatingParams, tuple[float, float]]:
    if rule.SOCCER_DEVELOPMENT_GATE_PASSED is False:
        raise ValueError("the development gate failed: verdict 'no candidate', nothing to score")
    if rule.SOCCER_RATING_PARAMS is None or rule.SOCCER_POOL_WEIGHTS is None:
        raise ValueError("run --develop and freeze its pick and weights before scoring")
    return rule.SOCCER_RATING_PARAMS, rule.SOCCER_POOL_WEIGHTS


async def _results(seasons: Sequence[int]) -> list[SoccerResult]:
    from sqlalchemy import text

    from app.db.pool import SessionLocal
    from app.repositories.soccer_slate import get_final_results

    if min(seasons) < SOCCER_RATING_FIRST_SEASON:
        raise ValueError("results reads start at the history floor")
    async with SessionLocal() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        return await get_final_results(db, seasons)


def _closing(data_dir: Path, seasons: Sequence[int]) -> list[ClosingRow]:
    return [row for _, rows, _ in load_files(data_dir, seasons).values() for row in rows]


async def _develop(data_dir: Path) -> None:
    seasons = tuple(range(SOCCER_RATING_FIRST_SEASON, max(DEVELOPMENT_SEASONS) + 1))
    print(f"Seasons queried: results {seasons}, closing {DEVELOPMENT_SEASONS}")
    outcome = develop(await _results(seasons), _closing(data_dir, DEVELOPMENT_SEASONS), rating_grid())
    print(develop_report(outcome))


async def score_command(data_dir: Path, season: int, holdout: bool) -> None:
    # Checked here as well as in argument parsing, so no caller can reach a second holdout read.
    check_score_season(season, holdout=holdout, holdout_spent=rule.HOLDOUT_SPENT)
    params, weights = frozen_blend()
    seasons = tuple(range(SOCCER_RATING_FIRST_SEASON, season + 1))
    print(f"Seasons queried: results {seasons}, closing ({season},)")
    results = await _results(seasons)
    closing = _closing(data_dir, (season,))
    joined = join_closing_rows(closing, results)
    mismatches = len(joined.score_mismatches)
    if holdout and mismatches > MAX_HOLDOUT_MISMATCH_SHARE * len(joined.matched):
        print(f"Stopped before scoring: {mismatches} of {len(joined.matched)} holdout rows disagree with the stored score")
        return
    cases = build_cases(replay(results, params, (season,)), closing)
    print(score_report(score(cases, weights, holdout=holdout), mismatches=mismatches, joined=len(joined.matched)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Soccer team-strength backtest (23e)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--count", action="store_true")
    mode.add_argument("--develop", action="store_true")
    mode.add_argument("--score", action="store_true")
    parser.add_argument("--season", type=int, default=max(DEVELOPMENT_SEASONS))
    parser.add_argument("--holdout", action="store_true", help=f"allow the one read of {HOLDOUT_SEASON}")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    if args.holdout and not args.score:
        parser.error("--holdout applies to --score only")
    if args.score:
        try:
            check_score_season(args.season, holdout=args.holdout, holdout_spent=rule.HOLDOUT_SPENT)
            frozen_blend()
        except ValueError as error:
            parser.error(str(error))
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    if args.count:
        asyncio.run(run_count(args.data_dir))
    elif args.develop:
        asyncio.run(_develop(args.data_dir))
    else:
        asyncio.run(score_command(args.data_dir, args.season, args.holdout))
