"""One-time check: can TennisMyLife ELO replace TennisAbstract's for men's Challenger?

The rule is pre-registered in app/core/tennis_challenger_elo_check.py. TennisMyLife dates
a match by its event's start, so a result counts only once the event must be over.

The default run downloads the free source files and prints counts only. It replays earlier
results into ratings but reads no sample match's outcome against a forecast. `--score`
does, once: the report is saved before it is shown, and a saved report refuses another run.

Run from api/: python -m app.backtest.tennis_challenger_elo_check [--score]
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.backtest.tennis_own_elo_check import MODELS_DIR, Registry, _Forecast, _forecast, _Lists, _load_results, _show
from app.core.tennis_challenger_elo_check import (
    CHECK_VERSION, FIRST_DAY, LAST_DAY, MAX_AGED_DAYS, MAX_FRESH_DAYS, MIN_AGED_DAYS, MIN_RATED_MATCHES,
    STANDARD_ERRORS, Group, ScoredCase, decide, difference,
)
from app.core.tennis_elo import PlayerKey, TennisEloMatch, TennisEloReplay
from app.core.tennis_grading import calibration_bins
from app.repositories.matches import Match
from app.repositories.players import Player, PlayerElo
from app.repositories.predictions import MatchResult, OwnEloCheckRow

REPORT_PATH = Path(__file__).resolve().parents[2] / "data" / "tennis-challenger-elo" / "score.txt"
LONG_LEVELS = {"G", "M", "1000"}
GROUPS: tuple[Group, ...] = ("MEN", "WOMEN")


def event_end(match: TennisEloMatch) -> date:
    """The last day the event could still be playing, from its start date."""
    return match.provider_date + timedelta(days=13 if match.level in LONG_LEVELS else 6)


class CandidateRatings:
    """TennisMyLife ratings by local player ID, from events already over."""

    def __init__(self, matches: Iterable[TennisEloMatch], linked: Mapping[PlayerKey, int]) -> None:
        self._replay = TennisEloReplay(replace(m, provider_date=event_end(m)) for m in matches)
        self._keys = {player_id: key for key, player_id in linked.items()}

    def womens(self, player_id: int) -> bool:
        return player_id in self._keys and self._keys[player_id][0] == "WTA"

    def rating(self, player_id: int, day: date) -> tuple[PlayerElo, int] | None:
        """The rating and how many matches it rests on."""
        key = self._keys.get(player_id)
        found = self._replay.rating(key, day) if key else None
        if found is None:
            return None
        return PlayerElo(player_id, day, found.overall, found.hard, found.clay, found.grass), found.overall_matches


@dataclass(frozen=True)
class SampleCase:
    match_id: int
    group: Group
    month: str
    market: float | None
    blend: float | None
    fresh: float | None
    no_odds: float
    fresh_no_odds: float | None
    aged_no_odds: float | None


@dataclass
class Sample:
    cases: list[SampleCase] = field(default_factory=list)
    left_out: Counter[str] = field(default_factory=Counter)


def _listed(lists: _Lists, ids: tuple[int, int], day: date, youngest: int, oldest: int) -> tuple[PlayerElo, PlayerElo] | None:
    """Both players' newest TennisAbstract ratings at least `youngest` days old, if none is past `oldest`."""
    first, second = (lists.rating(pid, day - timedelta(days=youngest)) for pid in ids)
    if first is None or second is None:
        return None
    return None if any((day - s.as_of_date).days > oldest for s in (first, second)) else (first, second)


