"""Coverage report SQL against a real Postgres, on synthetic rows."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core import tennis_coverage as tc
from app.core.tennis_coverage_report import to_json
from app.ingest.tennis_coverage import load_report
from app.repositories import tennis_coverage as repo
from app.repositories.tennis_elo_report import begin_read_only_report
from tests.postgres.seed import START, add_match, add_odds, add_player, add_prediction, add_prop, before_start

pytestmark = pytest.mark.anyio

WINDOW = tc.Window(START.date(), START.date())
CUTOFF = START + timedelta(days=5)
LATE = START + timedelta(hours=3)


async def _pair(db: AsyncSession, key: str, names: tuple[str, str], tour: str = "ATP", players: str = "ATP",
                **fields: object) -> tuple[int, int, int]:
    p1, p2 = await add_player(db, names[0], players), await add_player(db, names[1], players)
    match_id = await add_match(db, key, p1, p2, tour=tour, **fields)
    await db.execute(text("UPDATE matches SET created_at = :at WHERE id = :id"),
                     {"at": before_start(days=2), "id": match_id})
    return p1, p2, match_id


async def _stats(db: AsyncSession, player_id: int, computed_at: datetime, surface: str | None = None) -> None:
    await db.execute(text("""
        INSERT INTO player_rolling_stats (player_id, surface, stat_period, split_type, split_value, computed_at)
        VALUES (:player, :surface, 'last_52w', 'overall', 'all', :at)
    """), {"player": player_id, "surface": surface, "at": computed_at})


async def _freeze(db: AsyncSession, prop_id: int, player_id: int, match_id: int, at: datetime,
                  *, line: float = 5.5, matches_count: int | None = 12, version: str = "v1") -> None:
    await db.execute(text("""
        INSERT INTO prop_projection_snapshots (prop_id, projection_version, snapshot_at, player_id, match_id,
                                               stat_type, odds_type, line, start_time, projection_status, matches_count)
        VALUES (:prop, :version, :at, :player, :match, 'Aces', 'standard', :line, :start, 'ok', :count)
    """), {"prop": prop_id, "version": version, "at": at, "player": player_id, "match": match_id, "line": line,
           "start": START, "count": matches_count})


async def _box(db: AsyncSession, player_id: int, opponent: str | None, *, aces: int | None = 4) -> None:
    await db.execute(text("""
        INSERT INTO player_match_stats (player_id, source, source_match_key, match_date, opponent_name, aces, fetched_at)
        VALUES (:player, 'tennisabstract', :key, :day, :opponent, :aces, :at)
    """), {"player": player_id, "key": f"{player_id}-{opponent}", "day": START.date(), "opponent": opponent,
           "aces": aces, "at": START + timedelta(days=1)})


async def _report(db: AsyncSession) -> dict[str, tc.TourCoverage]:
    return {tour.tour: tour for tour in (await load_report(db, WINDOW, CUTOFF)).tours}


def _counts(tour: tc.TourCoverage) -> dict[str, dict[str, int]]:
    return {name: dict(tally.counts) for name, tally in tour.inputs.items()}


async def test_a_fully_covered_match_is_counted_once_despite_many_rows(db: AsyncSession) -> None:
    ana, bea, match_id = await _pair(db, "k1", ("Ana One", "Bea Two"), status="completed")
    for hours in (9, 6, 3):
        await add_odds(db, match_id, "fanduel", -120, 100, before_start(hours=hours))
        await add_odds(db, match_id, "draftkings", -125, 105, before_start(hours=hours))
        await add_prediction(db, match_id, 0.6, before_start(hours=hours))
        await add_prop(db, ana, match_id, before_start(hours=hours))
        await add_prop(db, bea, match_id, before_start(hours=hours), line=3.5)
    for player in (ana, bea):
        await _stats(db, player, before_start(hours=4))
    await _box(db, ana, "Bea Two")
    await _box(db, bea, "Ana One")

    atp = (await _report(db))["ATP"]

    assert atp.matches == 1
    assert _counts(atp) == {name: {"covered": 1} for name in tc.PRE_MATCH_INPUTS}
    assert atp.prop_lines == {"covered": 2}
    assert atp.box_scores.counts == {"covered": 1}


async def test_rows_that_only_look_like_coverage_do_not_count(db: AsyncSession) -> None:
    ana, bea, match_id = await _pair(db, "k1", ("Ana One", "Bea Two"), status="completed")
    await add_odds(db, match_id, "fanduel", -120, None, before_start(hours=5))
    await add_odds(db, match_id, "fanduel", None, 100, before_start(hours=5))
    await add_odds(db, match_id, "pinnacle", -110, -110, before_start(hours=5), market="total_games", line=22.5)
    await add_odds(db, match_id, "fanduel", -120, 100, LATE)
    await db.execute(text("""INSERT INTO predictions (match_id, model_version, generated_at)
                             VALUES (:id, 'v4', :at)"""), {"id": match_id, "at": before_start(hours=5)})
    # A surface split is not the overall row.
    await _stats(db, ana, before_start(hours=5), surface="Hard")
    await _stats(db, bea, before_start(hours=5))
    await add_prop(db, ana, match_id, before_start(hours=5), source="other")
    await _box(db, ana, "Bea Two", aces=None)
    await _box(db, bea, "Ana One")

    report = (await _report(db))["ATP"]

    assert _counts(report) == {
        tc.LINKED_ODDS: {"covered": 1}, tc.TWO_SIDED: {"missing": 1}, tc.FORECAST: {"missing": 1},
        tc.PLAYER_STATS: {"missing": 1}, tc.PROP_LINE: {"missing": 1}}
    assert report.inputs[tc.TWO_SIDED].reasons == {("missing", tc.STORED_LATE): 1}
    assert report.box_scores.counts == {"missing": 1}


async def test_refreshed_rows_are_unknown_until_a_frozen_row_dates_them(db: AsyncSession) -> None:
    ana, bea, match_id = await _pair(db, "k1", ("Ana One", "Bea Two"))
    for player in (ana, bea):
        await _stats(db, player, LATE)
    prop_id = await add_prop(db, ana, match_id, LATE)

    before = (await _report(db))["ATP"]
    await _freeze(db, prop_id, ana, match_id, before_start(hours=2))
    half = (await _report(db))["ATP"]
    await _freeze(db, await add_prop(db, bea, match_id, LATE, line=9.5), bea, match_id, before_start(hours=2), line=9.5)
    after = (await _report(db))["ATP"]

    assert _counts(before)[tc.PROP_LINE] == _counts(before)[tc.PLAYER_STATS] == {"unknown": 1}
    assert _counts(half)[tc.PROP_LINE] == {"covered": 1}
    assert _counts(half)[tc.PLAYER_STATS] == {"unknown": 1}
    assert _counts(after)[tc.PLAYER_STATS] == {"covered": 1}


async def test_a_frozen_projection_without_a_player_sample_does_not_prove_stats(db: AsyncSession) -> None:
    ana, bea, match_id = await _pair(db, "k1", ("Ana One", "Bea Two"))
    for player, count in ((ana, 0), (bea, None)):
        await _stats(db, player, LATE)
        prop_id = await add_prop(db, player, match_id, LATE)
        await _freeze(db, prop_id, player, match_id, before_start(hours=2), matches_count=count)

    assert _counts((await _report(db))["ATP"])[tc.PLAYER_STATS] == {"unknown": 1}


@pytest.mark.parametrize(("value", "expected"), [(1.25, {"covered": 1}), (0.0, {"unknown": 1})])
async def test_a_forecasts_default_stats_value_is_not_proof(
    db: AsyncSession, value: float, expected: dict[str, int],
) -> None:
    ana, bea, match_id = await _pair(db, "k1", ("Ana One", "Bea Two"))
    for player in (ana, bea):
        await _stats(db, player, LATE)
    prediction = await add_prediction(db, match_id, 0.6, before_start(hours=2))
    await db.execute(text("UPDATE predictions SET feature_snapshot = CAST(:f AS jsonb) WHERE id = :id"),
                     {"f": json.dumps({"d_matchup_srv_ret": value}), "id": prediction})

    assert _counts((await _report(db))["ATP"])[tc.PLAYER_STATS] == expected


async def test_an_unlinked_or_misdated_line_goes_to_the_nearest_match_only(db: AsyncSession) -> None:
    ana, bea, today = await _pair(db, "today", ("Ana One", "Bea Two"))
    tomorrow_start = START + timedelta(hours=25)
    tomorrow = await add_match(db, "tomorrow", ana, bea, day=tomorrow_start.date(), start=tomorrow_start)
    await add_prop(db, ana, None, before_start(hours=3))
    await add_prop(db, ana, tomorrow, before_start(hours=3), line=6.5)
    await add_prop(db, ana, None, before_start(hours=3), line=7.5, start=START - timedelta(hours=13))

    lines = await repo.get_prop_lines(
        db, [today, tomorrow], [ana, bea], WINDOW.start, WINDOW.end, CUTOFF)

    assert [(row.match_id, row.line) for row in lines] == [(today, 5.5), (today, 6.5)]


async def test_a_line_fetched_between_its_own_start_and_the_matchs_is_unknown(db: AsyncSession) -> None:
    ana, _, match_id = await _pair(db, "k1", ("Ana One", "Bea Two"))
    own_start = before_start(hours=2)
    await add_prop(db, ana, match_id, before_start(hours=1), start=own_start)

    between = (await _report(db))["ATP"]
    await add_prop(db, ana, match_id, before_start(hours=3), start=own_start)
    earlier = (await _report(db))["ATP"]

    assert _counts(between)[tc.PROP_LINE] == {"unknown": 1}
    assert _counts(earlier)[tc.PROP_LINE] == {"covered": 1}
    assert earlier.prop_lines == {"covered": 1}


async def test_a_match_stored_after_the_cutoff_cannot_take_a_line(db: AsyncSession) -> None:
    ana, bea, first = await _pair(db, "k1", ("Ana One", "Bea Two"))
    line_start = START + timedelta(hours=2)
    cat = await add_player(db, "Cat Three")
    unlinked = await add_prop(db, ana, None, before_start(hours=3), start=line_start)
    before = to_json(await load_report(db, WINDOW, CUTOFF))

    closer = await add_match(db, "closer", ana, cat, start=line_start)
    await db.execute(text("UPDATE matches SET created_at = :at WHERE id = :id"),
                     {"at": CUTOFF + timedelta(hours=1), "id": closer})
    nearest = to_json(await load_report(db, WINDOW, CUTOFF))
    await db.execute(text("UPDATE props SET match_id = :m WHERE id = :p"), {"m": closer, "p": unlinked})
    relinked = to_json(await load_report(db, WINDOW, CUTOFF))

    assert before["all_tours"]["distinct_prop_lines"]["covered"] == 1
    assert nearest == relinked == before


async def test_payout_spellings_and_repeat_fetches_are_one_line(db: AsyncSession) -> None:
    ana, bea, match_id = await _pair(db, "k1", ("Ana One", "Bea Two"))
    for payout in (None, "", "standard", "Standard"):
        await add_prop(db, ana, match_id, before_start(hours=3), odds_type=payout)
    await add_prop(db, ana, match_id, before_start(hours=3), odds_type="demon")

    assert (await _report(db))["ATP"].prop_lines == {"covered": 2}


async def test_tours_statuses_and_copies_keep_their_denominators(db: AsyncSession) -> None:
    ana, bea, _ = await _pair(db, "k1", ("Ana One", "Bea Two"), status="completed")
    await add_match(db, "k1-copy", bea, ana, start=START + timedelta(hours=2), status="completed")
    await _pair(db, "k2", ("Cat Three", "Dee Four"), tour="WTA", players="WTA")
    await _pair(db, "k3", ("Eve Five", "Fay Six"), tour="CHALLENGER", players="WTA")
    await _pair(db, "k4", ("Gus Seven", "Hal Eight"), tour="CHALLENGER")
    await _pair(db, "k5", ("Ian Nine", "Jon Ten"), status="cancelled")
    await db.execute(text("UPDATE matches SET created_at = :at"), {"at": before_start(days=2)})

    report = await load_report(db, WINDOW, CUTOFF)

    assert {t.tour: (t.matches, t.box_scores.total) for t in report.tours} == {
        "ATP": (1, 1), "WTA": (1, 0), "CHALLENGER": (1, 0), "WTA 125": (1, 0)}
    assert (report.exclusions.extra_copies, report.exclusions.cancelled) == (1, 1)


async def test_rows_stored_after_the_cutoff_do_not_change_the_report(db: AsyncSession) -> None:
    _, _, match_id = await _pair(db, "k1", ("Ana One", "Bea Two"))
    first = to_json(await load_report(db, WINDOW, CUTOFF))
    later = CUTOFF + timedelta(hours=1)
    await add_odds(db, match_id, "fanduel", -120, 100, later)
    await add_prediction(db, match_id, 0.6, later)

    assert to_json(await load_report(db, WINDOW, CUTOFF)) == first


async def test_the_report_runs_read_only_and_the_database_refuses_a_write(migrated_url: str) -> None:
    engine = create_async_engine(migrated_url)
    try:
        async with AsyncSession(engine) as db:
            await begin_read_only_report(db)
            report = await load_report(db, WINDOW, CUTOFF)
            assert sum(tour.matches for tour in report.tours) == 0
            with pytest.raises(DBAPIError, match="read-only transaction"):
                await db.execute(text("UPDATE matches SET status = status"))
    finally:
        await engine.dispose()
