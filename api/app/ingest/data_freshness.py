"""Fail when an ingest feed has stopped landing data. Ingests nothing and writes nothing.

Reads each feed's newest write time and compares it with the allowed age in
`app.core.data_freshness.FEEDS`. A feed whose sport has too few games in its
activity window is listed as inactive and never fails. Exits 1 when any active feed is stale or
missing, so the daily `data-freshness.yml` run fails and GitHub emails the owner.

Run from api/: python -m app.ingest.data_freshness [--markdown]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta

from app.core.data_freshness import FEEDS, GAME_LOOKUP_WINDOW, FeedResult, evaluate, has_failures


def format_age(age: timedelta | None) -> str:
    if age is None:
        return "-"
    minutes = max(int(age.total_seconds() // 60), 0)
    days, rest = divmod(minutes, 24 * 60)
    hours, minutes = divmod(rest, 60)
    return f"{days}d {hours}h" if days else f"{hours}h {minutes:02d}m"


def _cells(result: FeedResult) -> list[str]:
    newest = result.newest.astimezone(UTC).strftime("%Y-%m-%d %H:%M") if result.newest else "-"
    return [
        result.rule.name, result.status.upper() if result.status in ("stale", "missing") else result.status,
        newest, format_age(result.age), format_age(result.rule.max_age),
    ]


def headline(results: list[FeedResult], now: datetime) -> str:
    counts = Counter(result.status for result in results)
    parts = ", ".join(f"{counts[s]} {s}" for s in ("stale", "missing", "known lost", "fresh", "inactive") if counts[s])
    return f"Data freshness at {now.astimezone(UTC):%Y-%m-%d %H:%M} UTC: {parts}"


def format_report(results: list[FeedResult], now: datetime, markdown: bool) -> str:
    header = ["Feed", "Status", "Newest write (UTC)", "Age", "Allowed"]
    rows = [_cells(result) for result in results]
    if markdown:
        lines = [f"### {headline(results, now)}", "", "| " + " | ".join(header) + " |",
                 "|" + "---|" * len(header)]
        lines += ["| " + " | ".join(row) + " |" for row in rows]
        return "\n".join(lines)
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]
    lines = [headline(results, now), ""]
    lines += ["  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in [header, *rows]]
    return "\n".join(lines)


async def _main(markdown: bool) -> int:
    from app.db.pool import SessionLocal, engine
    from app.repositories import data_freshness

    now = datetime.now(UTC)
    async with SessionLocal() as db:
        await data_freshness.set_read_only(db)
        observations = await data_freshness.newest_writes(db, [rule.name for rule in FEEDS])
        starts = await data_freshness.game_starts(db, now, GAME_LOOKUP_WINDOW)
    await engine.dispose()
    results = evaluate(FEEDS, observations, starts, now)
    print(format_report(results, now, markdown))
    return 1 if has_failures(results) else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fail when an ingest feed is stale")
    parser.add_argument("--markdown", action="store_true", help="print a markdown table for a job summary")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(_main(args.markdown)))
