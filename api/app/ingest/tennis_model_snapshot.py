"""Store the tennis model page's three reports for the hosted demo.

Runs daily after the box scores (`tennis-box-scores.yml`), once the previous
day's matches, lines and picks can settle.

Run from api/: python -m app.ingest.tennis_model_snapshot [--dry-run]
A report that fails to build keeps its stored copy, and the run exits 1.
"""
from __future__ import annotations

import argparse
import asyncio
import sys


async def _main(dry_run: bool) -> int:
    from app.db.pool import SessionLocal, engine
    from app.repositories import report_snapshots
    from app.services.tennis import model_reports

    failed = []
    async with SessionLocal() as db:
        for name, response in (
            (model_reports.PREDICTIONS_REPORT, await model_reports.build_predictions(db, model_reports.DEFAULT_MODEL_VERSION)),
            (model_reports.LINES_REPORT, await model_reports.build_lines(db)),
            (model_reports.TIERS_REPORT, await model_reports.build_tiers(db)),
        ):
            if response is None:
                failed.append(name)
                continue
            if not dry_run:
                await report_snapshots.upsert_snapshot(
                    db, name, model_reports.ALL_SEASONS, response.model_dump(mode="json"), response.graded_at,
                )
            print(f"{'Built' if dry_run else 'Stored'} {name}.")
        await db.commit()
    await engine.dispose()
    if dry_run:
        print("Dry run: nothing stored.")
    if failed:
        print(f"Failed to build: {', '.join(failed)}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Precompute the tennis model page's reports")
    parser.add_argument("--dry-run", action="store_true", help="build the reports, store nothing")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(_main(args.dry_run)))
