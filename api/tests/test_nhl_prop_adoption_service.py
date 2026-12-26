"""The stored forward check decides which board lines are served as picks; anything untrusted means none."""
import asyncio
import datetime as dt
import json
from dataclasses import replace
from decimal import Decimal
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nhl_projection_backtest import NhlHistoryRow
from app.core.prop_ranking_rule import BREAK_EVEN_BY_ODDS_TYPE, Slice
from app.db.pool import get_db
from app.repositories import nhl, report_snapshots
from app.repositories import nhl_context as context_repo
from app.repositories.report_snapshots import JsonObject, StoredSnapshot
from app.routers import nhl as nhl_router
from app.schemas.nhl import NhlModelRankingResponse, NhlPropBoardResponse
from app.services.nhl import prop_board_cache, track_record
from app.services.nhl.prop_adoption import load_adopted, validated_props
from app.services.nhl.prop_board import build_prop_board, prop_board_response
from app.services.nhl.projections import ProjectionInputs, core_projection
from app.nhl.markets import NhlLineOnlyMarket
from app.services.nhl.ranking_snapshot import RANKING_REPORT, to_payload
from app.services.serial_build_cache import SerialBuildCache
from tests.helpers.nfl_track_record_service import GRADED_AT, _call, _inputs

DB = cast(AsyncSession, object())
DAY = dt.date(2026, 12, 26)
NOW = dt.datetime(2026, 12, 26, 18, tzinfo=dt.UTC)
START = NOW + dt.timedelta(hours=5)
FETCH = NOW - dt.timedelta(hours=1)
GOBLIN_OVER: frozenset[Slice] = frozenset({("goblin", "over")})


def _payload(**overrides: object) -> JsonObject:
    record = track_record.build_ranking_record(_inputs([_call(i) for i in range(3)]), 2026, GRADED_AT)
    slices = [
        replace(row, verdict="adopt" if row.odds_type == "goblin" else "reject") for row in record.slices
    ]
    payload = to_payload(NhlModelRankingResponse.model_validate(replace(record, slices=slices)))
    return json.loads(json.dumps(payload)) | overrides


def _payload_at_break_even(break_even: float) -> JsonObject:
    payload = _payload()
    slices = cast("list[dict[str, object]]", payload["slices"])
    return payload | {"slices": [row | {"break_even": break_even} if row["odds_type"] == "goblin" else row for row in slices]}


def _store(monkeypatch: pytest.MonkeyPatch, payload: JsonObject | None) -> list[tuple[str, int]]:
    reads: list[tuple[str, int]] = []

    async def get(_db: object, report: str, season: int) -> StoredSnapshot | None:
        reads.append((report, season))
        return None if payload is None else StoredSnapshot(payload, GRADED_AT)

    monkeypatch.setattr(report_snapshots, "get_snapshot", get)
    return reads


def test_the_stored_check_names_the_adopted_slices(monkeypatch: pytest.MonkeyPatch) -> None:
    reads = _store(monkeypatch, _payload())

    assert asyncio.run(load_adopted(DB, 2026)) == GOBLIN_OVER
    assert reads == [(RANKING_REPORT, 2026)]


@pytest.mark.parametrize("payload", [
    None,
    {},
    _payload(season=2025),
    _payload(model_version="nhl-reference-v2"),
    _payload(over_probability_version="nhl-pover-v2"),
    _payload(rule={"min_picks": 100, "min_weeks": 4, "min_pick_margin": 0.03}),
    _payload(rule={"min_picks": 200, "min_weeks": 2, "min_pick_margin": 0.03}),
    _payload(rule={"min_picks": 200, "min_weeks": 4, "min_pick_margin": 0.01}),
    _payload(slices="goblin"),
    # Reached against a goblin payout the app no longer assumes.
    _payload_at_break_even(1 / 1.25),
])
def test_an_untrusted_check_adopts_nothing_and_never_grades_live(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, payload: JsonObject | None,
) -> None:
    _store(monkeypatch, payload)
    monkeypatch.setattr(track_record, "load_ranking_calls", None)

    assert asyncio.run(load_adopted(DB, 2026)) == frozenset()
    assert "stays gray" in caplog.text


def _game(game_id: int = 1, **overrides: object) -> dict[str, object]:
    return {
        "game_id": game_id, "season": 2026, "week": 13, "game_type": "REG", "game_date": DAY, "start_utc": START,
        "status": "scheduled", "away_team": "TBL", "home_team": "CHI", "away_team_name": "Tampa Bay Lightning",
        "home_team_name": "Chicago Blackhawks", "away_score": None, "home_score": None, "end_period": None,
        **overrides,
    }


def _line(line_id: int, value: str, odds_type: str = "goblin", **overrides: object) -> dict[str, object]:
    return {
        "line_id": line_id, "game_id": 1, "provider": "prizepicks", "provider_prop_id": f"p{line_id}", "player_id": 7,
        "player_name": "Player A", "position": "C", "team": "TB", "market": "shots_on_goal", "odds_type": odds_type,
        "line": Decimal(value), "fetched_at": FETCH, **overrides,
    }


