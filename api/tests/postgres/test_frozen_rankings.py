"""Which frozen prop predictions each sport grades: these rows decide whether a model is adopted.

Five readers copy the same rules (F-51), so the shared tests run against every one.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from types import ModuleType

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nfl_targets_projection import NFL_TARGETS_MODEL_VERSION
from app.core.nfl_volume_anchor import NFL_VOLUME_ANCHOR_VERSION
from app.core.nfl_volume_projection import NFL_VOLUME_MODEL_VERSION
from app.core.nhl_prop_predictions import settle_frozen
from app.core.prop_ranking_check import FrozenLine
from app.repositories import nba, nfl, nfl_targets_ranking, nfl_volume_ranking, nhl
from tests.postgres.seed import START, add_game, add_team, before_start, count

pytestmark = pytest.mark.anyio


@dataclass(frozen=True)
class Board:
    sport: str
    reader: ModuleType
    market: str
    stat: str
    other_market: str
    version: str
    over_version: str | None


NBA = Board("nba", nba, "points", "points", "steals", "nba-test", "over-test")
NHL = Board("nhl", nhl, "shots_on_goal", "shots", "fights", "nhl-test", "over-test")
V4 = Board("nfl", nfl, "receptions", "receptions", "receiving_targets", "v4-test", "over-test")
TARGETS = Board("nfl", nfl_targets_ranking, "receiving_targets", "targets", "receptions", NFL_TARGETS_MODEL_VERSION, None)
VOLUME = Board("nfl", nfl_volume_ranking, "receptions", "receptions", "receiving_targets",
               NFL_VOLUME_MODEL_VERSION, NFL_VOLUME_ANCHOR_VERSION)

BOARDS = [pytest.param(board, id=name) for name, board in
          {"nba": NBA, "nhl": NHL, "nfl-v4": V4, "nfl-targets": TARGETS, "nfl-volume": VOLUME}.items()]
SPORTS = [pytest.param(board, id=board.sport) for board in (NBA, NHL, V4)]
NFL_SIDE_MODELS = [pytest.param(TARGETS, id="nfl-targets"), pytest.param(VOLUME, id="nfl-volume")]

STAT_TABLES = {"nba": "nba_player_game_stats", "nhl": "nhl_skater_game_stats", "nfl": "nfl_player_weekly_stats"}
REQUIRED_STATS = {
    "nba": {"is_home": True, "starter": True, "did_not_play": False}, "nhl": {"is_home": True}, "nfl": {"week": 1},
}


async def _insert(db: AsyncSession, table: str, **values: object) -> int:
    columns, params = ", ".join(values), ", ".join(f":{name}" for name in values)
    return (await db.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING id"), values)).scalar_one()


async def _game(db: AsyncSession, sport: str, **fields: object) -> int:
    key = str(await count(db, "sport_games"))
    home, away = await add_team(db, sport, f"H{key}"), await add_team(db, sport, f"A{key}")
    return await add_game(db, sport, key, home, away, **{"start": START, "status": "completed", **fields})


async def _player(db: AsyncSession, sport: str, position: str = "WR") -> int:
    key = str(await count(db, "sport_players"))
    return await _insert(db, "sport_players", sport=sport, source_player_id=key, name=f"Player {key}", position=position)


async def _line(db: AsyncSession, board: Board, game: int, player: int | None, **fields: object) -> int:
    return await _insert(db, "sport_prop_lines", **{
        "sport": board.sport, "provider": "prizepicks", "provider_prop_id": "a", "player_id": player, "game_id": game,
        "market": board.market, "segment": "full_game", "odds_type": "standard", "line": 4.5,
        "fetched_at": before_start(hours=3), "raw_json": "{}", **fields,
    })


async def _freeze(
    db: AsyncSession, board: Board, line: int, at: datetime = before_start(hours=2), p_over: float = 0.6, **fields: object,
) -> None:
    await _insert(db, "sport_prop_predictions", **{
        "sport": board.sport, "prop_line_id": line, "model_version": board.version,
        "over_probability_version": board.over_version, "p_over": p_over, "p_under": 1 - p_over,
        "projection": 10 * p_over, "feature_snapshot": '{"q_vol": 0.6}', "generated_at": at, **fields,
    })


async def _stats(db: AsyncSession, sport: str, game: int, player: int, *, table: str | None = None, **stats: object) -> None:
    teams = (await db.execute(text("SELECT home_team_id, away_team_id FROM sport_games WHERE id = :id"), {"id": game})).one()
    await _insert(db, table or STAT_TABLES[sport], **{
        "player_id": player, "game_id": game, "team_id": teams[0], "opponent_team_id": teams[1], "season": 2026,
        **REQUIRED_STATS[sport], **stats,
    })


async def _graded(db: AsyncSession, board: Board) -> list[FrozenLine]:
    lines = await board.reader.get_frozen_gradeable_lines(db, 2026)
    if board.sport == "nhl":
        assert await _charted(db) == {(line.line_id, line.outcome, round(10 * line.p_over, 6)) for line in lines}
    return lines


async def _charted(db: AsyncSession) -> set[tuple[int, str, float]]:
    """The NHL projection chart copies the grader's rules and promises the same rows, so every NHL test holds it to that."""
    players = (await db.execute(text("SELECT id FROM sport_players WHERE sport = 'nhl'"))).scalars().all()
    rows = [row for player in players for row in await nhl.get_player_projection_history(db, player, NHL.version, 2026)]
    return {
        (row.line_id, settle_frozen(row.market, row.line, row.skater_row, row.goalie_row, row.game_has_box_scores), row.projection)
        for row in rows
    }


