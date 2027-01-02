"""PrizePicks board, settlement and freezing SQL against a real Postgres."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import prop_snapshots, props
from app.services.tennis.prop_snapshots import SNAPSHOT_ELIGIBILITY_POLICY, PropProjectionSnapshot
from tests.postgres.seed import START, add_match, add_odds, add_player, add_prop, before_start, count

pytestmark = pytest.mark.anyio

# The board reads the last 24 hours by the database clock, so these rows cannot use fixed dates.
NOW = datetime.now(timezone.utc)
SOON = NOW + timedelta(hours=6)


async def _match(db: AsyncSession, key: str = "k1", start: datetime = SOON, **fields: object) -> tuple[int, int, int]:
    ana, bea = await add_player(db, "Ana One"), await add_player(db, "Bea Two", "WTA")
    return ana, bea, await add_match(db, key, ana, bea, day=start.date(), start=start, **fields)


async def test_the_board_shows_each_line_once_at_its_latest_fetch(db: AsyncSession) -> None:
    ana, _, match_id = await _match(db)
    await add_prop(db, ana, match_id, NOW - timedelta(hours=5), start=SOON)
    latest = await add_prop(db, ana, match_id, NOW - timedelta(hours=1), start=SOON)
    moved = await add_prop(db, ana, match_id, NOW - timedelta(hours=1), start=SOON, line=6.5)
    await add_prop(db, ana, match_id, NOW - timedelta(hours=25), start=SOON, line=7.5)
    await add_prop(db, ana, match_id, NOW, start=SOON, line=8.5, raw={"withdrawn": True})
    await add_prop(db, ana, match_id, NOW, start=SOON, source="other")

    board = await props.get_today_props(db, "prizepicks")

    assert {prop.id: float(prop.line) for prop in board} == {latest: 5.5, moved: 6.5}
    prop = next(prop for prop in board if prop.id == latest)
    assert (prop.player_name, prop.match_id, prop.match_link_invalid) == ("Ana One", match_id, False)
    assert (prop.surface, prop.best_of, prop.player_tour, prop.p1_tour, prop.p2_tour) == ("hard", 3, "ATP", "ATP", "WTA")


async def test_the_board_reads_only_the_matches_its_lines_name(db: AsyncSession) -> None:
    ana, bea, match_id = await _match(db, tour="CHALLENGER")
    await add_match(db, "unused", ana, bea, day=SOON.date(), start=SOON)

    assert await props.get_board_matches(db, []) == []
    [match] = await props.get_board_matches(db, [match_id])

    assert (match.match_id, match.p1_id, match.p1_name, match.p2_id, match.p2_name) == (
        match_id, ana, "Ana One", bea, "Bea Two")
    assert (match.tour, match.p1_tour, match.p2_tour, match.surface, match.best_of, match.start_utc) == (
        "CHALLENGER", "ATP", "WTA", "hard", 3, SOON)


async def test_an_unlinked_prop_finds_a_match_that_was_stored_later(db: AsyncSession) -> None:
    ana, bea, match_id = await _match(db)
    prop_start = SOON - timedelta(hours=11)
    # Closer in time, but already played.
    await add_match(db, "done", ana, bea, day=prop_start.date(), start=prop_start, status="completed", winner=ana)
    prop_id = await add_prop(db, ana, None, NOW, start=prop_start)

    prop = await props.get_prizepicks_prop(db, prop_id)

    assert (prop.match_id, prop.match_start_time, prop.match_link_invalid) == (match_id, SOON, False)


async def test_a_prop_linked_to_yesterdays_finished_match_moves_to_todays(db: AsyncSession) -> None:
    ana, bea, today = await _match(db)
    old_start = SOON - timedelta(hours=23)
    yesterday = await add_match(db, "old", ana, bea, day=old_start.date(), start=old_start,
                                status="completed", winner=ana, surface="clay")
    prop_id = await add_prop(db, ana, yesterday, NOW, start=SOON)

    prop = await props.get_prizepicks_prop(db, prop_id)

    assert (prop.match_id, prop.surface, prop.match_link_invalid) == (today, "hard", False)


async def test_a_wrong_link_with_nothing_to_replace_it_is_flagged(db: AsyncSession) -> None:
    ana, _, finished = await _match(db, start=SOON - timedelta(hours=23), status="completed")
    prop_id = await add_prop(db, ana, finished, NOW, start=SOON)

    assert (await props.get_prizepicks_prop(db, prop_id)).match_link_invalid is True


async def test_book_lines_treat_bet365_and_its_old_name_as_one_book(db: AsyncSession) -> None:
    _, _, match_id = await _match(db)
    await add_odds(db, match_id, "betonline.ag", -110, -110, NOW - timedelta(hours=5), market="spread", line=-1.5)
    await add_odds(db, match_id, "Bet365", -120, 100, NOW - timedelta(hours=1), market="spread", line=-0.5)
    await add_odds(db, match_id, "FanDuel", -115, -105, NOW - timedelta(hours=1), market="spread", line=-2.5)

    lines = await props.get_today_match_odds_as_props(db, ["Bet365", "betonline.ag"])

    assert [(p.source, float(p.line), p.p1_odds, p.player_name) for p in lines] == [
        ("bet365", -0.5, -120, "Ana One vs Bea Two")]


async def test_settlement_grades_the_last_board_before_the_start(db: AsyncSession) -> None:
    ana, bea, match_id = await _match(db, start=START, status="completed", winner=None, score="6-4 6-4")
    unsettled = await props.get_settleable_prizepicks_lines(db)
    await add_match(db, "k1", ana, bea, status="completed", winner=ana, score="6-4 6-4")

    await add_prop(db, bea, match_id, before_start(hours=9), line=4.5)
    closing = await add_prop(db, bea, match_id, before_start(hours=2), line=5.5,
                             raw={"attributes": {"is_promo": True}})
    await add_prop(db, bea, match_id, START, line=6.5)
    await add_prop(db, bea, match_id, before_start(hours=1), stat="Double Faults",
                   start=START + timedelta(hours=13))

    lines = await props.get_settleable_prizepicks_lines(db)

    assert unsettled == []
    assert [(x.prop_id, x.line, x.player_is_p1, x.is_live, x.is_promo) for x in lines] == [
        (closing, 5.5, False, False, True)]


async def test_a_rerun_refreshes_todays_line_in_place_and_a_new_line_is_added(db: AsyncSession) -> None:
    ana, _, match_id = await _match(db)

    async def store(line: float, player: int | None = ana, name: str = "Ana One") -> int:
        return await props.store_today_prop(
            db, player, match_id, "prizepicks", "Aces", line, None, SOON, {"player_name": name})

    first = await store(5.5)
    assert await store(5.5) == first
    assert await store(6.5) != first
    unmatched = await store(5.5, None, "Nobody Known")
    assert await store(5.5, None, "Nobody Known") == unmatched
    assert await store(5.5, None, "Somebody Else") != unmatched
    assert await count(db, "props") == 4


def _snapshot(prop_id: int, player_id: int, match_id: int, taken: datetime, start: datetime) -> PropProjectionSnapshot:
    return PropProjectionSnapshot(
        prop_id=prop_id, projection_version="v1", player_id=player_id, match_id=match_id, stat_type="Aces",
        odds_type="standard", line=5.5, start_time=start, recommendation="over", confidence="high",
        hit_probability=0.6, p_over=0.6, p_under=0.4, p_push=0.0, stat_avg=6.1, ev_pct=None, break_even_pct=None,
        matches_count=10, market_total_games=22.5, projection_status="ok", data_quality_flags=["thin", "old"],
        projection_inputs={
            "snapshot_eligibility_policy": SNAPSHOT_ELIGIBILITY_POLICY, "match_status_at_capture": "scheduled",
            "source_start_time": start.isoformat(), "match_start_time": start.isoformat(),
        },
        snapshot_at=taken,
    )


async def test_a_projection_freezes_once_and_never_after_the_start(db: AsyncSession) -> None:
    ana, _, match_id = await _match(db)
    good, started, moved_up, stale_feed, future = [
        await add_prop(db, ana, match_id, NOW, start=SOON) for _ in range(5)]
    past = NOW - timedelta(hours=1)
    fresh = _snapshot(good, ana, match_id, NOW, SOON)
    late = _snapshot(started, ana, match_id, past - timedelta(hours=1), past)
    # The board still says SOON, but the match feed already moved the start into the past.
    rescheduled = _snapshot(moved_up, ana, match_id, NOW, SOON)
    rescheduled = replace(rescheduled, projection_inputs={
        **rescheduled.projection_inputs, "match_start_time": past.isoformat()})

    # The line's own start has passed although both feeds still say it is ahead.
    outdated = replace(late, prop_id=stale_feed, projection_inputs=fresh.projection_inputs)
    # Stamped after the start it claims to precede.
    misdated = replace(fresh, prop_id=future, snapshot_at=SOON + timedelta(hours=1), projection_inputs=_snapshot(
        future, ana, match_id, NOW, SOON + timedelta(hours=9)).projection_inputs)

    first = await prop_snapshots.insert_prop_projection_snapshots(
        db, [fresh, late, rescheduled, outdated, misdated])
    again = await prop_snapshots.insert_prop_projection_snapshots(db, [replace(fresh, line=9.5)])

    assert (first.inserted, first.already_stored, first.rejected_started) == (1, 0, 4)
    assert (again.inserted, again.already_stored, again.rejected_started) == (0, 1, 0)


async def test_pulling_a_line_keeps_the_ones_with_a_frozen_projection(db: AsyncSession) -> None:
    ana, _, match_id = await _match(db)
    kept, frozen, pulled = [
        await props.store_today_prop(db, ana, match_id, "prizepicks", "Aces", line, None, SOON)
        for line in (4.5, 5.5, 6.5)
    ]
    other_source = await props.store_today_prop(db, ana, match_id, "other", "Aces", 5.5, None, SOON)
    await prop_snapshots.insert_prop_projection_snapshots(db, [_snapshot(frozen, ana, match_id, NOW, SOON)])

    result = await props.retire_pulled_today_props(db, "prizepicks", [kept])

    assert (result.deleted, result.withdrawn) == (1, 1)
    assert await count(db, "prop_projection_snapshots") == 1
    assert {prop.id for prop in await props.get_today_props(db)} == {kept, other_source}
    assert await props.get_prizepicks_prop(db, frozen) is not None
    assert await props.get_prizepicks_prop(db, pulled) is None
