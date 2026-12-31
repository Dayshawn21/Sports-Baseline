"""One-time check: is our computed ELO good enough to replace TennisAbstract's?

The rule is pre-registered in app/core/tennis_own_elo_check.py. Both sides are
rebuilt with today's served code, because stored 2026 predictions span retired
models. Neither side sees a rating or result later than the day of the match's last
pre-start prediction.

The default run prints counts only. It replays earlier results into ratings but reads
no sample match's outcome against a forecast. `--score` does, once: the report is
saved before it is shown, and a saved report refuses another run.

Run from api/: python -m app.backtest.tennis_own_elo_check [--score]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timezone
from pathlib import Path
from typing import Protocol

from app.core.tennis_grading import PairedDifference, calibration_bins
from app.core.tennis_own_elo_check import (
    CHECK_VERSION, FIRST_DAY, GROUPS, LAST_DAY, MAX_LIST_AGE_DAYS, MIN_PRIOR_MATCHES, STANDARD_ERRORS, WTA_GUARD,
    ScoredCase, decide, difference,
)
from app.ml.asof_features import HistoryIndex
from app.ml.elo_history import EloIndex
from app.repositories.matches import Match
from app.repositories.players import Player, PlayerElo
from app.repositories.predictions import MatchResult, OwnEloCheckRow
from app.services.tennis.ensemble import EnsembleInput, blend, elo_is_unreliable
from app.services.tennis.feature_builder import build_features
from app.services.tennis.history_cache import asof_features
from app.services.tennis.predictor import _elo_probability

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
REPORT_PATH = Path(__file__).resolve().parents[2] / "data" / "tennis-own-elo" / "score.txt"
TOURS = ("ATP", "WTA", "CHALLENGER")
MODEL_TOURS = ("ATP", "WTA")
STORED_TOLERANCE = 0.005


class Registry(Protocol):
    def predict_ml(self, tour: str | None, features: Mapping[str, float | None]) -> float | None: ...
    def get_ml_version(self, tour: str | None) -> str | None: ...


@dataclass(frozen=True)
class SampleCase:
    match_id: int
    tour: str
    market: float | None
    own: float | None
    incumbent: float | None
    own_no_odds: float
    incumbent_no_odds: float
    incumbent_elo: float
    stored_elo: float | None
    predicted_early: bool
    """The last prediction was made on an earlier UTC day than the match."""


@dataclass(frozen=True)
class OwnOnlyCase:
    """A priced match we can rate and TennisAbstract cannot: context, never decisive."""
    match_id: int
    tour: str
    market: float
    own: float


@dataclass
class Sample:
    cases: list[SampleCase] = field(default_factory=list)
    own_only: list[OwnOnlyCase] = field(default_factory=list)
    left_out: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))


@dataclass(frozen=True)
class _Forecast:
    elo: float
    served: float | None
    no_odds: float


def market_only(tour: str, market: float) -> float:
    """What is served when the ELO is missing or gated."""
    return blend(EnsembleInput(tour=tour, elo_prob=None, ml_prob=None, market_prob=market)).p1_win_prob  # type: ignore[union-attr]


def own_rating(elo: EloIndex, player_id: int, day: date) -> PlayerElo | None:
    overall = elo.rating(player_id, day)
    if overall is None:
        return None
    hard, clay, grass = (elo.surface_rating(player_id, s, day) for s in ("hard", "clay", "grass"))
    return PlayerElo(player_id, day, overall, hard, clay, grass)


class _Lists:
    """TennisAbstract's published ratings, as of a day."""

    def __init__(self, snapshots: Sequence[PlayerElo]) -> None:
        self._by_player: dict[int, list[PlayerElo]] = defaultdict(list)
        for s in sorted(snapshots, key=lambda s: s.as_of_date):
            if s.elo:
                self._by_player[s.player_id].append(s)

    def rating(self, player_id: int, day: date) -> PlayerElo | None:
        lists = self._by_player.get(player_id, [])
        cut = bisect_right(lists, day, key=lambda s: s.as_of_date)
        return lists[cut - 1] if cut else None


def _forecast(
    registry: Registry, match: Match, players: Mapping[int, Player], ratings: tuple[PlayerElo, PlayerElo],
    asof: dict[str, float | None], market: float | None, prior: int,
) -> _Forecast:
    features, _ = build_features(match, players[match.p1_id], players[match.p2_id], *ratings,
                                 None, None, None, None, 0, 0, 0, 0, asof=asof)
    elo = _elo_probability(features)
    ml = registry.predict_ml(match.tour, features)

    def served(price: float | None) -> float:
        result = blend(EnsembleInput(tour=match.tour, elo_prob=elo, ml_prob=ml, market_prob=price,
                                     elo_unreliable=elo_is_unreliable(elo, price, prior)))
        return result.p1_win_prob  # type: ignore[union-attr]

    return _Forecast(elo, None if market is None else served(market), served(None))