@pytest.mark.parametrize("board", BOARDS)
async def test_a_prop_is_graded_on_its_last_line_frozen_before_the_start(db: AsyncSession, board: Board) -> None:
    game, player = await _game(db, board.sport), await _player(db, board.sport)
    # Newest first, so a wrong pick cannot be hidden by insert order.
    after_start = await _line(db, board, game, player, fetched_at=START, line=9.5)
    await _freeze(db, board, after_start, p_over=0.95)
    await _line(db, board, game, player, fetched_at=before_start(hours=1), line=8.5)
    frozen_late = await _line(db, board, game, player, fetched_at=before_start(hours=2), line=7.5)
    await _freeze(db, board, frozen_late, at=START, p_over=0.9)
    expected = await _line(db, board, game, player, fetched_at=before_start(hours=3), line=6.5)
    await _freeze(db, board, expected, p_over=0.7)
    older = await _line(db, board, game, player, fetched_at=before_start(hours=9), line=5.5)
    await _freeze(db, board, older, at=before_start(hours=1), p_over=0.55)
    await _stats(db, board.sport, game, player, **{board.stat: 7})

    assert await _graded(db, board) == [FrozenLine(
        line_id=expected, period=1, player_id=player, game_id=game, market=board.market, odds_type="standard",
        outcome="over", p_over=0.7, p_under=pytest.approx(0.3), model_version=board.version,
        over_probability_version=board.over_version,
    )]


@pytest.mark.parametrize("board", SPORTS)
async def test_a_line_frozen_twice_is_graded_on_the_newest_prediction(db: AsyncSession, board: Board) -> None:
    line = await _line(db, board, await _game(db, board.sport), await _player(db, board.sport))
    await _freeze(db, board, line, at=before_start(hours=1), p_over=0.7, over_probability_version="new")
    await _freeze(db, board, line, at=before_start(hours=2), p_over=0.2, over_probability_version="old")

    assert [(row.over_probability_version, row.p_over) for row in await _graded(db, board)] == [("new", 0.7)]


INELIGIBLE = {
    "another season": ({"season": 2025}, {}),
    "a preseason game": ({"game_type": "PRE"}, {}),
    "an unfinished game": ({"status": "scheduled"}, {}),
    "no player": ({}, {"player_id": None}),
    "no provider id": ({}, {"provider_prop_id": None}),
    "part of a game": ({}, {"segment": "first_half"}),
    "a market it does not model": ({}, {"market": "other"}),
    "a line taken at the start": ({}, {"fetched_at": START}),
}


