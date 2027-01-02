"""Serve-point storage against a real Postgres, on synthetic rows.

The reload test runs the production grading and projection code around two loads of one file:
equal stored values alone would not prove those outputs stayed the same.
"""
from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta
from io import StringIO

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.backtest.tennis_prop_check import to_frozen_lines
from app.core.tennis_coverage import Window
from app.core.tennis_prop_adoption import to_payload
from app.core.tennis_prop_check import check
from app.core.tennis_serve_coverage import SERVE_POINTS, TML_BOX_SCORE, total_check
from app.core.tennismylife import ServePoints
from app.ingest.tennis_serve_coverage import Options, load
from app.ingest.tennismylife import Counts, SourceFile, collect_rows
from app.repositories import prop_snapshots, props
from app.repositories.player_match_stats import (
    PlayerMatchStat, get_box_score_candidates, get_serve_points, upsert_player_match_stats,
)
from app.repositories.players import PlayerRollingStats, get_player_name_index, upsert_rolling_stats
from app.repositories.tennis_elo_report import begin_read_only_report
from app.repositories.tennis_serve_coverage import get_fingerprints
from app.services.tennis.prop_enrichment import enrich_props, load_prop_inputs
from app.services.tennis.prop_sim import sim_prop_lines
from app.services.tennis.prop_snapshots import PROJECTION_VERSION, SNAPSHOT_ELIGIBILITY_POLICY
from app.services.tennis.track_record import TIER_RULE_VERSION, build_line_settlement, build_tier_grading
from tests.postgres.seed import START, add_match, add_odds, add_player, add_prop, before_start, count

pytestmark = pytest.mark.anyio

EVENT = date(2026, 5, 18)
CUTOFF = START + timedelta(days=5)
WINDOW = Window(EVENT, START.date())
SOURCE = SourceFile("ATP", "ATP", "2026.csv")