def build_sample(
    rows: Sequence[OwnEloCheckRow], history: HistoryIndex, elo: EloIndex, snapshots: Sequence[PlayerElo],
    players: Mapping[int, Player], registry: Registry,
) -> Sample:
    if any(registry.get_ml_version(tour) is None for tour in MODEL_TOURS):
        raise ValueError("The logistic model is missing, so the no-odds forecast would not be the served one")
    lists, sample = _Lists(snapshots), Sample()
    for row in rows:
        left_out = sample.left_out[row.tour]
        predicted_on = row.generated_at.astimezone(timezone.utc).date()
        day = min(row.match_date, predicted_on)
        prior = min(len(history.prior(pid, day)) for pid in (row.p1_id, row.p2_id))
        if prior < MIN_PRIOR_MATCHES:
            left_out[f"under {MIN_PRIOR_MATCHES} earlier results"] += 1
            continue
        match = Match(
            id=row.match_id, match_key="", match_date=row.match_date, start_utc=row.start_utc, tour=row.tour,
            surface=row.surface, tournament=None, round=None, best_of=None, p1_id=row.p1_id, p2_id=row.p2_id,
            p1_rank=None, p2_rank=None, winner_id=None, status="scheduled", sofascore_id=None,
        )
        # One set of form and logistic inputs for both sides, so only the served ELO differs.
        asof = asof_features(history, elo, replace(match, match_date=day))
        own_pair = tuple(own_rating(elo, pid, day) for pid in (row.p1_id, row.p2_id))
        own = _forecast(registry, match, players, own_pair, asof, row.market_prob, prior)  # type: ignore[arg-type]
        listed = tuple(lists.rating(pid, day) for pid in (row.p1_id, row.p2_id))
        if None in listed:
            left_out["no TennisAbstract rating"] += 1
            if own.served is not None:
                sample.own_only.append(OwnOnlyCase(row.match_id, row.tour, row.market_prob, own.served))  # type: ignore[arg-type]
            continue
        if any((day - s.as_of_date).days > MAX_LIST_AGE_DAYS for s in listed):  # type: ignore[union-attr]
            left_out["TennisAbstract list too old"] += 1
            continue
        theirs = _forecast(registry, match, players, listed, asof, row.market_prob, prior)  # type: ignore[arg-type]
        sample.cases.append(SampleCase(
            row.match_id, row.tour, row.market_prob, own.served, theirs.served, own.no_odds, theirs.no_odds,
            theirs.elo, row.stored_elo_prob, predicted_on < row.match_date,
        ))
    return sample


def count_lines(sample: Sample) -> list[str]:
    lines = [f"Own ELO check ({CHECK_VERSION}) - COUNTS ONLY; no forecast is compared with a result",
             f"  Matches {FIRST_DAY} to {LAST_DAY}; retirements are known only in score mode.",
             f"  {'tour':<11}{'with odds':>10}{'without':>9}{'early':>7}{'own only':>10}   rebuilt TennisAbstract ELO vs stored"]
    for tour in TOURS:
        cases = [c for c in sample.cases if c.tour == tour]
        priced = sum(c.market is not None for c in cases)
        stored = [c for c in cases if c.stored_elo is not None]
        same = sum(abs(c.incumbent_elo - c.stored_elo) <= STORED_TOLERANCE for c in stored)  # type: ignore[operator]
        lines.append(f"  {tour:<11}{priced:>10}{len(cases) - priced:>9}{sum(c.predicted_early for c in cases):>7}"
                     f"{sum(c.tour == tour for c in sample.own_only):>10}   {same}/{len(stored)} match")
        reasons = ", ".join(f"{reason} {n}" for reason, n in sample.left_out[tour].most_common())
        lines.append(f"    left out: {reasons or 'none'}")
    return lines


def with_results(cases: Sequence[SampleCase], results: Mapping[int, MatchResult]) -> tuple[list[ScoredCase], int]:
    scored = []
    for c in cases:
        result = results.get(c.match_id)
        if result is None or result.p1_won is None or not result.completed_score:
            continue
        scored.append(ScoredCase(c.tour, c.market, c.own, c.incumbent, c.own_no_odds, c.incumbent_no_odds, result.p1_won))
    return scored, len(cases) - len(scored)


def _show(d: PairedDifference | None) -> str:
    if d is None:
        return "no matches"
    error = "n/a" if d.standard_error is None else f"{d.standard_error:.4f}"
    return f"{d.mean:+.4f} +/- {error} (n={d.n})"