@pytest.mark.parametrize("reason", INELIGIBLE)
@pytest.mark.parametrize("board", BOARDS)
async def test_an_ineligible_line_is_neither_graded_nor_counted(db: AsyncSession, board: Board, reason: str) -> None:
    game_fields, line_fields = INELIGIBLE[reason]
    if "market" in line_fields:
        line_fields = {"market": board.other_market}
    game, player = await _game(db, board.sport, **game_fields), await _player(db, board.sport)
    await _freeze(db, board, await _line(db, board, game, player, **line_fields))
    stats = {"receptions": 7, "targets": 7} if board.sport == "nfl" else {board.stat: 7}
    await _stats(db, board.sport, game, player, **stats)

    graded = await _graded(db, board)
    if board is V4 and reason == "part of a game":
        # v4 reads these lines but refuses to settle them.
        assert [line.outcome for line in graded] == ["unsettleable_segment"]
    else:
        assert graded == []
    assert await board.reader.get_frozen_coverage(db, 2026) == {}


@pytest.mark.parametrize("board", [pytest.param(NBA, id="nba"), pytest.param(NHL, id="nhl")])
async def test_a_game_outside_any_week_is_left_out(db: AsyncSession, board: Board) -> None:
    game, player = await _game(db, board.sport, week=None), await _player(db, board.sport)
    await _freeze(db, board, await _line(db, board, game, player))
    await _stats(db, board.sport, game, player, **{board.stat: 7})

    assert await _graded(db, board) == []
    assert await board.reader.get_frozen_coverage(db, 2026) == {}
    assert await board.reader.get_finished_weeks(db, 2026) == set()


@pytest.mark.parametrize("board", BOARDS)
async def test_another_sports_rows_never_leak_in(db: AsyncSession, board: Board) -> None:
    game, player = await _game(db, board.sport), await _player(db, board.sport)
    await _freeze(db, board, await _line(db, board, game, player), sport="soccer")
    for prop in ("a", "b"):
        await _freeze(db, board, await _line(db, board, game, player, sport="soccer", provider_prop_id=prop))

    assert await _graded(db, board) == []
    assert await board.reader.get_frozen_coverage(db, 2026) == {1: (1, 0)}


@pytest.mark.parametrize("board", BOARDS)
async def test_rows_linked_to_another_sports_game_are_left_out(db: AsyncSession, board: Board) -> None:
    wrong_game, player = await _game(db, "soccer"), await _player(db, board.sport)
    await _freeze(db, board, await _line(db, board, wrong_game, player))

    assert await _graded(db, board) == []
    assert await board.reader.get_frozen_coverage(db, 2026) == {}

    # The same prop on the right game is not covered by that row either.
    await _line(db, board, await _game(db, board.sport), player)
    assert await board.reader.get_frozen_coverage(db, 2026) == {1: (1, 0)}


@pytest.mark.parametrize("board", NFL_SIDE_MODELS)
async def test_a_side_model_leaves_out_another_sports_player(db: AsyncSession, board: Board) -> None:
    await _freeze(db, board, await _line(db, board, await _game(db, "nfl"), await _player(db, "soccer")))

    assert await _graded(db, board) == []
    assert await board.reader.get_frozen_coverage(db, 2026) == {}


@pytest.mark.parametrize("board", BOARDS)
async def test_two_providers_sharing_a_prop_id_are_separate_props(db: AsyncSession, board: Board) -> None:
    game, player = await _game(db, board.sport), await _player(db, board.sport)
    frozen = await _line(db, board, game, player)
    await _freeze(db, board, frozen)
    await _line(db, board, game, player, provider="underdog")

    assert [line.line_id for line in await _graded(db, board)] == [frozen]
    assert await board.reader.get_frozen_coverage(db, 2026) == {1: (2, 1)}