def _file(*matches: tuple[str, str, str]) -> str:
    """Winner, loser, round. The winner's 9 aces differ from TennisAbstract's 3 on purpose."""
    rows = []
    for winner, loser, round_name in matches:
        row = {"tourney_id": "2026-1", "tourney_name": "Synthetic Open", "tourney_date": "20260518",
               "surface": "Hard", "round": round_name, "score": "6-4 6-4", "winner_name": winner, "loser_name": loser}
        for side, aces, points in (("w", 9, (60, 40, 30, 12)), ("l", 2, (71, 46, 27, 15))):
            values = (aces, 1, 10, 1, 2, *points)
            fields = ("ace", "df", "SvGms", "bpSaved", "bpFaced", "svpt", "1stIn", "1stWon", "2ndWon")
            row.update({f"{side}_{name}": str(value) for name, value in zip(fields, values, strict=True)})
        rows.append(row)
    contents = StringIO()
    writer = csv.DictWriter(contents, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return contents.getvalue()


async def _load_file(db: AsyncSession, contents: str) -> None:
    counts, pending = Counts(), {}
    collect_rows(contents, SOURCE, EVENT, await get_player_name_index(db), pending, counts, until=EVENT)
    assert counts.bad_rows == counts.unknown == 0
    await upsert_player_match_stats(db, [stat for _, stat in pending.values()], source="tennismylife")


def _tennisabstract(player_id: int, opponent: str, result: str, aces: int) -> PlayerMatchStat:
    return PlayerMatchStat(
        player_id, f"ta-{player_id}-{opponent}", EVENT, "Hard", result, aces, 1, 10, 2, 1, 2, 1,
        opponent, "R32", "Synthetic Open", "6-4 6-4")


async def _finished(db: AsyncSession, key: str, names: tuple[str, str]) -> tuple[int, int, int]:
    p1, p2 = await add_player(db, names[0]), await add_player(db, names[1])
    match_id = await add_match(db, key, p1, p2, status="completed", winner=p1, score="6-4 6-4")
    await db.execute(text("UPDATE matches SET created_at = :at WHERE id = :id"),
                     {"at": before_start(days=2), "id": match_id})
    return p1, p2, match_id


async def _both_sources(db: AsyncSession) -> tuple[int, int, int]:
    """One finished match TennisAbstract already stores."""
    ana, bea, match_id = await _finished(db, "both", ("Ana One", "Bea Two"))
    await upsert_player_match_stats(
        db, [_tennisabstract(ana, "Bea Two", "W", 3), _tennisabstract(bea, "Ana One", "L", 4)])
    return ana, bea, match_id


async def test_the_lookup_returns_tennismylife_while_the_shared_join_keeps_tennisabstract(db: AsyncSession) -> None:
    ana, bea, match_id = await _both_sources(db)
    await _load_file(db, _file(("Ana One", "Bea Two", "R32")))
    pairs = [(ana, match_id), (bea, match_id)]

    found = await get_serve_points(db, pairs)
    shared = await get_box_score_candidates(db, pairs, sources=("tennisabstract", "tennismylife"))

    assert {pair: (row.points, row.source) for pair, row in found.items()} == {
        pairs[0]: (ServePoints(60, 40, 30, 12), "tennismylife"), pairs[1]: (ServePoints(71, 46, 27, 15), "tennismylife")}
    joined = {pair: context.join().candidate for pair, context in shared.items()}
    assert {pair: (row.source, row.aces) for pair, row in joined.items() if row} == {
        pairs[0]: ("tennisabstract", 3), pairs[1]: ("tennisabstract", 4)}


async def test_the_lookup_leaves_out_pairs_it_cannot_prove(db: AsyncSession) -> None:
    ana, _, match_id = await _both_sources(db)
    assert await get_serve_points(db, []) == {}
    assert await get_serve_points(db, [(ana, match_id)]) == {}
    await _load_file(db, _file(("Ana One", "Bea Two", "R32")).replace("60,40,30,12", "0,0,0,0"))
    assert await get_serve_points(db, [(ana, match_id)]) == {}


async def test_an_older_copy_without_serve_points_does_not_hide_them(db: AsyncSession) -> None:
    ana, _, match_id = await _both_sources(db)
    good = _file(("Ana One", "Bea Two", "R32"))
    # The same match stored earlier under another event id, before serve points were kept.
    await _load_file(db, good.replace("2026-1,", "2026-old,").replace("60,40,30,12", ",,,"))
    await _load_file(db, good)
    assert (await get_serve_points(db, [(ana, match_id)]))[(ana, match_id)].points == ServePoints(60, 40, 30, 12)


@pytest.mark.parametrize("other_name", ["Bea Two", "B. Two"])
@pytest.mark.parametrize("totals", [("60", "70"), ("70", "60")])
async def test_copies_that_disagree_on_serve_points_return_nothing(
    db: AsyncSession, totals: tuple[str, str], other_name: str,
) -> None:
    ana, _, match_id = await _both_sources(db)
    good = _file(("Ana One", "Bea Two", "R32"))
    for event, name, total in zip(("2026-1,", "2026-2,"), ("Bea Two", other_name), totals, strict=True):
        await _load_file(db, good.replace("2026-1,", event).replace("60,40,30,12", f"{total},40,30,12"))
        await db.execute(text("UPDATE player_match_stats SET opponent_name = :name WHERE service_points = :total"),
                         {"name": name, "total": int(total)})
    assert await get_serve_points(db, [(ana, match_id)]) == {}


async def test_copies_that_agree_on_serve_points_return_them(db: AsyncSession) -> None:
    ana, _, match_id = await _both_sources(db)
    good = _file(("Ana One", "Bea Two", "R32"))
    await _load_file(db, good)
    await _load_file(db, good.replace("2026-1,", "2026-2,"))
    assert (await get_serve_points(db, [(ana, match_id)]))[(ana, match_id)].points == ServePoints(60, 40, 30, 12)


async def test_serve_points_without_aces_or_double_faults_are_reported_and_checked(db: AsyncSession) -> None:
    ana, bea, match_id = await _both_sources(db)
    good = _file(("Ana One", "Bea Two", "R32"))
    await _load_file(db, good.replace(",9,1,10,", ",,,10,").replace(",2,1,10,", ",,,10,"))
    await _stamp_boxes(db)
    assert set(await get_serve_points(db, [(ana, match_id), (bea, match_id)])) == {(ana, match_id), (bea, match_id)}
    loaded = await load(db, OPTIONS)
    stages = loaded.report.tours[0].stages
    assert stages[SERVE_POINTS].counts == {"covered": 1}
    # The box-score rows keep the coverage report's rule: aces or double faults.
    assert stages[TML_BOX_SCORE].counts == {"missing": 1}
    assert total_check(loaded.checks or []).eligible == 2 and loaded.passed


async def test_another_meetings_serve_points_are_never_borrowed(db: AsyncSession) -> None:
    ana, _, match_id = await _both_sources(db)
    good = _file(("Ana One", "Bea Two", "R32"))
    await _load_file(db, good.replace("60,40,30,12", "0,0,0,0"))
    await _load_file(db, good.replace("2026-1,", "2026-2,").replace("6-4 6-4", "6-1 6-1"))
    await _stamp_boxes(db)
    assert await get_serve_points(db, [(ana, match_id)]) == {}
    checks = (await load(db, OPTIONS)).checks or []
    assert total_check(checks).lookup_failures == 0


async def test_a_later_blank_never_erases_serve_points(db: AsyncSession) -> None:
    ana, _, match_id = await _both_sources(db)
    good = _file(("Ana One", "Bea Two", "R32"))
    await _load_file(db, good)
    await _load_file(db, good.replace("60,40,30,12", ",,,"))
    assert (await get_serve_points(db, [(ana, match_id)]))[(ana, match_id)].points == ServePoints(60, 40, 30, 12)


async def _rolling(db: AsyncSession, player_id: int, aces: float) -> None:
    # Despite its name, aces_per_game holds aces per serve point.
    await upsert_rolling_stats(db, PlayerRollingStats(
        player_id, None, "last_52w", "overall", "all", 0.6, 0.64, 0.38, aces, 0.04, 0.8, 0.22, 30,
        first_in_pct=0.62, first_won_pct=0.72, second_won_pct=0.52, dominance_ratio=1.1,
        allowed_aces_per_sp=0.08, allowed_df_per_sp=0.04, allowed_hold_pct=0.78))


async def _freeze(db: AsyncSession, version: str, prop_id: int, player_id: int, match_id: int) -> None:
    await db.execute(text("""
        INSERT INTO prop_projection_snapshots (
            prop_id, projection_version, snapshot_at, player_id, match_id, stat_type, odds_type, line, start_time,
            recommendation, confidence, hit_probability, p_over, p_under, p_push, market_total_games,
            projection_status, projection_inputs, matches_count)
        VALUES (:prop, :version, :at, :player, :match, 'Aces', 'standard', 5.5, :start, 'OVER', 'LEAN', 0.6,
                0.6, 0.4, 0, 22.5, 'ok', CAST(:inputs AS jsonb), 30)
    """), {"prop": prop_id, "version": version, "at": before_start(hours=3), "player": player_id,
           "match": match_id, "start": START, "inputs": json.dumps({
               "snapshot_eligibility_policy": SNAPSHOT_ELIGIBILITY_POLICY, "match_status_at_capture": "scheduled",
               "source_start_time": START.isoformat(), "match_start_time": START.isoformat()})})


async def _grading(db: AsyncSession) -> dict[str, object]:
    """The settlement report, tier grading and adoption payload, through their production builders."""
    lines = await props.get_settleable_prizepicks_lines(db)
    tiers = await prop_snapshots.get_graded_prop_snapshots(db, TIER_RULE_VERSION)
    frozen = await prop_snapshots.get_prop_check_snapshots(db, PROJECTION_VERSION)
    pairs = sorted({(row.player_id, row.match_id) for rows in (lines, tiers, frozen) for row in rows})
    joins = {pair: context.join() for pair, context in (await get_box_score_candidates(db, pairs)).items()}
    check_lines = to_frozen_lines(frozen, joins)
    return {
        "settlement": build_line_settlement(lines, joins, CUTOFF),
        "tiers": build_tier_grading(tiers, joins, CUTOFF.date(), CUTOFF),
        "outcomes": sorted((line.player_id, line.match_id, line.outcome) for line in check_lines),
        "adoption": to_payload(check(check_lines, CUTOFF.date()), PROJECTION_VERSION, CUTOFF.date(), CUTOFF),
    }


async def _projections(db: AsyncSession, prop_id: int, now: datetime) -> list[dict[str, object]]:
    """The v3 row and the simulated v4 row of one upcoming line."""
    prop = await props.get_prizepicks_prop(db, prop_id)
    assert prop is not None
    v3 = await enrich_props(db, [prop], now=now)
    v4 = sim_prop_lines([prop], v3, await load_prop_inputs(db, [prop]))
    return [line.model_dump(mode="json") for line in (*v3, *v4)]


async def _values(db: AsyncSession) -> list[dict[str, object]]:
    rows = await db.execute(text("SELECT * FROM player_match_stats ORDER BY id"))
    return [{key: value for key, value in row.items() if key != "fetched_at"} for row in rows.mappings().all()]


async def test_a_reload_and_a_second_load_change_no_grading_or_projection(db: AsyncSession) -> None:
    ana, bea, both = await _both_sources(db)
    cat, _, only_tml = await _finished(db, "only-tml", ("Cat Three", "Dee Four"))
    for player_id, match_id in ((ana, both), (cat, only_tml)):
        prop_id = await add_prop(db, player_id, match_id, before_start(hours=4))
        for version in {TIER_RULE_VERSION, PROJECTION_VERSION}:
            await _freeze(db, version, prop_id, player_id, match_id)
    for player_id, aces in ((ana, 0.09), (cat, 0.05)):
        await _rolling(db, player_id, aces)
    later = START + timedelta(days=2)
    upcoming = await add_match(db, "next", ana, cat, day=later.date(), start=later)
    await add_odds(db, upcoming, "fanduel", -150, 130, START)
    await add_odds(db, upcoming, "fanduel", -110, -110, START, market="total_games", line=22.5)
    next_prop = await add_prop(db, ana, upcoming, START, start=later)
    now = START + timedelta(hours=1)

    grading, projections = await _grading(db), await _projections(db, next_prop, now)
    # The outputs must hold real answers, or comparing them would prove nothing.
    outcomes = {player_id: outcome for player_id, _, outcome in grading["outcomes"]}
    assert outcomes[ana] == "under" and outcomes[cat] == "no_candidate"
    assert all(row["stat_avg"] and 0 < row["p_over"] < 1 for row in projections)
    assert projections[0]["p_over"] != projections[1]["p_over"]

    contents = _file(("Ana One", "Bea Two", "R32"), ("Cat Three", "Dee Four", "R16"))
    await _load_file(db, contents)
    first_values, first_prints = await _values(db), await get_fingerprints(db, EVENT, EVENT)
    assert await _grading(db) == grading
    assert await _projections(db, next_prop, now) == projections

    await _load_file(db, contents)
    assert await _grading(db) == grading
    assert await _projections(db, next_prop, now) == projections
    assert await _values(db) == first_values
    assert await get_fingerprints(db, EVENT, EVENT) == first_prints
    assert await count(db, "player_match_stats") == 6
    assert [(p.source, p.rows, p.serve_rows) for p in first_prints] == [("tennisabstract", 2, 0), ("tennismylife", 4, 4)]


async def test_the_fingerprint_moves_with_a_value_and_ignores_the_fetch_time(db: AsyncSession) -> None:
    await _both_sources(db)
    await _load_file(db, _file(("Ana One", "Bea Two", "R32")))
    before = await get_fingerprints(db, EVENT, EVENT)
    await db.execute(text("UPDATE player_match_stats SET fetched_at = fetched_at + interval '1 day'"))
    assert await get_fingerprints(db, EVENT, EVENT) == before
    await db.execute(text("UPDATE player_match_stats SET service_points = 61 WHERE service_points = 60"))
    after = await get_fingerprints(db, EVENT, EVENT)
    assert (after[0], after[1].digest != before[1].digest) == (before[0], True)
    assert await get_fingerprints(db, EVENT + timedelta(days=1), CUTOFF.date()) == []


OPTIONS = Options(WINDOW, CUTOFF, None, True)


async def _stamp_boxes(db: AsyncSession) -> None:
    await db.execute(text("UPDATE player_match_stats SET fetched_at = :at"), {"at": START + timedelta(days=1)})


async def test_the_report_counts_stored_serve_points_and_passes_the_source_check(db: AsyncSession) -> None:
    await _both_sources(db)
    await _load_file(db, _file(("Ana One", "Bea Two", "R32")))
    await _stamp_boxes(db)

    loaded = await load(db, OPTIONS)

    assert loaded.report.tours[0].stages[SERVE_POINTS].counts == {"covered": 1}
    total = total_check(loaded.checks or [])
    assert (total.verdict, total.eligible, total.returned, total.both_sources) == ("PASS", 2, 2, 2)
    assert loaded.passed


async def test_the_source_check_fails_when_the_lookup_returns_nothing(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _both_sources(db)
    await _load_file(db, _file(("Ana One", "Bea Two", "R32")))
    await _stamp_boxes(db)

    async def nothing(_db: AsyncSession, _pairs: list[tuple[int, int]]) -> dict:
        return {}

    monkeypatch.setattr("app.repositories.player_match_stats.get_serve_points", nothing)
    loaded = await load(db, OPTIONS)
    assert total_check(loaded.checks or []).verdict == "FAIL"
    assert not loaded.passed


async def test_a_database_without_serve_points_is_insufficient_evidence(db: AsyncSession) -> None:
    await _both_sources(db)
    await _stamp_boxes(db)
    loaded = await load(db, OPTIONS)
    assert loaded.report.tours[0].stages[SERVE_POINTS].counts == {"missing": 1}
    assert total_check(loaded.checks or []).verdict == "INSUFFICIENT EVIDENCE"
    assert not loaded.passed


async def test_the_report_runs_read_only_and_the_database_refuses_a_write(migrated_url: str) -> None:
    engine = create_async_engine(migrated_url)
    try:
        async with AsyncSession(engine) as db:
            await begin_read_only_report(db)
            assert (await load(db, OPTIONS)).fingerprints == []
            with pytest.raises(DBAPIError, match="read-only transaction"):
                await db.execute(text("UPDATE player_match_stats SET aces = aces"))
    finally:
        await engine.dispose()