def build_sample(
    rows: Sequence[OwnEloCheckRow], ratings: CandidateRatings, snapshots: Sequence[PlayerElo],
    players: Mapping[int, Player], registry: Registry,
) -> Sample:
    lists, sample = _Lists(snapshots), Sample()
    for row in rows:
        ids = (row.p1_id, row.p2_id)
        day = min(row.match_date, row.generated_at.astimezone(timezone.utc).date())
        first, second = (ratings.rating(pid, day) for pid in ids)
        if first is None or second is None:
            sample.left_out["no TennisMyLife rating"] += 1
            continue
        rated = min(first[1], second[1])
        if rated < MIN_RATED_MATCHES:
            sample.left_out[f"under {MIN_RATED_MATCHES} TennisMyLife matches"] += 1
            continue
        match = Match(
            id=row.match_id, match_key="", match_date=row.match_date, start_utc=row.start_utc, tour=row.tour,
            surface=row.surface, tournament=None, round=None, best_of=None, p1_id=row.p1_id, p2_id=row.p2_id,
            p1_rank=None, p2_rank=None, winner_id=None, status="scheduled", sofascore_id=None,
        )

        def forecast(pair: tuple[PlayerElo, PlayerElo]) -> _Forecast:
            # The under-10 ELO gate counts the matches behind the candidate rating, for both sides.
            return _forecast(registry, match, players, pair, {}, row.market_prob, rated)

        candidate = forecast((first[0], second[0]))
        fresh_pair = _listed(lists, ids, day, 0, MAX_FRESH_DAYS)
        aged_pair = _listed(lists, ids, day, MIN_AGED_DAYS, MAX_AGED_DAYS)
        fresh = forecast(fresh_pair) if fresh_pair else None
        aged = forecast(aged_pair) if aged_pair else None
        womens = any(ratings.womens(pid) or players[pid].tour == "WTA" for pid in ids)
        sample.cases.append(SampleCase(
            row.match_id, "WOMEN" if womens else "MEN", row.match_date.strftime("%Y-%m"), row.market_prob,
            candidate.served, fresh.served if fresh else None, candidate.no_odds,
            fresh.no_odds if fresh else None, aged.no_odds if aged else None,
        ))
    return sample


def count_lines(sample: Sample, files_digest: str) -> list[str]:
    lines = [f"Challenger ELO check ({CHECK_VERSION}) - COUNTS ONLY; no forecast is compared with a result",
             f"  Matches {FIRST_DAY} to {LAST_DAY}; retirements are known only in score mode.",
             f"  Source files {files_digest}",
             f"  {'group':<7}{'rated':>7}{'C1':>7}{'C2':>7}{'C3':>7}{'C4':>7}"]
    for group in GROUPS:
        cases = [c for c in sample.cases if c.group == group]
        sizes = (len(cases), sum(c.fresh is not None for c in cases), sum(c.market is not None for c in cases),
                 sum(c.fresh_no_odds is not None for c in cases), sum(c.aged_no_odds is not None for c in cases))
        lines.append(f"  {group:<7}" + "".join(f"{n:>7}" for n in sizes))
    reasons = ", ".join(f"{reason} {n}" for reason, n in sample.left_out.most_common())
    lines.append(f"  left out, both groups: {reasons or 'none'}")
    return lines


def with_results(cases: Sequence[SampleCase], results: Mapping[int, MatchResult]) -> tuple[list[ScoredCase], int]:
    scored = []
    for c in cases:
        result = results.get(c.match_id)
        if result is None or result.p1_won is None or not result.completed_score:
            continue
        scored.append(ScoredCase(c.group, c.month, c.market, c.blend, c.fresh, c.no_odds, c.fresh_no_odds,
                                 c.aged_no_odds, result.p1_won))
    return scored, len(cases) - len(scored)


def _gate_differences(cases: Sequence[ScoredCase]) -> str:
    return "   ".join(f"{name} {_show(difference(cases, candidate, baseline))}" for name, candidate, baseline in (
        ("C1", "blend", "fresh"), ("C2", "blend", "market"), ("C3", "no_odds", "fresh_no_odds"),
        ("C4", "no_odds", "aged_no_odds")))


