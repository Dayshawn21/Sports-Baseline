"""Tennis match, odds, prediction and head-to-head SQL against a real Postgres."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.backtest.tennis_input_check import ServedRead, compare
from app.core.tennis_logit import HISTORY_START
from app.ingest import livetennis
from app.repositories import matches, players, predictions, tennis_match_context
from app.repositories.matches import MarketTotal
from app.repositories.props import Prop
from train_model import read_export
from tests.postgres.seed import (
    DAY, START, add_match, add_odds, add_player, add_prediction, before_start, count,
)

pytestmark = pytest.mark.anyio


async def _pair(db: AsyncSession) -> tuple[int, int]:
    return await add_player(db, "Ana One"), await add_player(db, "Bea Two")


async def test_a_second_upsert_updates_the_match_and_keeps_what_the_feed_left_blank(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    first = await matches.upsert_match(
        db, "k1", DAY, "atp", ana, bea, surface="clay", p1_rank=4, start_utc=START, livetennis_id=77)
    second = await matches.upsert_match(
        db, "k1", DAY + timedelta(days=1), "atp", ana, bea, status="completed", winner_id=bea, score="4-6 4-6")

    assert second == first
    assert await count(db, "matches") == 1
    match, meta = await matches.get_match(db, first)
    assert (match.match_date, match.status, match.winner_id, meta.score) == (
        DAY + timedelta(days=1), "completed", bea, "4-6 4-6")
    assert (match.tour, match.surface, match.p1_rank, match.livetennis_id) == ("ATP", "clay", 4, 77)


async def test_a_match_whose_key_changed_takes_its_provider_id_from_the_old_row(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    old = await matches.upsert_match(db, "old", DAY, "ATP", ana, bea, livetennis_id=77)
    new = await matches.upsert_match(db, "new", DAY, "ATP", ana, bea, livetennis_id=77)

    assert (await matches.get_match(db, old))[0].livetennis_id is None
    assert (await matches.get_match(db, new))[0].livetennis_id == 77


async def test_a_forked_player_hands_over_the_provider_id(db: AsyncSession) -> None:
    fork = await players.upsert_player(db, "A. One", "ATP", livetennis_id=9)
    real = await players.upsert_player(db, "Ana One", "ATP", livetennis_id=9)

    assert (await players.get_player_by_id(db, fork)).livetennis_id is None
    assert (await players.get_player_by_id(db, real)).livetennis_id == 9


async def test_a_player_resolves_by_accent_free_name_then_by_alias(db: AsyncSession) -> None:
    ana = await add_player(db, "Ána One")
    await players.upsert_alias(db, ana, "A. Uno", "manual")

    assert (await players.resolve_player(db, "ANA  one", "atp")).id == ana
    assert (await players.resolve_player(db, "a. uno", "atp")).id == ana
    assert await players.resolve_player(db, "Ana One", "wta") is None


async def test_the_latest_elo_is_by_date_and_a_rerun_replaces_that_date(db: AsyncSession) -> None:
    ana = await add_player(db, "Ana One")
    await players.upsert_elo(db, ana, DAY, 2000, 2010, 1990, None)
    await players.upsert_elo(db, ana, DAY - timedelta(days=7), 1800, None, None, None)
    await players.upsert_elo(db, ana, DAY, 2005, 2015, 1995, 1900)

    latest = await players.get_latest_elo(db, ana)
    assert (latest.as_of_date, latest.elo, latest.elo_hard, latest.elo_clay, latest.elo_grass) == (
        DAY, 2005, 2015, 1995, 1900)
    assert await count(db, "player_elo") == 2


async def test_current_odds_are_the_newest_run_and_draftkings_settles_a_tie(db: AsyncSession) -> None:
    match_id = await add_match(db, "k1", *await _pair(db))
    await add_odds(db, match_id, "DraftKings", -200, 170, before_start(hours=9))
    await add_odds(db, match_id, "FanDuel", -120, 100, before_start(hours=1))
    await add_odds(db, match_id, "DraftKings", -130, 110, before_start(hours=1))
    await add_odds(db, match_id, "Betfair Exchange", -125, 105, before_start(hours=1))
    await add_odds(db, match_id, "DraftKings", -110, -110, START, market="total_games", line=22.5)

    single = await matches.get_latest_odds(db, match_id)
    batch = await matches.get_latest_odds_batch(db, [match_id])
    every = await matches.get_all_market_odds_batch(db, [match_id])

    for odds in (single, batch[match_id], every[match_id]["moneyline"]):
        assert (odds["book"], odds["p1_odds"], odds["p2_odds"]) == ("DraftKings", -130, 110)
    assert float(every[match_id]["total_games"]["line"]) == 22.5


async def test_odds_history_stops_at_the_start_unless_the_start_is_unknown(db: AsyncSession) -> None:
    match_id = await add_match(db, "k1", *await _pair(db))
    await add_odds(db, match_id, "FanDuel", -120, 100, START)
    await add_odds(db, match_id, "FanDuel", -130, 110, before_start(hours=2))

    capped = await matches.get_odds_history(db, match_id, "moneyline", START)
    everything = await matches.get_odds_history(db, match_id, "moneyline", None)

    assert [row.p1_odds for row in capped] == [-130]
    assert [row.p1_odds for row in everything] == [-130, -120]


async def test_h2h_is_one_row_per_pair_and_surface_whichever_way_round_it_is_written(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    await matches.upsert_h2h(db, ana, bea, 1, 0)
    await matches.upsert_h2h(db, bea, ana, 2, 5)
    await matches.upsert_h2h(db, ana, bea, 3, 1, surface="clay")

    # A NULL surface must conflict with itself, which only NULLS NOT DISTINCT gives.
    assert await count(db, "h2h") == 2
    assert await matches.get_h2h(db, ana, bea) == {"p1_wins": 5, "p2_wins": 2}
    assert await matches.get_h2h(db, bea, ana) == {"p1_wins": 2, "p2_wins": 5}
    assert await matches.get_h2h(db, bea, ana, "clay") == {"p1_wins": 1, "p2_wins": 3}
    assert await matches.get_h2h(db, ana, bea, "grass") == {"p1_wins": 0, "p2_wins": 0}
    assert await matches.get_h2h_batch(db, [(bea, ana, None), (ana, bea, "clay")]) == {
        (bea, ana, None): {"p1_wins": 2, "p2_wins": 5},
        (ana, bea, "clay"): {"p1_wins": 3, "p2_wins": 1},
    }


async def test_match_history_counts_only_finished_matches_before_the_date(db: AsyncSession) -> None:
    ana, bea = await _pair(db)

    async def played(key: str, days_ago: int, winner: int | None, surface: str, status: str = "completed") -> None:
        # Alternate sides, so a query reading only p1 would miss half of them.
        sides = (ana, bea) if days_ago % 2 else (bea, ana)
        await add_match(db, key, *sides, day=DAY - timedelta(days=days_ago),
                        start=before_start(days=days_ago), status=status, winner=winner, surface=surface)

    await played("today", 0, bea, "grass")
    await played("cancelled", 1, None, "grass", status="cancelled")
    await played("d3", 3, ana, "clay")
    await played("d10", 10, ana, "hard")
    await played("d11", 11, bea, "hard")
    await played("d30", 30, ana, "hard")
    await played("d31", 31, ana, "hard")

    expected = {"rest_days": 3.0, "experience": 5.0, "matches_10d": 2.0, "matches_30d": 4.0,
                "streak": 2.0, "last_surface": "clay"}
    assert await matches.get_player_match_history(db, ana, DAY) == expected
    batch = await matches.get_player_match_history_batch(db, [ana, bea], DAY)
    assert batch == {ana: expected, bea: {**expected, "streak": -2.0}}


async def test_recent_results_are_the_newest_few_told_from_each_players_side(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    for days_ago, score in ((3, "6-1 6-2"), (2, "6-3 6-4"), (1, "7-5 6-0")):
        await add_match(db, f"d{days_ago}", ana, bea, day=DAY - timedelta(days=days_ago),
                        start=before_start(days=days_ago), status="completed", winner=ana, score=score)

    recent = await matches.get_recent_completed_matches(db, [ana, bea], DAY, limit=2)

    assert [(r.opponent_name, r.score, r.result) for r in recent[ana]] == [
        ("Bea Two", "7-5 6-0", "W"), ("Bea Two", "6-3 6-4", "W")]
    assert [(r.opponent_name, r.score, r.result) for r in recent[bea]] == [
        ("Ana One", "5-7 0-6", "L"), ("Ana One", "3-6 4-6", "L")]


async def test_a_prop_links_to_the_nearest_unplayed_match_within_twelve_hours(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    await add_match(db, "finished", ana, bea, start=START, status="completed", winner=ana)
    await add_match(db, "no-start", ana, bea, start=None)
    far = await add_match(db, "far", ana, bea, start=START + timedelta(hours=12))
    near = await add_match(db, "near", bea, ana, start=START + timedelta(hours=2))

    assert await matches.find_match_for_player(db, ana, DAY, START) == near
    # 12h away still links; a minute more does not, and only the undated match is left.
    assert await matches.find_match_for_player(db, ana, DAY, START + timedelta(hours=24)) == far
    late = await matches.find_match_for_player(db, ana, DAY, START + timedelta(hours=24, minutes=1))
    assert (await matches.get_match(db, late))[0].match_key == "no-start"


async def test_the_next_match_prefers_a_live_one_then_the_earliest(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    await add_match(db, "past", ana, bea, day=DAY - timedelta(days=1), start=before_start(days=1))
    await add_match(db, "later", ana, bea, start=START + timedelta(hours=5))
    sooner = await add_match(db, "sooner", bea, ana, start=START)
    upcoming = await matches.get_next_match(db, ana, DAY)
    assert (upcoming.match_id, upcoming.opponent_name) == (sooner, "Bea Two")

    live = await add_match(db, "live", ana, bea, start=START + timedelta(hours=9), status="live")
    assert (await matches.get_next_match(db, ana, DAY)).match_id == live


async def test_the_pre_start_market_ignores_prices_from_after_the_start(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    match_id = await add_match(db, "k1", ana, bea, status="completed", winner=ana, score="6-4 6-4", best_of=None)
    await add_odds(db, match_id, "FanDuel", -150, 130, before_start(hours=2))
    await add_odds(db, match_id, "FanDuel", -900, 600, START)
    await add_odds(db, match_id, "FanDuel", -105, -115, before_start(hours=2), market="total_games", line=22.5)
    await add_odds(db, match_id, "FanDuel", -110, -110, before_start(hours=1), market="total_games", line=9.5)
    await add_odds(db, match_id, "DraftKings", -110, -110, before_start(hours=1), market="total_games", line=23.5)
    await add_odds(db, match_id, "FanDuel", -110, -110, START, market="total_games", line=30.5)
    unpriced = await add_match(db, "k2", ana, bea, status="completed", winner=ana, score="6-0 6-0")
    await add_odds(db, unpriced, "FanDuel", -150, 130, before_start(hours=2))

    rows = await matches.get_pre_start_market_matches(db, DAY, DAY + timedelta(days=1), "FANDUEL")

    assert [(r.match_id, r.best_of, r.p1_odds, r.p2_odds, r.total_line, r.over_odds, r.under_odds) for r in rows] == [
        (match_id, 3, -150, 130, 22.5, -105, -115)]
    assert await matches.get_pre_start_market_matches(db, DAY - timedelta(days=1), DAY, "fanduel") == []


async def test_the_stored_prediction_is_the_last_before_the_start_with_the_price_it_saw(db: AsyncSession) -> None:
    match_id = await add_match(db, "k1", *await _pair(db))
    await add_prediction(db, match_id, 0.40, before_start(hours=9))
    await add_prediction(db, match_id, 0.60, before_start(hours=3))
    await add_prediction(db, match_id, 0.99, START)
    await add_odds(db, match_id, "DraftKings", -150, 130, before_start(hours=4))
    await add_odds(db, match_id, "FanDuel", None, 120, before_start(hours=3.5))
    await add_odds(db, match_id, "DraftKings", -300, 250, before_start(hours=2))

    stored = await predictions.get_prestart_prediction(db, match_id, START)

    assert (stored.p1_ensemble_prob, stored.p1_odds, stored.p2_odds) == (0.60, -150, 130)
    assert (stored.ensemble_weights, stored.quality_flags) == ({}, [])


async def test_grading_takes_the_close_from_the_same_book_across_its_rename(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    match_id = await add_match(db, "k1", ana, bea, status="completed", winner=bea, score="4-6 4-6")
    await add_match(db, "unpredicted", ana, bea, status="completed", winner=ana, score="6-0 6-0")
    await add_prediction(db, match_id, 0.60, before_start(hours=3))
    await add_prediction(db, match_id, 0.99, START)
    await add_odds(db, match_id, "betonline.ag", 100, -100, before_start(hours=4))
    await add_odds(db, match_id, "Bet365", 300, -300, before_start(hours=1))
    await add_odds(db, match_id, "DraftKings", -900, 900, before_start(minutes=5))
    await add_odds(db, match_id, "Bet365", -900, 900, START + timedelta(minutes=1))

    [graded] = await predictions.get_graded_predictions(db)

    assert (graded.match_id, graded.p1_won, graded.ensemble_prob) == (match_id, False, 0.60)
    assert graded.market_book == "betonline.ag"
    assert graded.market_prob == pytest.approx(0.5)
    # +300 implies 25% and -300 implies 75%, so there is no margin to remove.
    assert graded.closing_market_prob == pytest.approx(0.25)


async def test_grading_keeps_the_market_input_apart_from_the_reread_price(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    blind = await add_match(db, "k1", ana, bea, status="completed", winner=ana, score="6-4 6-4")
    await add_odds(db, blind, "DraftKings", 100, -100, before_start(hours=5))
    await add_odds(db, blind, "DraftKings", None, 120, before_start(hours=4))
    await add_prediction(db, blind, 0.60, before_start(hours=3))
    served = await add_match(db, "k2", ana, bea, status="completed", winner=ana, score="6-4 6-4",
                             start=START + timedelta(hours=1))
    await add_prediction(db, served, 0.60, before_start(hours=3), market=0.55)

    first, second = await predictions.get_graded_predictions(db)

    assert (first.served_market_prob, first.market_prob) == (None, pytest.approx(0.5))
    assert (second.served_market_prob, second.market_prob) == (0.55, None)


async def test_a_version_prefix_matches_its_underscore_literally(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    wanted = await add_match(db, "k1", ana, bea)
    other = await add_match(db, "k2", ana, bea)
    await add_prediction(db, wanted, 0.5, START, version="v4_beta")
    await add_prediction(db, other, 0.5, START, version="v4xbeta")

    assert await predictions.get_match_ids_with_model_prefix(db, "v4_") == {wanted}


async def test_a_shadow_pairs_only_with_the_served_prediction(db: AsyncSession) -> None:
    match_id = await add_match(db, "k1", *await _pair(db))
    early = await add_prediction(db, match_id, 0.40, before_start(hours=9))
    served = await add_prediction(db, match_id, 0.60, before_start(hours=3))
    await predictions.insert_prediction_shadow(db, early, "v4+s", 0.11)
    await predictions.insert_prediction_shadow(db, served, "v4+s", 0.66)
    await predictions.insert_prediction_shadow(db, served, "v4+other", 0.22)
    # Same suffix, but the shadow of another served version.
    await predictions.insert_prediction_shadow(db, served, "v3+s", 0.33)

    [row] = await predictions.get_shadow_check_rows(db, START, "+s")

    assert (row.match_id, row.ensemble_prob, row.shadow_prob) == (match_id, 0.60, 0.66)


async def test_the_own_elo_check_reads_the_last_prestart_prediction_of_each_finished_match_once(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    kept = await add_match(db, "k1", ana, bea, status="completed", winner=ana)
    repeat = await add_match(db, "k2", ana, bea, status="completed", winner=ana)
    for match_id in (kept, repeat):
        await add_prediction(db, match_id, 0.40, before_start(hours=9))
    await add_prediction(db, kept, 0.60, before_start(hours=3))
    await add_prediction(db, kept, 0.90, START + timedelta(hours=1))

    [row] = await predictions.get_own_elo_check_rows(db, DAY, DAY)

    assert (row.match_id, row.generated_at) == (kept, before_start(hours=3))
    assert await predictions.get_own_elo_check_rows(db, DAY + timedelta(days=1), DAY + timedelta(days=9)) == []


async def test_the_main_total_is_the_freshest_full_match_line(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    match_id = await add_match(db, "k1", ana, bea)
    prop = Prop(1, ana, "Ana One", match_id, "prizepicks", "Aces", 5, None, START, START)
    await add_odds(db, match_id, "DraftKings", -110, -110, before_start(hours=9), market="total_games", line=21.5)
    await add_odds(db, match_id, "FanDuel", -120, 100, before_start(hours=1), market="total_games", line=22.5)
    await add_odds(db, match_id, "FanDuel", -120, 100, START, market="total_games", line=9.5)

    assert await matches.get_market_totals(db, [prop]) == {match_id: MarketTotal(22.5, -120, 100)}
    assert await matches.get_opponent_ids(db, [prop]) == {(ana, match_id): bea, (bea, match_id): ana}


async def _repeated(db: AsyncSession, ana: int, bea: int) -> tuple[int, int]:
    """Ana's one win as the two feeds stored it: sides flipped, a day apart, the second cut short."""
    first = await add_match(db, "sofascore:1", ana, bea, day=DAY - timedelta(days=4), start=before_start(days=5),
                            status="completed", winner=ana, score="6-3 6-4", surface="Clay")
    second = await add_match(db, "livetennis:1", bea, ana, day=DAY - timedelta(days=5),
                             start=before_start(days=5) + timedelta(hours=3), status="completed",
                             winner=ana, score="3-6 4-5", surface="Hard")
    return first, second


