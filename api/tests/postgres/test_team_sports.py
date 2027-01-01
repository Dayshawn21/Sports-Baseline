"""Shared team-sport SQL against a real Postgres: sport scoping, pre-game prices, frozen rows."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.data_freshness import preseason_key
from app.core.game_odds import GameMarket
from app.core.odds_providers import ODDS_API_IO, PINNODDS, THE_ODDS_API_US
from app.core.prop_predictions import PropPredictionRow
from app.repositories import data_freshness, nba, nhl, report_snapshots, soccer_slate, sport_game_odds, sport_props
from tests.postgres.seed import DAY, START, add_game, add_team, before_start, count

pytestmark = pytest.mark.anyio

NOW = datetime.now(timezone.utc)
SPREAD = GameMarket("spread", -3.5, "BOS", "NYK", -110, -110, 0.5, 0.5, {"key": "spreads"})


async def _game(db: AsyncSession, sport: str = "nba", start: datetime | None = None, **fields: str) -> int:
    source = str(await count(db, "sport_games"))
    home, away = await add_team(db, sport, f"H{source}"), await add_team(db, sport, f"A{source}")
    return await add_game(db, sport, source, home, away, start=start, **fields)


async def test_the_same_team_code_belongs_to_each_sport_separately(db: AsyncSession) -> None:
    celtics = await nba.upsert_team(db, "BOS", "Celtics")
    bruins = await nhl.upsert_team(db, "BOS", "Bruins")

    assert await nba.upsert_team(db, "BOS", "Boston Celtics") == celtics != bruins
    names = (await db.execute(text("SELECT sport, name FROM sport_teams ORDER BY sport"))).fetchall()
    assert [tuple(row) for row in names] == [("nba", "Boston Celtics"), ("nhl", "Bruins")]


async def test_freshness_keeps_preseason_starts_apart(db: AsyncSession) -> None:
    await _game(db, "nba", START, game_type="PRE")
    await _game(db, "nba", START + timedelta(hours=1), game_type="REG")
    await _game(db, "nhl", START, game_type="PST")

    assert await data_freshness.game_starts(db, START, timedelta(hours=2)) == {
        preseason_key("nba"): [START], "nba": [START + timedelta(hours=1)], "nhl": [START],
    }


async def test_a_books_freshness_ignores_other_books_and_providers(db: AsyncSession) -> None:
    game_id = await _game(db, "nhl", NOW + timedelta(hours=1))
    for provider, book in ((THE_ODDS_API_US, "draftkings"), (ODDS_API_IO, "fanduel")):
        await sport_game_odds.insert_snapshot(db, "nhl", game_id, provider, book, SPREAD, game_types=["REG"])

    names = ["nhl draftkings book", "nhl fanduel book", "nfl fanduel book"]
    newest = {seen.name: seen.newest for seen in await data_freshness.newest_writes(db, names)}
    assert [newest[name] is not None for name in names] == [False, True, False]


async def test_the_game_index_never_crosses_sports(db: AsyncSession) -> None:
    nba_bos, nba_nyk = await add_team(db, "nba", "BOS"), await add_team(db, "nba", "NYK")
    nhl_bos, nhl_nyr = await add_team(db, "nhl", "BOS"), await add_team(db, "nhl", "NYR")
    nba_game = await add_game(db, "nba", "1", nba_bos, nba_nyk, start=START)
    await add_game(db, "nhl", "1", nhl_bos, nhl_nyr, start=START)

    assert await sport_props.get_game_index(db, "nba") == {("BOS", DAY): nba_game, ("NYK", DAY): nba_game}


@pytest.mark.parametrize(("start", "status", "game_type", "sport", "stored"), [
    (NOW + timedelta(hours=1), "scheduled", "REG", "nba", True),
    (None, "scheduled", "REG", "nba", True),
    (NOW - timedelta(minutes=1), "scheduled", "REG", "nba", False),
    (NOW + timedelta(hours=1), "final", "REG", "nba", False),
    (NOW + timedelta(hours=1), "scheduled", "PRE", "nba", False),
    (NOW + timedelta(hours=1), "scheduled", "REG", "nhl", False),
])
async def test_a_price_is_stored_only_for_this_sports_unstarted_game(
    db: AsyncSession, start: datetime | None, status: str, game_type: str, sport: str, stored: bool,
) -> None:
    game_id = await _game(db, sport, start, status=status, game_type=game_type)

    row_id = await sport_game_odds.insert_snapshot(
        db, "nba", game_id, THE_ODDS_API_US, "draftkings", SPREAD, game_types=["REG"], event_id=12)

    assert (row_id is not None) is stored
    rows = (await db.execute(text(
        "SELECT line, first_side, second_side, raw_json FROM sport_game_odds"))).fetchall()
    assert [tuple(row) for row in rows] == (
        [(Decimal("-3.5"), "BOS", "NYK", {"key": "spreads", "event_id": 12})] if stored else [])


async def _line(db: AsyncSession, sport: str, game_id: int, **raw: object) -> int:
    await sport_props.insert_prop_line(
        db, sport, provider="prizepicks", provider_prop_id="p1", market="Points", segment="full",
        line=Decimal("20.5"), start_time=START, player_id=None, game_id=game_id, odds_type=None, raw=raw)
    return (await db.execute(text("SELECT max(id) FROM sport_prop_lines"))).scalar_one()


async def test_relinking_touches_only_the_named_sports_line(db: AsyncSession) -> None:
    game_id = await _game(db)
    line_id = await _line(db, "nba", game_id, player_name="Ana", player_team="BOS",
                          source={"attributes": {"odds_type": "demon"}})
    await _line(db, "nhl", await _game(db, "nhl"), player_name="Bea")

    await sport_props.set_line_linkage(db, "nhl", line_id, None, None, "goblin")
    [line] = await sport_props.get_lines_for_relink(db, "nba")
    assert (line["id"], line["player_name"], line["player_team"]) == (line_id, "Ana", "BOS")
    assert (line["game_id"], line["odds_type"], line["provider_odds_type"]) == (game_id, None, "demon")

    await sport_props.set_line_linkage(db, "nba", line_id, None, None, "goblin")
    [line] = await sport_props.get_lines_for_relink(db, "nba")
    assert (line["game_id"], line["odds_type"]) == (None, "goblin")


async def test_the_newest_nhl_pull_ignores_other_sports_providers_and_segments(db: AsyncSession) -> None:
    async def pull(at: datetime, sport: str = "nhl", provider: str = "prizepicks", segment: str = "full_game") -> None:
        # No game: a pull counts whichever games it lists, or fails to link.
        await sport_props.insert_prop_line(
            db, sport, provider=provider, provider_prop_id="p1", market="points", segment=segment,
            line=Decimal("0.5"), start_time=START, player_id=None, game_id=None, odds_type="goblin", raw={})
        await db.execute(text("""
            UPDATE sport_prop_lines SET fetched_at = :at WHERE id = (SELECT max(id) FROM sport_prop_lines)
        """), {"at": at})

    assert await nhl.get_newest_prop_pull(db) is None

    newest, later = START - timedelta(hours=3), START - timedelta(hours=1)
    await pull(START - timedelta(hours=6))
    await pull(newest)
    await pull(later, sport="nba")
    await pull(later, provider="underdog")
    await pull(later, segment="p1")

    assert await nhl.get_newest_prop_pull(db) == newest


async def test_a_frozen_prediction_is_never_overwritten(db: AsyncSession) -> None:
    line_id = await _line(db, "nba", await _game(db))

    def row(projection: float, over_version: str | None) -> PropPredictionRow:
        return PropPredictionRow(line_id, "v1", over_version, projection, 0.6, 0.4, 0.1, ["thin"], {"min": 30.5}, START)

    assert await sport_props.insert_prop_predictions(db, "nba", [row(21.5, None), row(22.5, "o1")]) == 2
    # No over-probability version is still a version: NULL must conflict with NULL.
    assert await sport_props.insert_prop_predictions(db, "nba", [row(99, None), row(23.5, "o2")]) == 1

    stored = (await db.execute(text("""
        SELECT over_probability_version, projection, quality_flags, feature_snapshot, generated_at
        FROM sport_prop_predictions ORDER BY id
    """))).fetchall()
    assert [(r[0], float(r[1])) for r in stored] == [(None, 21.5), ("o1", 22.5), ("o2", 23.5)]
    assert tuple(stored[0][2:]) == (["thin"], {"min": 30.5}, START)


async def test_a_report_snapshot_is_replaced_per_report_and_season(db: AsyncSession) -> None:
    await report_snapshots.upsert_snapshot(db, "slate", 2025, {"v": 0}, before_start(days=9))
    await report_snapshots.upsert_snapshot(db, "slate", 2026, {"v": 1}, before_start(days=1))
    await report_snapshots.upsert_snapshot(db, "slate", 2026, {"v": 2}, START)

    latest = await report_snapshots.get_snapshot(db, "slate", 2026)
    assert (latest.payload, latest.computed_at) == ({"v": 2}, START)
    assert (await report_snapshots.get_snapshot(db, "slate", 2025)).payload == {"v": 0}
    assert await report_snapshots.get_snapshot(db, "other", 2026) is None


async def test_the_soccer_price_is_pinnacles_last_before_kick_off(db: AsyncSession) -> None:
    game_id = await _game(db, "soccer", START)

    async def price(home_odds: int, fetched_at: datetime, book: str = "pinnacle", provider: str = PINNODDS) -> None:
        await db.execute(text("""
            INSERT INTO sport_game_odds (sport, game_id, provider, book, market, first_side, second_side, first_odds,
                second_odds, draw_odds, first_market_prob, second_market_prob, draw_market_prob, raw_json, fetched_at)
            VALUES ('soccer', :game_id, :provider, :book, 'moneyline_3way', 'H', 'A', :odds, 200, 250,
                0.4, 0.3, 0.3, '{}', :fetched_at)
        """), {"game_id": game_id, "provider": provider, "book": book, "odds": home_odds, "fetched_at": fetched_at})

    await price(120, before_start(hours=5))
    await price(140, before_start(hours=1))
    await price(999, START)
    await price(998, before_start(minutes=1), book="other")
    await price(997, before_start(minutes=1), provider=THE_ODDS_API_US)

    assert [row["first_odds"] for row in await soccer_slate.get_latest_three_way(db, [game_id])] == [140]
    assert [row["first_odds"] for row in await soccer_slate.get_three_way_history(db, game_id)] == [120, 140]