def _context_lines(scored: Sequence[ScoredCase]) -> list[str]:
    men = [c for c in scored if c.group == "MEN"]
    lines = ["Context (never changes the verdict)",
             f"  WOMEN    {_gate_differences([c for c in scored if c.group == 'WOMEN'])}"]
    lines += [f"  {month}  {_gate_differences([c for c in men if c.month == month])}"
              for month in sorted({c.month for c in men})]
    unlisted = [c for c in men if c.fresh_no_odds is None and c.aged_no_odds is None]
    lines.append(f"  Men with no usable TennisAbstract list, against the market: {_show(difference(unlisted, 'blend', 'market'))}")
    lines.append("  Men, calibration without odds (bin: mean predicted / actual p1 win rate)")
    paired = [c for c in men if c.fresh_no_odds is not None]
    for label, values in (("TennisMyLife", [c.no_odds for c in paired]),
                          ("TennisAbstract", [c.fresh_no_odds for c in paired])):
        bins = calibration_bins(values, [c.p1_won for c in paired])  # type: ignore[arg-type]
        lines.append(f"    {label:<15}" + "  ".join(
            f"{b.low:.1f}-{b.high:.1f}: {b.mean_predicted:.2f}/{b.actual_rate:.2f} (n={b.n})" for b in bins))
    return lines


def score_lines(sample: Sample, results: Mapping[int, MatchResult]) -> list[str]:
    scored, dropped = with_results(sample.cases, results)
    verdict = decide(scored)
    lines = [f"Challenger ELO check ({CHECK_VERSION}) - SCORED ONCE",
             f"  {len(scored)} finished matches; {dropped} dropped as retired or unresolved",
             f"Paired log loss, TennisMyLife minus the other; a gate passes when mean + {STANDARD_ERRORS:.0f} SE <= its limit"]
    lines += [f"  MEN {g.name} {g.compares:<42}{_show(g.difference):<32}limit {g.margin} -> {'pass' if g.passed else 'fail'}"
              for g in verdict.gates]
    return [*lines, f"  MEN VERDICT: {verdict.outcome}", *_context_lines(scored)]


async def _load_sample() -> tuple[Sample, str]:
    from sqlalchemy import text

    from app.db.pool import SessionLocal
    from app.ingest.tennis_elo import (
        CACHE_DIR, collect_matches, download_files, load_identity_registry, map_players, resolve_for_day,
    )
    from app.ml.registry import ModelRegistry
    from app.repositories.players import get_elo_snapshots, get_player_name_index, get_players_by_ids
    from app.repositories.predictions import get_own_elo_check_rows

    today = datetime.now(timezone.utc).date()
    files = await download_files(today, CACHE_DIR)
    identities = resolve_for_day(load_identity_registry(), today).registry
    matches, _ = collect_matches(files, CACHE_DIR, today, identities)
    async with SessionLocal() as db:
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        rows = [r for r in await get_own_elo_check_rows(db, FIRST_DAY, LAST_DAY) if r.tour == "CHALLENGER"]
        snapshots = await get_elo_snapshots(db, "tennisabstract", LAST_DAY)
        names = await get_player_name_index(db)
        players = await get_players_by_ids(db, sorted({pid for r in rows for pid in (r.p1_id, r.p2_id)}))
    linked = map_players(matches, names, identities.local_overrides).linked
    digest = hashlib.sha256("".join(f.sha256 for f in files).encode()).hexdigest()
    ratings = CandidateRatings(matches, linked)
    return build_sample(rows, ratings, snapshots, players, ModelRegistry(MODELS_DIR)), digest


async def run(score: bool, path: Path = REPORT_PATH) -> str:
    if score and path.exists():
        raise SystemExit(f"{CHECK_VERSION} was already scored; the only report is {path}")
    sample, digest = await _load_sample()
    counts = count_lines(sample, digest)
    if not score:
        return "\n".join(counts) + "\n"
    results = await _load_results([c.match_id for c in sample.cases])
    report = "\n".join([*score_lines(sample, results), "", *counts]) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=f"One-time Challenger ELO check {CHECK_VERSION} (read-only)")
    parser.add_argument("--score", action="store_true", help="read results and give the verdict; runs once, ever")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    print(asyncio.run(run(args.score)), end="")


if __name__ == "__main__":
    main()
