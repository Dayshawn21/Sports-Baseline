"""The served Challenger ratings come from one daily run, never patched from an older one."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tennis_elo import TennisEloRating
from app.repositories import tennis_elo
from tests.postgres.seed import DAY, add_player

pytestmark = pytest.mark.anyio


def _snapshot(player_id: int, day, overall: float) -> tennis_elo.TennisEloSnapshot:
    at = datetime.combine(day, time(12), tzinfo=timezone.utc)
    return tennis_elo.TennisEloSnapshot(
        player_id=player_id, source=tennis_elo.SOURCE, as_of_date=day,
        rating=TennisEloRating(overall, overall, None, None, 12, 12, 0, 0), provider_namespace="ATP",
        provider_player_id=f"A{player_id}", computed_at=at, source_downloaded_at=at, replay_cutoff=day,
        method_version=tennis_elo.SOURCE, manifest_sha256="a" * 64,
    )


async def test_the_newest_run_on_or_before_the_day_is_read_whole(db: AsyncSession) -> None:
    ana, bea, cat = [await add_player(db, name) for name in ("Ana One", "Bea Two", "Cat Three")]
    before, after = DAY - timedelta(days=2), DAY + timedelta(days=1)
    for batch in ([_snapshot(ana, before, 1500.0), _snapshot(bea, before, 1600.0), _snapshot(cat, before, 1700.0)],
                  [_snapshot(ana, DAY, 1510.0), _snapshot(cat, DAY, 1710.0)], [_snapshot(ana, after, 1999.0)]):
        await tennis_elo.insert_daily_snapshots(db, batch)

    async def read(day) -> dict[int, float]:
        found = await tennis_elo.get_latest_snapshots(db, [ana, bea], day)
        return {pid: s.rating.overall for pid, s in found.items()}

    assert await read(DAY) == {ana: 1510.0}
    assert await read(DAY - timedelta(days=1)) == {ana: 1500.0, bea: 1600.0}
    assert await read(before - timedelta(days=1)) == {}
    assert await tennis_elo.get_latest_snapshots(db, [], DAY) == {}


async def test_a_rating_computed_after_a_forecast_is_not_read_for_it(db: AsyncSession) -> None:
    ana = await add_player(db, "Ana One")
    yesterday = DAY - timedelta(days=1)
    for batch in ([_snapshot(ana, yesterday, 1500.0)], [_snapshot(ana, DAY, 1510.0)]):
        await tennis_elo.insert_daily_snapshots(db, batch)

    async def read(hour: int) -> float:
        at = datetime.combine(DAY, time(hour), tzinfo=timezone.utc)
        return (await tennis_elo.get_latest_snapshots(db, [ana], DAY, computed_by=at))[ana].rating.overall

    # Both runs were computed at noon of their own day.
    assert (await read(8), await read(12), await read(15)) == (1500.0, 1510.0, 1510.0)