def _context_lines(scored: Sequence[ScoredCase]) -> list[str]:
    lines = ["Context (never changes the verdict)"]
    for tour in TOURS:
        cases = [c for c in scored if c.tour == tour]
        lines.append(f"  {tour:<11}G1 {_show(difference(cases, 'own', 'incumbent'))}   "
                     f"G2 {_show(difference(cases, 'own', 'market'))}   "
                     f"G3 {_show(difference(cases, 'own_no_odds', 'incumbent_no_odds'))}")
    lines.append("  Calibration without odds (bin: mean predicted / actual p1 win rate)")
    for group, tours in GROUPS.items():
        cases = [c for c in scored if c.tour in tours]
        for label, values in (("ours", [c.own_no_odds for c in cases]),
                              ("TennisAbstract", [c.incumbent_no_odds for c in cases])):
            bins = calibration_bins(values, [c.p1_won for c in cases])
            lines.append(f"    {group:<11}{label:<15}" + "  ".join(
                f"{b.low:.1f}-{b.high:.1f}: {b.mean_predicted:.2f}/{b.actual_rate:.2f} (n={b.n})" for b in bins))
    return lines


def score_lines(sample: Sample, results: Mapping[int, MatchResult]) -> list[str]:
    scored, dropped = with_results(sample.cases, results)
    lines = [f"Own ELO check ({CHECK_VERSION}) - SCORED ONCE",
             f"  {len(scored)} finished matches; {dropped} dropped as retired or unresolved",
             f"Paired log loss, ours minus the other; a gate passes when mean + {STANDARD_ERRORS:.0f} SE <= its limit"]
    for group in GROUPS:
        verdict = decide(group, scored)
        for g in verdict.gates:
            lines.append(f"  {group:<11}{g.name} {g.compares:<38}{_show(g.difference):<32}limit {g.margin}"
                         f" -> {'pass' if g.passed else 'fail'}")
        if verdict.wta_guard_held is not None:
            lines.append(f"  {group:<11}WTA alone on G1 no worse than {WTA_GUARD} -> "
                         f"{'pass' if verdict.wta_guard_held else 'fail'}")
        lines.append(f"  {group:<11}VERDICT: {'adopt our ELO' if verdict.adopted else 'keep the current source'}")
    lines += _context_lines(scored)
    lines.append("  Matches only we can rate, ours minus the market")
    for tour in TOURS:
        cases = [ScoredCase(c.tour, c.market, c.own, None, c.own, c.own, bool(r.p1_won)) for c in sample.own_only
                 if c.tour == tour and (r := results.get(c.match_id)) and r.p1_won is not None and r.completed_score]
        lines.append(f"    {tour:<11}{_show(difference(cases, 'own', 'market'))}")
    return lines


async def _load_sample() -> Sample:
    from sqlalchemy import text

    from app.db.pool import SessionLocal
    from app.ml.registry import ModelRegistry
    from app.repositories.matches import get_completed_results
    from app.repositories.players import get_elo_snapshots, get_players_by_ids
    from app.repositories.predictions import get_own_elo_check_rows

    async with SessionLocal() as db:
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        rows = await get_own_elo_check_rows(db, FIRST_DAY, LAST_DAY)
        history = await get_completed_results(db)
        snapshots = await get_elo_snapshots(db, "tennisabstract", LAST_DAY)
        players = await get_players_by_ids(db, sorted({pid for r in rows for pid in (r.p1_id, r.p2_id)}))
    return build_sample(rows, HistoryIndex(history), EloIndex(history), snapshots, players, ModelRegistry(MODELS_DIR))


async def _load_results(match_ids: list[int]) -> dict[int, MatchResult]:
    from app.db.pool import SessionLocal
    from app.repositories.predictions import get_match_results

    async with SessionLocal() as db:
        return await get_match_results(db, match_ids)


async def run(score: bool, path: Path = REPORT_PATH) -> str:
    if score and path.exists():
        raise SystemExit(f"{CHECK_VERSION} was already scored; the only report is {path}")
    sample = await _load_sample()
    counts = count_lines(sample)
    if not score:
        return "\n".join(counts) + "\n"
    results = await _load_results([c.match_id for c in (*sample.cases, *sample.own_only)])
    report = "\n".join([*score_lines(sample, results), "", *counts]) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=f"One-time own ELO check {CHECK_VERSION} (read-only)")
    parser.add_argument("--score", action="store_true", help="read results and give the verdict; runs once, ever")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    print(asyncio.run(run(args.score)), end="")


if __name__ == "__main__":
    main()
