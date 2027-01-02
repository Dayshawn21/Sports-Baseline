"""Report how many completed tennis matches have serve points stored, by tour. Writes nothing.

Counts both players' box scores from any source, from TennisMyLife, and with serve points, so a
gap can be traced to a missing match, source or field. It also prints a fingerprint of the stored
rows, to compare two loads. `--check-sources` proves on stored rows that the research lookup
returns the serve points and that the shared join still prefers TennisAbstract. That option reads
winners and scores to link rows, and prints counts only.

Run from api/: python -m app.ingest.tennis_serve_coverage --start 2025-12-01 --end 2026-12-31
               [--cutoff ISO-TIME] [--json out.json] [--check-sources]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.box_score_join import WINDOW_AFTER, WINDOW_BEFORE
from app.core.tennis_coverage import RIVAL_MARGIN, Window
from app.core.tennis_serve_coverage import (
    TENNISABSTRACT, TENNISMYLIFE, EligibleServe, Fingerprint, Pair, ServeCoverageReport, SourceJoins,
    TourSourceCheck, build_serve_report, check_sources, overall_verdict,
)
from app.core.tennis_serve_coverage_report import format_report, to_json
from app.core.tennismylife import ServePoints
from app.ingest.tennis_coverage import _cutoff
from app.repositories import player_match_stats as box_score_repo
from app.repositories import tennis_coverage as match_repo
from app.repositories import tennis_serve_coverage as repo

PAIR_BATCH = 2000


@dataclass(frozen=True)
class Options:
    window: Window
    cutoff: datetime
    json_path: Path | None
    check_sources: bool


@dataclass(frozen=True)
class Loaded:
    report: ServeCoverageReport
    fingerprints: list[Fingerprint]
    checks: list[TourSourceCheck] | None

    @property
    def passed(self) -> bool:
        return self.checks is None or overall_verdict(self.checks) == "PASS"


async def load_source_checks(db: AsyncSession, eligible: Sequence[EligibleServe]) -> list[TourSourceCheck]:
    pairs = sorted({item.pair for item in eligible})
    looked_up: dict[Pair, ServePoints] = {}
    joins: dict[Pair, SourceJoins] = {}
    for first in range(0, len(pairs), PAIR_BATCH):
        batch = pairs[first:first + PAIR_BATCH]
        found = await box_score_repo.get_serve_points(db, batch)
        looked_up.update({pair: stored.points for pair, stored in found.items()})
        contexts = await box_score_repo.get_box_score_candidates(db, batch, sources=(TENNISABSTRACT, TENNISMYLIFE))
        for pair, context in contexts.items():
            alone = {
                source: replace(context, candidates=[c for c in context.candidates if c.source == source]).join()
                for source in (TENNISMYLIFE, TENNISABSTRACT)
            }
            joins[pair] = SourceJoins(alone[TENNISMYLIFE], alone[TENNISABSTRACT], context.join())
    return check_sources(eligible, looked_up, joins)


async def load(db: AsyncSession, options: Options) -> Loaded:
    window, cutoff = options.window, options.cutoff
    matches = await match_repo.get_matches(db, window.start - RIVAL_MARGIN, window.end + RIVAL_MARGIN, cutoff)
    rows = await repo.get_serve_box_scores(
        db, sorted({player_id for m in matches for player_id in (m.p1_id, m.p2_id)}),
        window.first_day - WINDOW_BEFORE - WINDOW_AFTER, window.last_day + WINDOW_BEFORE + WINDOW_AFTER)
    report = build_serve_report(window, cutoff, matches, rows)
    return Loaded(
        report,
        await repo.get_fingerprints(db, window.first_day, window.last_day),
        await load_source_checks(db, report.eligible) if options.check_sources else None,
    )


def parse_args(argv: Sequence[str] | None, now: datetime) -> Options:
    parser = argparse.ArgumentParser(description="Report stored tennis serve points by tour (read-only)")
    parser.add_argument("--start", type=date.fromisoformat, required=True, help="first UTC day, YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, required=True, help="last UTC day, included")
    parser.add_argument("--cutoff", type=_cutoff, default=now,
                        help="count only matches started, and rows stored, by this time (default: now)")
    parser.add_argument("--json", type=Path, help="also write the report to this JSON file")
    parser.add_argument("--check-sources", action="store_true",
                        help="also check the research lookup and the shared join; exits 1 unless both pass")
    args = parser.parse_args(argv)
    if args.end < args.start:
        parser.error("--end is before --start")
    if args.cutoff > now:
        parser.error("--cutoff is in the future")
    return Options(Window(args.start, args.end), args.cutoff, args.json, args.check_sources)


async def run(options: Options) -> bool:
    from app.db.pool import SessionLocal, engine
    from app.repositories.tennis_elo_report import begin_read_only_report

    try:
        async with SessionLocal() as db:
            await begin_read_only_report(db)
            loaded = await load(db, options)
    finally:
        await engine.dispose()
    if options.json_path:
        payload = to_json(loaded.report, loaded.fingerprints, loaded.checks)
        options.json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(format_report(loaded.report, loaded.fingerprints, loaded.checks))
    return loaded.passed


if __name__ == "__main__":
    arguments = parse_args(None, datetime.now(UTC))
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(0 if asyncio.run(run(arguments)) else 1)
