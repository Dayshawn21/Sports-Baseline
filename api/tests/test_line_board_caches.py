"""The 60-second caches for the tennis prop boards and the NFL line-only board."""
import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.pool import get_db
from app.main import app
from app.schemas.nfl import NflLineOnlyBoardResponse
from app.schemas.props import AdoptedPick, PropLine, PropsResponse, TennisBoardMatch
from app.services.nfl import line_only_cache
from app.services.serial_build_cache import SerialBuildCache
from app.services.tennis import prop_board_cache

DB = cast(AsyncSession, None)
NOW = datetime(2027, 1, 1, 18, tzinfo=UTC)
START = NOW + timedelta(seconds=1)
PICK = AdoptedPick(side="over", probability=0.7, break_even=0.577, margin=0.123,
                   rule="tennis-props-check-v1", projection_version="props-v3")


def _line(line_id: int, start: datetime, pick: AdoptedPick | None) -> PropLine:
    return PropLine(
        id=line_id, player_id=line_id, match_id=line_id, source="prizepicks", stat_type="Aces", line=Decimal("6.5"),
        odds_type="standard", fetched_at=NOW, start_time=start, adopted_pick=pick,
    )


def _match(match_id: int) -> TennisBoardMatch:
    return TennisBoardMatch(
        match_id=match_id, p1_id=1, p1_name="Ana One", p2_id=2, p2_name="Bea Two", tour="ATP", tour_label="ATP",
        tournament="Brisbane", surface="hard", best_of=3, start_utc=START,
    )


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Clock]:
    clock = _Clock()
    monkeypatch.setattr(prop_board_cache, "_BOARDS", SerialBuildCache(60, 10, 1, clock))
    monkeypatch.setattr(prop_board_cache, "_DK", SerialBuildCache(60, 10, 1, clock))
    monkeypatch.setattr(line_only_cache, "_BOARDS", SerialBuildCache(60, 10, 2, clock))

    async def session() -> None:
        return None

    async def matches(_: AsyncSession, match_ids: set[int]) -> list[TennisBoardMatch]:
        return [_match(match_id) for match_id in sorted(match_ids)]

    monkeypatch.setattr(prop_board_cache, "board_matches", matches)
    app.dependency_overrides[get_db] = session
    yield clock
    app.dependency_overrides.pop(get_db)


def _count_tennis(monkeypatch: pytest.MonkeyPatch, fail: bool = False) -> list[str]:
    built: list[str] = []

    def builder(source: str):
        async def build(_: AsyncSession, now: datetime) -> PropsResponse:
            built.append(source)
            await asyncio.sleep(0)
            if fail:
                raise RuntimeError("database down")
            return PropsResponse(source=source, count=0, props=[])
        return build

    monkeypatch.setattr(prop_board_cache, "build_prizepicks_board", builder("prizepicks"))
    monkeypatch.setattr(prop_board_cache, "build_dk_board", builder("draftkings"))
    return built


def _count_nfl(monkeypatch: pytest.MonkeyPatch, fail: bool = False) -> list[tuple[int, int]]:
    built: list[tuple[int, int]] = []

    async def build(_: AsyncSession, season: int, week: int) -> NflLineOnlyBoardResponse:
        built.append((season, week))
        if fail:
            raise RuntimeError("database down")
        return NflLineOnlyBoardResponse(season=season, week=week, games=[])

    monkeypatch.setattr(line_only_cache, "build_week_line_only_props", build)
    return built


