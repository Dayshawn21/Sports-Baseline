"""Report how complete the stored tennis data was before each match started. Writes nothing.

Counts distinct singles in a UTC window by tour, and marks each input covered, missing or
unknown from stored times (rules in `app.core.tennis_coverage`). It sends no provider request
and reads no winner or score. `data_freshness` checks whether feeds are recent; this checks
how much of the schedule they cover.

Run from api/: python -m app.ingest.tennis_coverage --start 2026-12-01 --end 2026-12-28 [--json out.json]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.box_score_join import WINDOW_AFTER, WINDOW_BEFORE
from app.core.tennis_coverage import (
    RIVAL_MARGIN, CoverageInputs, CoverageReport, Window, build_report, group_copies, window_groups,
)
from app.core.tennis_coverage_report import format_report, to_json
from app.repositories import tennis_coverage as repo


async def load_report(db: AsyncSession, window: Window, cutoff: datetime) -> CoverageReport:
    matches = await repo.get_matches(db, window.start - RIVAL_MARGIN, window.end + RIVAL_MARGIN, cutoff)
    kept, _ = window_groups(group_copies(matches), window, cutoff)
    match_ids = sorted(match_id for group in kept for match_id in group.ids)
    player_ids = sorted({player_id for group in kept for player_id in group.pair})
    if not match_ids:
        return build_report(window, cutoff, CoverageInputs(matches))
    return build_report(window, cutoff, CoverageInputs(
        matches,
        await repo.get_input_times(db, match_ids, cutoff),
        await repo.get_rolling_stats_times(db, player_ids),
        await repo.get_frozen_stats_times(db, match_ids, cutoff),
        await repo.get_prop_lines(db, match_ids, player_ids, window.start, window.end, cutoff),
        await repo.get_box_scores(
            db, player_ids, window.first_day - WINDOW_BEFORE - WINDOW_AFTER,
            window.last_day + WINDOW_BEFORE + WINDOW_AFTER),
    ))


def _cutoff(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError("give the cutoff a time zone, such as 2026-12-29T00:00:00+00:00")
    return parsed.astimezone(UTC)


def parse_args(argv: Sequence[str] | None, now: datetime) -> tuple[Window, datetime, Path | None]:
    parser = argparse.ArgumentParser(description="Report tennis data coverage by tour (read-only)")
    parser.add_argument("--start", type=date.fromisoformat, required=True, help="first UTC day, YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, required=True, help="last UTC day, included")
    parser.add_argument("--cutoff", type=_cutoff, default=now,
                        help="count only matches started, and rows stored, by this time (default: now)")
    parser.add_argument("--json", type=Path, help="also write the report to this JSON file")
    args = parser.parse_args(argv)
    if args.end < args.start:
        parser.error("--end is before --start")
    if args.cutoff > now:
        parser.error("--cutoff is in the future")
    return Window(args.start, args.end), args.cutoff, args.json


async def run(window: Window, cutoff: datetime, json_path: Path | None) -> None:
    from app.db.pool import SessionLocal, engine
    from app.repositories.tennis_elo_report import begin_read_only_report

    try:
        async with SessionLocal() as db:
            await begin_read_only_report(db)
            report = await load_report(db, window, cutoff)
    finally:
        await engine.dispose()
    if json_path:
        json_path.write_text(json.dumps(to_json(report), indent=2) + "\n", encoding="utf-8")
    print(format_report(report))


if __name__ == "__main__":
    arguments = parse_args(None, datetime.now(UTC))
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run(*arguments))