def _history(player_id: int = 7, shots: int = 4) -> list[NhlHistoryRow]:
    stats = {"shots": shots, "time_on_ice_seconds": 1200}
    return [
        NhlHistoryRow(player_id, i, 2026, dt.date(2026, 11, 1) + dt.timedelta(days=i), "REG", "C", False, True, stats)
        for i in range(12)
    ]


def _board(
    lines: list[dict[str, object]], adopted: frozenset[Slice] = GOBLIN_OVER, games: list[dict[str, object]] | None = None,
    history: dict[int, list[NhlHistoryRow]] | None = None, *, newest_pull: dt.datetime | None = FETCH,
) -> NhlPropBoardResponse:
    by_game: dict[int, list[dict[str, object]]] = {}
    for line in lines:
        by_game.setdefault(cast(int, line["game_id"]), []).append(line)
    return prop_board_response(
        DAY, None, None, games or [_game()], by_game, history or {7: _history()}, {},
        adopted=adopted, newest_pull=newest_pull, now=NOW,
    )


def test_only_the_adopted_goblin_rung_is_served_as_a_pick() -> None:
    lines = [_line(1, "0.5"), _line(2, "1.5"), _line(3, "0.5", "standard"), _line(4, "0.5", "demon")]
    board = _board(lines)
    expected = core_projection(
        NhlLineOnlyMarket.SHOTS_ON_GOAL, 7, 0.5, "C", "TBL", ProjectionInputs({7: _history()}, None),
    ).p_over

    [pick] = board.games[0].adopted_picks
    break_even = BREAK_EVEN_BY_ODDS_TYPE["goblin"]
    assert expected is not None
    assert (pick.provider_prop_id, pick.side) == ("p1", "over")
    assert (pick.probability, pick.break_even) == (round(expected, 4), round(break_even, 4))
    assert pick.margin == round(expected - break_even, 4)


def test_nothing_adopted_leaves_the_lines_and_projections_as_they_were() -> None:
    lines = [_line(1, "0.5"), _line(2, "1.5", "standard")]
    gray, adopted = _board(lines, frozenset()), _board(lines)

    assert gray.games[0].adopted_picks == []
    assert (gray.games[0].lines, gray.games[0].projections) == (adopted.games[0].lines, adopted.games[0].projections)


def _picked(board: NhlPropBoardResponse) -> list[list[str]]:
    return [[pick.provider_prop_id for pick in game.adopted_picks] for game in board.games]


def test_a_line_missing_from_the_newest_pull_is_withdrawn() -> None:
    older = FETCH - dt.timedelta(hours=6)
    # The newest pull is read across every payout, not among goblins alone.
    withdrawn = [_line(1, "0.5", fetched_at=older), _line(2, "2.5", "demon")]

    assert _picked(_board(withdrawn)) == [[]]


def test_a_game_missing_from_the_newest_pull_loses_its_picks_and_others_keep_theirs() -> None:
    lines = [_line(1, "0.5"), _line(2, "0.5", game_id=2, fetched_at=FETCH - dt.timedelta(hours=6))]

    assert _picked(_board(lines, games=[_game(1), _game(2)])) == [["p1"], []]


@pytest.mark.parametrize("games", [
    [_game(1), _game(2)],
    # The last game still to start on its date.
    [_game(1, start_utc=NOW - dt.timedelta(hours=1), status="live"), _game(2)],
])
def test_a_newest_pull_holding_only_other_dates_withdraws_the_whole_date(games: list[dict[str, object]]) -> None:
    older = FETCH - dt.timedelta(hours=6)
    lines = [_line(1, "0.5", fetched_at=older), _line(2, "0.5", game_id=2, fetched_at=older)]

    assert _picked(_board(lines, games=games)) == [[], []]


@pytest.mark.parametrize(("age", "picks"), [
    (dt.timedelta(hours=19), ["p1"]),
    (dt.timedelta(hours=23, minutes=59), ["p1"]),
    (dt.timedelta(hours=24), []),
])
def test_picks_last_until_the_newest_pull_is_a_day_old(age: dt.timedelta, picks: list[str]) -> None:
    pull = NOW - age

    assert _picked(_board([_line(1, "0.5", fetched_at=pull)], newest_pull=pull)) == [picks]


def test_a_pull_stored_after_the_newest_was_read_keeps_its_picks() -> None:
    assert _picked(_board([_line(1, "0.5")], newest_pull=FETCH - dt.timedelta(hours=3))) == [["p1"]]


def test_no_stored_pull_serves_the_lines_without_picks() -> None:
    [game] = _board([_line(1, "0.5")], newest_pull=None).games

    assert (len(game.lines), game.adopted_picks) == (1, [])


@pytest.mark.parametrize("overrides", [
    {"start_utc": NOW}, {"start_utc": None}, {"status": "postponed"}, {"game_type": "PST", "week": None},
])
def test_games_the_check_would_not_grade_serve_no_picks(overrides: dict[str, object]) -> None:
    assert _board([_line(1, "0.5")], games=[_game(**overrides)]).games[0].adopted_picks == []


