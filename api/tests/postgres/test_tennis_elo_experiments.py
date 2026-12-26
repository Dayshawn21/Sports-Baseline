"""Closed ELO experiments stay stored and out of the current one's reads."""
from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import tennis_elo_comparison as comparisons
from tests.postgres.seed import DAY, START, add_match, add_player, count

pytestmark = pytest.mark.anyio

V4 = "tennis-elo-source-v4"


async def _pair(db: AsyncSession, experiment: str, match_id: int, p1: int, p2: int, config: str) -> None:
    values = {"experiment": experiment, "at": START - timedelta(hours=2), "kickoff": START, "match": match_id,
              "p1": p1, "p2": p2, "hash": hashlib.sha256(experiment.encode()).hexdigest(),
              "attempts": json.dumps([{"experiment_sha256": config}]), "payload": json.dumps({"experiment_sha256": config})}
    await db.execute(text("""
        INSERT INTO tennis_elo_freeze_cycles (experiment_version, cycle_key, frozen_at, plan_sha256, attempts)
        VALUES (:experiment, :at, :at, :hash, CAST(:attempts AS jsonb))
    """), values)
    await db.execute(text("""
        INSERT INTO tennis_elo_comparisons (match_id, experiment_version, cycle_key, p1_id, p2_id, comparison_group,
                                            kickoff, frozen_at, payload)
        VALUES (:match, :experiment, :at, :p1, :p2, 'ATP', :kickoff, :at, CAST(:payload AS jsonb))
    """), values)


async def test_v4_pairs_stay_stored_but_never_count_in_v5(db: AsyncSession) -> None:
    ana, bea = await add_player(db, "Ana One"), await add_player(db, "Bea Two")
    old = await add_match(db, "old", ana, bea, day=DAY, start=START)
    new = await add_match(db, "new", bea, ana, day=DAY, start=START)
    await _pair(db, V4, old, ana, bea, "a" * 64)

    assert comparisons.EXPERIMENT == "tennis-elo-source-v5"
    assert await comparisons.get_frozen_match_ids(db) == set()
    # v4's configuration must not read as a change to v5's.
    await comparisons.check_experiment_continuity(db, "b" * 64)

    await _pair(db, comparisons.EXPERIMENT, new, bea, ana, "b" * 64)
    assert await comparisons.get_frozen_match_ids(db) == {new}
    await comparisons.check_experiment_continuity(db, "b" * 64)
    assert await count(db, "tennis_elo_comparisons") == 2