@pytest.mark.parametrize("board", BOARDS)
async def test_coverage_counts_each_prop_once_a_week(db: AsyncSession, board: Board) -> None:
    game, player = await _game(db, board.sport), await _player(db, board.sport)
    frozen_early = await _line(db, board, game, player, provider_prop_id="early", fetched_at=before_start(hours=9))
    await _freeze(db, board, frozen_early)
    await _line(db, board, game, player, provider_prop_id="early", fetched_at=before_start(hours=1))
    await _line(db, board, game, player, provider_prop_id="never")
    await _freeze(db, board, await _line(db, board, game, player, provider_prop_id="late"), at=START)
    await _line(db, board, game, player, provider_prop_id="line-late")
    await _freeze(db, board, await _line(db, board, game, player, provider_prop_id="line-late", fetched_at=START))
    next_week = await _game(db, board.sport, week=2)
    await _freeze(db, board, await _line(db, board, next_week, player, provider_prop_id="next"))
    # Relinked from this week's game to next week's: it belongs to the newest link only.
    await _line(db, board, next_week, player, provider_prop_id="moved", fetched_at=before_start(hours=1))
    await _line(db, board, game, player, provider_prop_id="moved", fetched_at=before_start(hours=9))

    assert await board.reader.get_frozen_coverage(db, 2026) == {1: (4, 1), 2: (2, 1)}


@pytest.mark.parametrize("board", BOARDS)
async def test_a_line_settles_on_its_own_players_game(db: AsyncSession, board: Board) -> None:
    sport = board.sport
    first, second, unloaded = await _game(db, sport), await _game(db, sport), await _game(db, sport)
    ana, bea, cat = await _player(db, sport), await _player(db, sport), await _player(db, sport)
    lines = {
        await _line(db, board, game, player, provider_prop_id=f"{game}-{player}"): outcome
        for game, player, outcome in [
            (first, ana, "over"), (second, ana, "under"), (first, bea, "under"), (first, cat, "void_dnp"),
            (unloaded, ana, "week_not_loaded" if sport == "nfl" else "stats_not_loaded"),
        ]
    }
    for line in lines:
        await _freeze(db, board, line)
    await _stats(db, sport, first, ana, **{board.stat: 7})
    await _stats(db, sport, second, ana, **{board.stat: 2})
    await _stats(db, sport, first, bea, **{board.stat: 1})

    assert {line.line_id: line.outcome for line in await _graded(db, board)} == lines


@pytest.mark.parametrize("board", [pytest.param(b, id=n) for n, b in {"v4": V4, "targets": TARGETS, "volume": VOLUME}.items()])
async def test_an_nfl_player_with_snaps_but_no_stats_recorded_zero(db: AsyncSession, board: Board) -> None:
    game, other_game = await _game(db, "nfl"), await _game(db, "nfl")
    played, sat, teammate = await _player(db, "nfl"), await _player(db, "nfl"), await _player(db, "nfl")
    played_line = await _line(db, board, game, played, provider_prop_id="played")
    sat_line = await _line(db, board, game, sat, provider_prop_id="sat")
    await _freeze(db, board, played_line)
    await _freeze(db, board, sat_line)
    await _stats(db, "nfl", game, teammate, receptions=3)
    team = (await db.execute(text("SELECT home_team_id FROM sport_games WHERE id = :id"), {"id": game})).scalar_one()
    for player, snap_game in ((played, game), (sat, other_game)):
        await _insert(db, "nfl_player_snap_counts", player_id=player, game_id=snap_game, team_id=team,
                      season=2026, week=1, offense_snaps=30)

    assert {line.line_id: line.outcome for line in await _graded(db, board)} == {played_line: "under", sat_line: "void_dnp"}


async def test_an_nhl_goalie_settles_on_the_goalie_box_score(db: AsyncSession) -> None:
    board = replace(NHL, market="goalie_saves")
    game, starter, backup = await _game(db, "nhl"), await _player(db, "nhl", "G"), await _player(db, "nhl", "G")
    lines = [await _line(db, board, game, player, provider_prop_id=str(player)) for player in (starter, backup)]
    for line in lines:
        await _freeze(db, board, line)
    for player, started in ((starter, True), (backup, False)):
        await _stats(db, "nhl", game, player, table="nhl_goalie_game_stats", started=started, saves=30)
    await _stats(db, "nhl", await _game(db, "nhl"), starter, table="nhl_goalie_game_stats", started=True, saves=2)

    assert [(line.line_id, line.outcome) for line in await _graded(db, board)] == [(lines[0], "over"), (lines[1], "void_dnp")]