async def test_a_match_stored_by_two_feeds_counts_once_everywhere(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    first, _ = await _repeated(db, ana, bea)

    history = await matches.get_player_match_history(db, ana, DAY)
    assert (history["experience"], history["matches_10d"], history["streak"], history["last_surface"]) == (
        1.0, 1.0, 1.0, "Clay")
    assert (await matches.get_player_match_history_batch(db, [ana], DAY))[ana] == history
    assert [tuple(row) for row in await matches.get_completed_results(db)] == [
        (DAY - timedelta(days=4), ana, bea, ana, "Clay")]
    assert [m.score for m in await matches.get_meetings(db, ana, bea, DAY)] == ["6-3 6-4"]
    assert [r.score for r in (await matches.get_recent_completed_matches(db, [bea], DAY))[bea]] == ["3-6 4-6"]
    assert [r.match_id for r in await matches.get_player_matches(db, bea)] == [first]
    assert [r.match_id for r in await matches.get_completed_match_scores(db, DAY - timedelta(days=30))] == [first]
    workload = await tennis_match_context.get_workload_matches(db, [ana, bea], DAY)
    assert {player: [m.match_id for m in played] for player, played in workload.items()} == {ana: [first], bea: [first]}


async def test_results_of_one_day_come_back_in_stored_order(db: AsyncSession) -> None:
    # The computed ELO walks these rows, so a changing order changes the ratings.
    people = [await add_player(db, f"Player {letter}") for letter in "ABCDEFGH"]
    yesterday = DAY - timedelta(days=1)
    pairs = [(a, b) for i, a in enumerate(people) for b in people[i + 1:]][::-1]
    ids = [await add_match(db, f"livetennis:{i}", a, b, day=yesterday, start=before_start(days=1))
           for i, (a, b) in enumerate(pairs)]
    # Finishing in another order moves the rows on disk, which an unordered read follows.
    for i, (a, b) in reversed(list(enumerate(pairs))):
        await add_match(db, f"livetennis:{i}", a, b, day=yesterday, start=before_start(days=1),
                        status="completed", winner=a, score="6-3 6-4")

    assert [(row[1], row[2]) for row in await matches.get_completed_results(db)] == pairs
    assert await matches.get_completed_result_ids(db) == set(ids)


async def test_results_before_the_validated_history_are_not_read(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    kept = await add_match(db, "a", ana, bea, day=HISTORY_START, start=None, status="completed", winner=ana)
    await add_match(db, "b", ana, bea, day=HISTORY_START - timedelta(days=9), start=None, status="completed", winner=ana)

    assert [row[0] for row in await matches.get_completed_results(db)] == [HISTORY_START]
    assert await matches.get_completed_result_ids(db) == {kept}


async def test_a_rematch_the_next_day_is_not_a_repeat(db: AsyncSession) -> None:
    # A lucky loser can meet the same opponent in qualifying and again a day later.
    ana, bea = await _pair(db)
    await add_match(db, "livetennis:1", ana, bea, day=DAY - timedelta(days=2), start=before_start(days=2),
                    status="completed", winner=ana)
    await add_match(db, "livetennis:2", ana, bea, day=DAY - timedelta(days=1), start=before_start(hours=22),
                    status="completed", winner=ana)

    assert len(await matches.get_completed_results(db)) == 2
    assert (await matches.get_player_match_history(db, ana, DAY))["experience"] == 2.0


async def test_the_copy_with_a_winner_is_kept_whatever_tour_it_was_filed_under(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    await add_match(db, "sofascore:1", ana, bea, status="completed", tour="WTA")
    decided = await add_match(db, "livetennis:1", ana, bea, status="completed", winner=bea, tour="ATP")

    assert [r.match_id for r in await matches.get_player_matches(db, ana)] == [decided]
    after = await matches.get_player_match_history(db, ana, DAY + timedelta(days=1))
    assert (after["experience"], after["streak"]) == (1.0, -1.0)


async def test_without_a_start_time_copies_match_within_one_day(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    for key, days_ago in (("sofascore:1", 9), ("livetennis:1", 10), ("livetennis:2", 7)):
        await add_match(db, key, ana, bea, day=DAY - timedelta(days=days_ago), status="completed", winner=ana,
                        start=None if key == "sofascore:1" else before_start(days=days_ago))

    assert [row[0] for row in await matches.get_completed_results(db)] == [
        DAY - timedelta(days=9), DAY - timedelta(days=7)]


def _feed_record(match_id: int, start: datetime, status: str = "completed", p1_name: str = "Ana One") -> dict:
    player = {"ranking": 5, "birthday": None, "tour": "atp"}
    record = livetennis.normalize_match({
        "id": match_id, "tour": "atp", "draw": "singles", "status": status, "surface": "clay",
        "scheduled_time": start.isoformat(), "tournament": "Rome", "round_code": "F", "format": "BO3",
        "winner": 1 if status == "completed" else None, "score": {"games": [[6, 6], [3, 4]]},
        "players": {"p1": {**player, "id": 901, "name": p1_name}, "p2": {**player, "id": 902, "name": "Bea Two"}},
    })
    assert record is not None
    return record


async def _ingest(db: AsyncSession, *records: dict) -> None:
    await livetennis.write_to_db(db, list(records), None, ingest_h2h=False, dry_run=False)


async def test_the_ingest_does_not_store_a_finished_match_under_a_second_key(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    await add_match(db, "sofascore:1", bea, ana, day=DAY + timedelta(days=1), status="completed", winner=ana)

    await _ingest(db, _feed_record(1, START + timedelta(hours=3)), _feed_record(2, START + timedelta(hours=28)))

    # The first is the stored match; the second, a day later, is a rematch.
    stored = await db.execute(text("SELECT match_key FROM matches ORDER BY match_key"))
    assert stored.scalars().all() == ["livetennis:2", "sofascore:1"]


async def test_the_ingest_still_finishes_a_match_it_already_stored(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    await add_match(db, "livetennis:8", ana, bea, status="cancelled")
    await _ingest(db, _feed_record(9, START, status="upcoming"))
    await add_match(db, "livetennis:7", ana, bea, status="completed", winner=ana)

    await _ingest(db, _feed_record(9, START))

    row = (await db.execute(text("SELECT status, winner_id FROM matches WHERE match_key = 'livetennis:9'"))).one()
    assert tuple(row) == ("completed", ana)
    assert len(await matches.get_completed_results(db)) == 1


async def test_the_ingest_files_another_spelling_under_the_stored_player(db: AsyncSession) -> None:
    barrios = await add_player(db, "Tomas Barrios Vera")
    bea = await add_player(db, "Bea Two")
    await add_match(db, "sofascore:1", barrios, bea, status="completed", winner=barrios)

    await _ingest(db, _feed_record(1, START + timedelta(hours=3), p1_name="Tomas Vera Barrios"),
                  _feed_record(2, START + timedelta(hours=28), p1_name="Tomas Vera Barrios"))

    assert await count(db, "players") == 2
    assert (await players.resolve_player(db, "Tomas Vera Barrios", "ATP")).id == barrios
    # One id lets the ingest recognise the first match as already stored.
    stored = await db.execute(text("SELECT match_key, p1_id FROM matches ORDER BY match_key"))
    assert [tuple(row) for row in stored] == [("livetennis:2", barrios), ("sofascore:1", barrios)]


async def test_an_alias_moves_the_provider_id_off_a_row_stored_under_the_old_spelling(db: AsyncSession) -> None:
    barrios = await add_player(db, "Tomas Barrios Vera")
    fork = (await db.execute(text("""
        INSERT INTO players (name, name_norm, tour, livetennis_id)
        VALUES ('Tomas Vera Barrios', 'tomas vera barrios', 'ATP', 901) RETURNING id
    """))).scalar_one()

    await _ingest(db, _feed_record(1, START, p1_name="Tomas Vera Barrios"))

    assert (await players.get_player_by_id(db, fork)).livetennis_id is None
    assert (await players.get_player_by_id(db, barrios)).livetennis_id == 901
    assert (await db.execute(text("SELECT p1_id FROM matches"))).scalar_one() == barrios


async def test_a_stored_match_follows_a_player_who_now_resolves_to_another_row(db: AsyncSession) -> None:
    barrios = await add_player(db, "Tomas Barrios Vera")
    bea = await add_player(db, "Bea Two")
    fork = (await db.execute(text("""
        INSERT INTO players (name, name_norm, tour)
        VALUES ('Tomas Vera Barrios', 'tomas vera barrios', 'ATP') RETURNING id
    """))).scalar_one()
    await add_match(db, "livetennis:1", fork, bea)

    await _ingest(db, _feed_record(1, START, p1_name="Tomas Vera Barrios"))

    row = (await db.execute(text("SELECT p1_id, p2_id, winner_id FROM matches"))).one()
    assert tuple(row) == (barrios, bea, barrios)


async def test_a_feed_that_swaps_sides_keeps_the_stored_sides(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    await add_match(db, "k1", ana, bea)
    await add_match(db, "k1", bea, ana, status="completed", winner=bea)

    # Stored odds and predictions are by side, so the sides must not move under them.
    row = (await db.execute(text("SELECT p1_id, p2_id, winner_id FROM matches"))).one()
    assert tuple(row) == (ana, bea, bea)


@pytest.mark.parametrize("kept_side", [1, 2])
async def test_a_swapped_feed_still_moves_a_player_who_now_resolves_to_another_row(
    db: AsyncSession, kept_side: int,
) -> None:
    old, bea = await _pair(db)
    kept = await add_player(db, "Ana Kept")
    stored, swapped = ((old, bea), (bea, kept)) if kept_side == 1 else ((bea, old), (kept, bea))
    await add_match(db, "k1", *stored)
    await add_match(db, "k1", *swapped, status="completed", winner=kept)

    row = (await db.execute(text("SELECT p1_id, p2_id, winner_id FROM matches"))).one()
    assert tuple(row) == ((kept, bea, kept) if kept_side == 1 else (bea, kept, kept))


async def test_the_input_check_finds_no_difference_on_stored_matches(db: AsyncSession) -> None:
    people = [await add_player(db, name) for name in ("Ana One", "Bea Two", "Cal Three", "Dee Four")]
    ana, bea, cal, dee = people
    for i, (a, b, days) in enumerate([(ana, bea, 9), (cal, dee, 9), (bea, cal, 9), (dee, ana, 5), (ana, bea, 2)]):
        await add_match(db, f"livetennis:{i}", a, b, day=DAY - timedelta(days=days), start=before_start(days=days),
                        status="completed", winner=a if i % 2 else b, score="6-3 6-4", surface="Hard")
    await add_match(db, "livetennis:0", ana, bea, day=DAY - timedelta(days=9), start=before_start(days=9),
                    status="completed", winner=bea, score="6-3 6-4", surface="Hard")

    served = ServedRead(await matches.get_completed_results(db), await matches.get_completed_result_ids(db))
    result = compare(await read_export(db), served)
    assert result.compared == {"ATP": 5}
    assert result.differences.empty and result.only_training == result.only_served == set()


async def test_the_ingest_skips_a_match_that_names_another_circuits_player(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    man, rival = await add_player(db, "Carl Three"), await add_player(db, "Dan Four")
    for n in (1, 2):
        await add_match(db, f"w{n}", ana, await add_player(db, f"Woman {n}"), tour="WTA", status="completed", winner=ana)
        await add_match(db, f"m{n}", bea, man if n == 1 else rival, tour="ATP", status="completed", winner=bea)

    await _ingest(db, _feed_record(50, START + timedelta(days=5)))

    assert await count(db, "matches") == 4
    assert (await players.get_player_by_id(db, ana)).livetennis_id is None


async def test_the_ingest_skips_a_name_that_arrives_with_another_players_id(db: AsyncSession) -> None:
    real = await players.upsert_player(db, "Zoe One", "ATP", livetennis_id=901)
    ana, _ = await _pair(db)

    await _ingest(db, _feed_record(50, START))

    assert await count(db, "matches") == 0
    assert (await players.get_player_by_id(db, real)).livetennis_id == 901
    assert (await players.get_player_by_id(db, ana)).livetennis_id is None


async def test_the_ingest_checks_an_alias_as_the_player_it_stands_for(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    await players.upsert_alias(db, ana, "Nickname", "manual")
    await players.upsert_player(db, "Ana One", "ATP", livetennis_id=901)

    await _ingest(db, _feed_record(50, START, p1_name="Nickname"))

    assert await count(db, "matches") == 1


async def test_the_served_check_flags_a_repeat_and_reads_the_last_prestart_forecast(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    kept = await add_match(db, "k1", ana, bea, status="completed", winner=ana)
    repeat = await add_match(db, "k2", ana, bea, status="completed", winner=ana)
    for match_id in (kept, repeat):
        await add_prediction(db, match_id, 0.40, before_start(hours=9), market=0.45)
    await add_prediction(db, kept, 0.60, before_start(hours=3), market=0.55)
    await add_prediction(db, kept, 0.90, START + timedelta(hours=1), market=0.95)
    [tour] = (await db.execute(text("SELECT DISTINCT tour FROM matches"))).scalars().all()

    first, second = await predictions.get_served_check_rows(db, tour, START)

    assert (first.match_id, first.ensemble_prob, first.market_prob, first.repeat) == (kept, 0.60, 0.55, False)
    assert (second.match_id, second.repeat) == (repeat, True)
    assert await predictions.get_served_check_rows(db, "OTHER", START) == []


async def test_finished_flags_say_whether_a_match_was_played_out_never_who_won(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    played = await add_match(db, "k1", ana, bea, status="completed", winner=ana, score="6-4 6-4")
    retired = await add_match(db, "k2", ana, bea, status="completed", winner=bea, score="6-4 2-1")
    no_winner = await add_match(db, "k3", ana, bea, status="completed")
    other = await add_match(db, "k4", ana, bea, status="completed", winner=ana, score="6-4 6-4")

    flags = await predictions.get_finished_flags(db, [played, retired, no_winner])

    assert flags == {played: True, retired: False} and other not in flags


async def test_closing_probs_keep_the_forecasts_book_and_only_the_asked_matches(db: AsyncSession) -> None:
    ana, bea = await _pair(db)
    asked = await add_match(db, "k1", ana, bea)
    other = await add_match(db, "k2", ana, bea)
    for match_id in (asked, other):
        await add_odds(db, match_id, "betonline.ag", 100, -100, before_start(hours=5))
        await add_prediction(db, match_id, 0.60, before_start(hours=3))
        await add_odds(db, match_id, "Bet365", 300, -300, before_start(hours=1))
        await add_odds(db, match_id, "DraftKings", -900, 900, before_start(minutes=30))
        await add_odds(db, match_id, "Bet365", -900, 900, START + timedelta(minutes=1))

    assert await predictions.get_closing_market_probs(db, [asked]) == {asked: pytest.approx(0.25)}
