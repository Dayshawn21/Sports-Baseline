import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.http_cache import PUBLIC_CACHE_CONTROL, cache_control_for
from app.main import app
from app.routers import nfl as nfl_router

PATH = "/nfl/line-only-props?season=2026&week=4"
ORIGIN = {"Origin": "http://localhost:3001"}


@pytest.mark.parametrize("path", [
    "/tennis/props/prizepicks", "/tennis/predictions/today", "/nfl/slate", "/nba/props", "/nhl/games/1", "/soccer/slate",
])
def test_public_sport_reads_are_cacheable(path: str) -> None:
    assert cache_control_for("GET", path, 200, {}) == PUBLIC_CACHE_CONTROL


@pytest.mark.parametrize("path", [
    "/admin/session", "/admin/players/flagged", "/ask", "/ask/status", "/health", "/openapi.json", "/nflx/slate",
])
def test_every_other_path_is_left_alone(path: str) -> None:
    assert cache_control_for("GET", path, 200, {}) is None


@pytest.mark.parametrize("header", ["x-api-key", "authorization"])
def test_a_request_with_credentials_is_never_marked_public(header: str) -> None:
    assert cache_control_for("GET", "/nfl/slate", 200, {header: "value"}) is None


@pytest.mark.parametrize("method, status", [("POST", 200), ("GET", 404), ("GET", 429), ("GET", 500), ("GET", 503)])
def test_only_successful_gets_are_cacheable(method: str, status: int) -> None:
    assert cache_control_for(method, "/nfl/slate", status, {}) is None


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    async def body(*_: object) -> bytes:
        return b'{"games":[]}'

    monkeypatch.setattr(nfl_router, "cached_week_line_only_json", body)
    return TestClient(app)


def test_a_public_response_carries_the_header(client: TestClient) -> None:
    res = client.get(PATH)
    assert res.status_code == 200
    assert res.headers["Cache-Control"] == "public, max-age=30, s-maxage=60, stale-while-revalidate=60"


@pytest.mark.parametrize("headers", [{}, ORIGIN])
def test_a_cacheable_response_always_varies_on_origin_once(client: TestClient, headers: dict[str, str]) -> None:
    """Without it, a copy cached from a request with no Origin has no CORS headers and the web cannot read it."""
    vary = [part.strip().lower() for part in client.get(PATH, headers=headers).headers["Vary"].split(",")]
    assert vary.count("origin") == 1


def test_a_keyed_request_gets_no_public_header(client: TestClient) -> None:
    assert "Cache-Control" not in client.get(PATH, headers={"X-API-Key": "test"}).headers


def test_an_error_gets_no_public_header(monkeypatch: pytest.MonkeyPatch) -> None:
    async def missing(*_: object) -> bytes:
        raise HTTPException(status_code=503, detail="unavailable")

    monkeypatch.setattr(nfl_router, "cached_week_line_only_json", missing)
    res = TestClient(app).get(PATH)
    assert res.status_code == 503
    assert "Cache-Control" not in res.headers