@pytest.mark.parametrize(("game_fields", "position", "odds_type", "targets", "volume"), [
    ({"week": 18}, "RB", "standard", 1, 1),
    ({"week": 19}, "WR", "standard", 0, 0),
    ({}, "QB", "standard", 0, 0),
    ({}, "TE", "goblin", 0, 1),
    ({}, "TE", "demon", 0, 1),
    ({}, "TE", None, 0, 0),
])
async def test_the_nfl_side_models_keep_to_the_lines_they_were_registered_on(
    db: AsyncSession, game_fields: dict[str, object], position: str, odds_type: str | None, targets: int, volume: int,
) -> None:
    game, player = await _game(db, "nfl", **game_fields), await _player(db, "nfl", position)
    week = game_fields.get("week", 1)
    for board, expected in ((TARGETS, targets), (VOLUME, volume)):
        await _freeze(db, board, await _line(db, board, game, player, odds_type=odds_type, provider_prop_id=board.market))

        assert len(await _graded(db, board)) == expected
        assert await board.reader.get_frozen_coverage(db, 2026) == ({week: (1, 1)} if expected else {})


async def test_two_models_on_one_receptions_line_are_graded_apart(db: AsyncSession) -> None:
    line = await _line(db, V4, await _game(db, "nfl"), await _player(db, "nfl"))
    await _freeze(db, VOLUME, line, at=before_start(hours=1), p_over=0.8)

    assert await _graded(db, V4) == []
    assert await nfl.get_frozen_coverage(db, 2026) == {1: (1, 0)}

    await _freeze(db, V4, line, at=before_start(hours=2), p_over=0.6)
    assert [(row.model_version, row.p_over) for row in await _graded(db, V4)] == [(V4.version, 0.6)]
    assert [(row.model_version, row.p_over) for row in await _graded(db, VOLUME)] == [(VOLUME.version, 0.8)]
    assert await nfl.get_frozen_coverage(db, 2026) == {1: (1, 1)}


@pytest.mark.parametrize("other", [{"model_version": "someone-else"}, {"over_probability_version": "unregistered"}])
@pytest.mark.parametrize("board", NFL_SIDE_MODELS)
async def test_an_nfl_side_model_reads_only_its_own_version(db: AsyncSession, board: Board, other: dict[str, str]) -> None:
    line = await _line(db, board, await _game(db, "nfl"), await _player(db, "nfl"))
    await _freeze(db, board, line, **other)

    assert await _graded(db, board) == []
    assert await board.reader.get_frozen_coverage(db, 2026) == {1: (1, 0)}


async def test_a_targets_freeze_does_not_cover_a_v4_line_with_the_same_prop_id(db: AsyncSession) -> None:
    game, player = await _game(db, "nfl"), await _player(db, "nfl")
    await _line(db, V4, game, player)
    await _freeze(db, TARGETS, await _line(db, TARGETS, game, player, fetched_at=before_start(hours=5)))

    assert await nfl.get_frozen_coverage(db, 2026) == {1: (1, 0)}


async def test_the_volume_line_carries_its_own_projection_chance(db: AsyncSession) -> None:
    line = await _line(db, VOLUME, await _game(db, "nfl"), await _player(db, "nfl"))
    await _freeze(db, VOLUME, line, p_over=0.7, feature_snapshot='{"q_vol": 0.64}')

    [row] = await nfl_volume_ranking.get_frozen_volume_lines(db, 2026)
    assert (row.q_vol, row.frozen.p_over) == (0.64, 0.7)


