"""The 60-second caches for the tennis prop boards and the NFL line-only board."""
import asyncio
import json
from collections.abc import Iterator
from typing import cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.pool import get_db
from app.main import app
from app.schemas.nfl import NflLineOnlyBoardResponse
from app.schemas.props import PropsResponse
from app.services.nfl import line_only_cache
from app.services.serial_build_cache import SerialBuildCache
from app.services.tennis import prop_board_cache

DB = cast(AsyncSession, None)


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Clock]:
    clock = _Clock()
    monkeypatch.setattr(prop_board_cache, "_BOARDS", SerialBuildCache(60, 10, 2, clock))
    monkeypatch.setattr(line_only_cache, "_BOARDS", SerialBuildCache(60, 10, 2, clock))

    async def session() -> None:
        return None

    app.dependency_overrides[get_db] = session
    yield clock
    app.dependency_overrides.pop(get_db)


def _count_tennis(monkeypatch: pytest.MonkeyPatch, fail: bool = False) -> list[str]:
    built: list[str] = []

    def builder(source: str):
        async def build(_: AsyncSession) -> PropsResponse:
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
        return await asyncio.gather(*(prop_board_cache.cached_prizepicks_json(DB) for _ in range(5)))

    bodies = asyncio.run(burst())
    assert built == ["prizepicks"]
    assert [json.loads(body or b"") for body in bodies] == [{"source": "prizepicks", "count": 0, "props": []}] * 5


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
        asyncio.run(prop_board_cache.cached_dk_json(DB))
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
    ("/tennis/props/prizepicks", 500), ("/tennis/props/dk", 503), ("/nfl/line-only-props?season=2026&week=17", 503),
])
def test_a_failed_build_is_an_error_not_an_empty_board(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch, path: str, status: int,
) -> None:
    _count_tennis(monkeypatch, fail=True)
    _count_nfl(monkeypatch, fail=True)
    res = TestClient(app).get(path)
    assert res.status_code == status
    assert "unavailable" in res.json()["detail"]