def test_a_burst_builds_the_tennis_board_once(clock: _Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    built = _count_tennis(monkeypatch)

    async def burst() -> list[bytes | None]:
        return await asyncio.gather(*(prop_board_cache.cached_prizepicks_json(DB, NOW) for _ in range(5)))

    bodies = asyncio.run(burst())
    assert built == ["prizepicks"]
    assert [json.loads(body or b"") for body in bodies] == [{"source": "prizepicks", "count": 0, "props": []}] * 5


def test_a_cached_pick_ends_when_its_match_starts(clock: _Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    later = START + timedelta(hours=1)
    lines = [_line(1, START, PICK), _line(2, later, PICK), _line(3, START, None)]
    built: list[datetime] = []

    async def build(_: AsyncSession, now: datetime) -> PropsResponse:
        built.append(now)
        return PropsResponse(source="prizepicks", count=3, props=lines)

    monkeypatch.setattr(prop_board_cache, "build_prizepicks_board", build)

    def picks_at(now: datetime) -> dict[int, bool]:
        body = json.loads(asyncio.run(prop_board_cache.cached_prizepicks_json(DB, now)) or b"")
        return {line["id"]: line["adoptedPick"] is not None for line in body["props"]}

    assert picks_at(NOW) == {1: True, 2: True, 3: False}
    assert picks_at(START) == {1: False, 2: True, 3: False}
    assert picks_at(START + timedelta(seconds=5)) == {1: False, 2: True, 3: False}
    board = json.loads(asyncio.run(prop_board_cache.cached_prop_board_json(DB, START)) or b"")
    assert {line["id"]: line["adoptedPick"] is not None for line in board["props"]} == {1: False, 2: True, 3: False}
    assert built == [NOW]


def test_the_board_page_gets_lines_and_matches_from_the_prizepicks_build(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[str] = []
    unlinked = _line(4, START, None).model_copy(update={"match_id": None})

    async def build(_: AsyncSession, now: datetime) -> PropsResponse:
        built.append("prizepicks")
        return PropsResponse(source="prizepicks", count=3, props=[_line(7, START, None), _line(7, START, None), unlinked])

    monkeypatch.setattr(prop_board_cache, "build_prizepicks_board", build)
    client = TestClient(app)
    lines = client.get("/tennis/props/prizepicks").json()
    res = client.get("/tennis/props/board")

    assert res.json() == {"props": lines["props"], "matches": [_match(7).model_dump(mode="json", by_alias=True)]}
    assert "matches" not in lines
    assert res.headers["cache-control"] == "no-store"
    assert built == ["prizepicks"]


def test_the_two_books_do_not_share_a_board(clock: _Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    built = _count_tennis(monkeypatch)
    client = TestClient(app)
    assert client.get("/tennis/props/prizepicks").json()["source"] == "prizepicks"
    assert client.get("/tennis/props/dk").json()["source"] == "draftkings"
    assert built == ["prizepicks", "draftkings"]


def test_boards_rebuild_after_a_minute(clock: _Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    tennis, nfl = _count_tennis(monkeypatch), _count_nfl(monkeypatch)
    for now in (0.0, 59.0, 60.0):
        clock.now = now
        asyncio.run(prop_board_cache.cached_dk_json(DB, NOW))
        asyncio.run(line_only_cache.cached_week_line_only_json(DB, 2026, 17))
    assert tennis == ["draftkings"] * 2
    assert nfl == [(2026, 17)] * 2


def test_each_nfl_week_has_its_own_board(clock: _Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    built = _count_nfl(monkeypatch)
    client = TestClient(app)
    for week in (16, 17, 16):
        res = client.get(f"/nfl/line-only-props?season=2026&week={week}")
        assert res.json() == {"season": 2026, "week": week, "games": []}
    assert built == [(2026, 16), (2026, 17)]


@pytest.mark.parametrize("path, status", [
    ("/tennis/props/prizepicks", 500), ("/tennis/props/board", 503), ("/tennis/props/dk", 503), ("/nfl/line-only-props?season=2026&week=17", 503),
])
def test_a_failed_build_is_an_error_not_an_empty_board(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch, path: str, status: int,
) -> None:
    _count_tennis(monkeypatch, fail=True)
    _count_nfl(monkeypatch, fail=True)
    res = TestClient(app).get(path)
    assert res.status_code == status
    assert "unavailable" in res.json()["detail"]