@pytest.mark.parametrize("board", SPORTS)
async def test_a_week_is_finished_once_every_game_is_final_and_loaded(db: AsyncSession, board: Board) -> None:
    sport, player = board.sport, await _player(db, board.sport)

    async def loaded(week: int, status: str = "completed") -> None:
        await _stats(db, sport, await _game(db, sport, week=week, status=status), player, **{board.stat: 1})

    await loaded(1)
    await loaded(1)
    await _game(db, sport, week=1, status="scheduled", game_type="PRE")
    await _game(db, sport, week=1, status="scheduled", season=2025)
    await loaded(2)
    await loaded(2, status="scheduled")
    await loaded(3)
    await _game(db, sport, week=3)
    await loaded(4)
    await _game(db, sport, week=4, status="postponed")

    # NFL ingest never writes "postponed", so its query stays strict.
    assert await board.reader.get_finished_weeks(db, 2026) == ({1} if sport == "nfl" else {1, 4})


async def test_an_nhl_game_with_only_goalie_rows_counts_as_loaded(db: AsyncSession) -> None:
    game, player = await _game(db, "nhl"), await _player(db, "nhl", "G")
    await _stats(db, "nhl", game, player, table="nhl_goalie_game_stats", started=True, saves=30)

    assert await nhl.get_finished_weeks(db, 2026) == {1}


@pytest.mark.parametrize("board", [pytest.param(NBA, id="nba"), pytest.param(NHL, id="nhl")])
async def test_the_freeze_takes_each_props_last_line_before_the_start(db: AsyncSession, board: Board) -> None:
    player = await _player(db, board.sport)
    game = await _game(db, board.sport, status="scheduled")
    no_time = await _game(db, board.sport, status="scheduled", start=None)
    await _line(db, board, game, player, fetched_at=START)
    last = await _line(db, board, game, player, fetched_at=before_start(hours=1), line=6.5)
    await _line(db, board, game, player, fetched_at=before_start(hours=5))
    untimed = await _line(db, board, no_time, player, provider_prop_id="untimed")
    await _line(db, board, game, player, provider_prop_id="half", segment="first_half")
    await _line(db, board, game, player, provider_prop_id="other", market=board.other_market)
    await _line(db, board, game, None, provider_prop_id="unlinked")
    await _line(db, board, game, player, provider_prop_id="soccer", sport="soccer")
    if board is NHL:
        await _line(db, board, game, player, provider_prop_id=None)
    for key, fields in {"week": {"week": 2}, "season": {"season": 2025}, "playoffs": {"game_type": "PST"}}.items():
        await _line(db, board, await _game(db, board.sport, **fields), player, provider_prop_id=key)

    read = nba.get_week_modelled_lines if board is NBA else nhl.get_week_freeze_lines
    assert {(row.line_id, row.game_id, row.line) for row in await read(db, 2026, 1)} == {
        (last, game, 6.5), (untimed, no_time, 4.5)}


async def test_the_nhl_projection_chart_shows_one_players_graded_standard_lines(db: AsyncSession) -> None:
    game, player = await _game(db, "nhl"), await _player(db, "nhl")
    await _stats(db, "nhl", game, player, shots=7)

    async def frozen(key: str, line_player: int = player, game_id: int = game, version: str = NHL.version, **fields: object) -> int:
        line = await _line(db, NHL, game_id, line_player, provider_prop_id=key, **fields)
        await _freeze(db, NHL, line, model_version=version)
        return line

    await frozen("chart", fetched_at=before_start(hours=5))
    standard = await frozen("chart", odds_type="Standard")
    unlabelled = await frozen("unlabelled", odds_type=None, fetched_at=before_start(hours=2))
    await frozen("goblin", odds_type="goblin")
    await frozen("old-model", version="other")
    await frozen("teammate", await _player(db, "nhl"))
    await frozen("old-season", game_id=await _game(db, "nhl", season=2025))
    await frozen("unfinished", game_id=await _game(db, "nhl", status="scheduled"))

    rows = await nhl.get_player_projection_history(db, player, NHL.version, 2026)
    assert [row.line_id for row in rows] == [standard, unlabelled]
    assert (rows[0].opponent_code, rows[0].projection, rows[0].skater_row["shots"]) == ("A0", 6.0, 7)
