"""Compare the no-price model's inputs as served with the training export (76a).

Both are built for every completed ATP and WTA match from one read-only snapshot, so
any difference is a difference in code. Prints counts only, never a result.

Run from api/: python -m app.backtest.tennis_input_check [--save-read FILE | --from-read FILE]
"""
from __future__ import annotations

import argparse
import asyncio
import pickle
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from app.core.tennis_logit import INPUTS, signed_matrix
from app.ml.asof_features import HistoryIndex
from app.ml.elo_history import EloIndex
from app.repositories.matches import Match, get_completed_result_ids, get_completed_results
from app.repositories.players import Player
from app.services.tennis.feature_builder import build_features
from app.services.tennis.history_cache import asof_features
from train_model import ExportRead, build_export, read_export

TOLERANCE = 1e-9


class ServedRead(NamedTuple):
    history: Sequence[tuple]
    """(match_date, p1_id, p2_id, winner_id, surface), as serving reads it."""
    kept_ids: set[int]


@dataclass(frozen=True)
class InputCheck:
    compared: dict[str, int]
    differences: pd.DataFrame
    """One row per match and input that differ: tour, match_id, match_date, input, training, served."""
    only_training: set[int]
    only_served: set[int]
    earliest: date


def _served_features(row: object, history: HistoryIndex, elo: EloIndex) -> dict[str, float | None]:
    match = Match(
        id=row.match_id, match_key="", match_date=row.match_date, start_utc=row.start_utc, tour=row.tour,
        surface=row.surface, tournament=row.tournament, round=row.round, best_of=row.best_of, p1_id=row.p1_id,
        p2_id=row.p2_id, p1_rank=row.p1_rank, p2_rank=row.p2_rank, winner_id=None, status="scheduled", sofascore_id=None,
    )
    p1, p2 = (Player(pid, "", "", row.tour, birth_date=born)
              for pid, born in ((row.p1_id, row.p1_birth_date), (row.p2_id, row.p2_birth_date)))
    features, _ = build_features(
        match, p1, p2, None, None, None, None, None, None, 0, 0, 0, 0, asof=asof_features(history, elo, match))
    return features


def compare(read: ExportRead, served: ServedRead) -> InputCheck:
    training = build_export(read)
    history, elo = HistoryIndex(served.history), EloIndex(served.history)
    stored = {row.match_id: row for row in read.matches}
    compared, found = {}, []
    for tour, inputs in INPUTS.items():
        rows = training[training["tour"] == tour]
        if rows.empty:
            continue
        compared[tour] = len(rows)
        live = [_served_features(stored[i], history, elo) for i in rows["match_id"]]
        ours = signed_matrix(rows, inputs)
        theirs = signed_matrix({f: [x.get(f) for x in live] for f in inputs}, inputs)
        for r, c in np.argwhere(np.abs(ours - theirs) > TOLERANCE):
            match = rows.iloc[r]
            found.append((tour, match["match_id"], match["match_date"], inputs[c], ours[r, c], theirs[r, c]))
    kept = set(training["match_id"])
    eligible = set(stored)
    return InputCheck(
        compared, pd.DataFrame(found, columns=["tour", "match_id", "match_date", "input", "training", "served"]),
        kept - served.kept_ids, (served.kept_ids & eligible) - kept, min(row.match_date for row in read.history),
    )


def report(result: InputCheck) -> str:
    lines = ["Tennis no-price inputs, training against served (76a) - no results read out",
             f"  earliest match {result.earliest}"]
    for tour, n in result.compared.items():
        differ = result.differences[result.differences["tour"] == tour]
        lines.append(f"  {tour}  {n} matches  {differ['match_id'].nunique()} with a different input")
        for name, rows in differ.groupby("input"):
            gap = (rows["training"] - rows["served"]).abs()
            lines.append(f"    {name:<26}{len(rows):>6}  largest gap {gap.max():.4g}")
    lines.append(f"  copies kept by one side only: training {len(result.only_training)}, served {len(result.only_served)}")
    return "\n".join(lines)


async def _read() -> tuple[ExportRead, ServedRead]:
    from sqlalchemy import text

    from app.db.pool import SessionLocal

    async with SessionLocal() as db:
        # One snapshot, so an ingest running now cannot look like a code difference.
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        read = await read_export(db)
        return read, ServedRead(await get_completed_results(db), await get_completed_result_ids(db))


def _plain(read: ExportRead, served: ServedRead) -> dict[str, object]:
    return {"columns": read.columns, "matches": [tuple(r) for r in read.matches], "history": [tuple(r) for r in read.history],
            "elo": [tuple(r) for r in read.elo], "served": [tuple(r) for r in served.history], "kept_ids": served.kept_ids}


_HISTORY_COLUMNS = ["match_date", "p1_id", "p2_id", "winner_id", "surface", "id", "start_utc", "score", "best_of"]


def _named(columns: list[str], rows: list[tuple]) -> list:
    row_type = NamedTuple("Row", [(c, object) for c in columns])  # type: ignore[misc]
    return [row_type(*r) for r in rows]


def load_read(path: Path) -> tuple[ExportRead, ServedRead]:
    saved = pickle.loads(path.read_bytes())
    return (ExportRead(_named(saved["columns"], saved["matches"]), saved["columns"],
                       _named(_HISTORY_COLUMNS, saved["history"]), saved["elo"]),
            ServedRead(saved["served"], saved["kept_ids"]))


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare served and training inputs for the no-price model (76a)")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--save-read", type=Path, help="keep the database read here, to compare again offline")
    source.add_argument("--from-read", type=Path, help="use a saved read; no database")
    args = parser.parse_args()
    if args.from_read:
        read, served = load_read(args.from_read)
    else:
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        read, served = asyncio.run(_read())
        if args.save_read:
            args.save_read.write_bytes(pickle.dumps(_plain(read, served)))
    print(report(compare(read, served)))


if __name__ == "__main__":
    main()