def test_validated_props_lead_with_the_largest_margin_and_match_the_board() -> None:
    lines = [_line(1, "0.5"), _line(2, "0.5", player_id=8, player_name="Player B", game_id=2)]
    board = _board(lines, games=[_game(1), _game(2)], history={7: _history(shots=3), 8: _history(8, shots=5)})
    served = validated_props(board)

    assert (served.date, served.model_version, served.over_probability_version) == (DAY, "nhl-reference-v1", "nhl-pover-v1")
    assert [(pick.player_name, pick.game_id, pick.line) for pick in served.picks] == [("Player B", 2, 0.5), ("Player A", 1, 0.5)]
    assert served.picks[0].margin > served.picks[1].margin
    assert {pick.provider_prop_id for pick in served.picks} == {
        pick.provider_prop_id for game in board.games for pick in game.adopted_picks
    }


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    order: list[str] = []

    def stub(module: object, name: str, value: object) -> None:
        async def read(*_: object, **__: object) -> object:
            order.append(name)
            return value

        monkeypatch.setattr(module, name, read)

    stub(nhl, "get_game_dates", [DAY])
    stub(nhl, "get_games_on", [_game()])
    stub(nhl, "get_newest_prop_pull", FETCH)
    stub(nhl, "get_date_line_only_lines", {1: [_line(1, "0.5")]})
    stub(nhl, "get_prior_history", {7: _history()})
    stub(context_repo, "get_injury_snapshots", {})
    stub(context_repo, "get_goalie_snapshots", {})
    stub(report_snapshots, "get_snapshot", StoredSnapshot(_payload(), GRADED_AT))
    return order


def test_the_build_reads_the_check_before_the_context_that_can_abort_the_transaction(reads: list[str]) -> None:
    board = asyncio.run(build_prop_board(DB, DAY, DAY, as_of=NOW))

    assert [pick.provider_prop_id for pick in board.games[0].adopted_picks] == ["p1"]
    assert reads.index("get_snapshot") < reads.index("get_injury_snapshots")


def test_the_newest_pull_is_read_before_the_lines_so_a_new_pull_cannot_gray_the_board(reads: list[str]) -> None:
    asyncio.run(build_prop_board(DB, DAY, DAY, as_of=NOW))

    order = ["get_snapshot", "get_newest_prop_pull", "get_date_line_only_lines", "get_injury_snapshots"]
    assert [read for read in reads if read in order] == order


def test_the_newest_pull_is_not_read_when_nothing_is_adopted(reads: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    _store(monkeypatch, None)
    asyncio.run(build_prop_board(DB, DAY, DAY, as_of=NOW))

    assert "get_newest_prop_pull" not in reads


class FakeSession:
    async def __aenter__(self) -> "FakeSession":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    limits = (60.0, 10.0, 5)
    monkeypatch.setattr(prop_board_cache, "_BOARDS", SerialBuildCache(*limits))
    monkeypatch.setattr(prop_board_cache, "_DEFAULT_DATES", SerialBuildCache(*limits))
    monkeypatch.setattr(prop_board_cache, "SessionLocal", FakeSession)

    async def dates(_db: object) -> list[dt.date]:
        return [DAY]

    monkeypatch.setattr(nhl, "get_game_dates", dates)
    app = FastAPI()
    app.include_router(nhl_router.router, prefix="/nhl")
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app)


def _build(monkeypatch: pytest.MonkeyPatch, board: NhlPropBoardResponse | None) -> list[None]:
    builds: list[None] = []

    async def build(*_: object, **__: object) -> NhlPropBoardResponse:
        builds.append(None)
        if board is None:
            raise RuntimeError("build failed")
        return board

    monkeypatch.setattr(prop_board_cache, "build_prop_board", build)
    return builds


def test_both_routes_share_one_build_and_camel_case(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    builds = _build(monkeypatch, _board([_line(1, "0.5")]))
    board, validated = client.get("/nhl/props"), client.get("/nhl/props/validated")

    assert (board.status_code, validated.status_code, len(builds)) == (200, 200, 1)
    assert set(board.json()["games"][0]["adoptedPicks"][0]) == {"providerPropId", "side", "probability", "breakEven", "margin"}
    body = validated.json()
    assert set(body) == {"date", "modelVersion", "overProbabilityVersion", "picks"}
    assert set(body["picks"][0]) == {
        "providerPropId", "gameId", "awayTeam", "homeTeam", "startUtc", "playerId", "playerName", "market",
        "oddsType", "line", "side", "probability", "breakEven", "margin",
    }


def test_no_picks_is_an_empty_list_and_a_failed_build_is_a_503(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    _build(monkeypatch, _board([_line(1, "0.5")], frozenset()))
    empty = client.get("/nhl/props/validated")
    assert (empty.status_code, empty.json()["picks"]) == (200, [])

    monkeypatch.setattr(prop_board_cache, "_BOARDS", SerialBuildCache(60.0, 10.0, 5))
    _build(monkeypatch, None)
    assert client.get("/nhl/props/validated").status_code == 503
