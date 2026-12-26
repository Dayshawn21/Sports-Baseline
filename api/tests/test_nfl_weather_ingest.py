import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy.exc import OperationalError

from app.ingest import nfl_weather
from app.nfl.weather import stadium_for_home_team

KICKOFF = datetime(2026, 12, 6, 18, 0, tzinfo=UTC)
PAYLOAD = {
    "hourly": {
        "time": ["2026-12-06T18:00"],
        "temperature_2m": [31],
        "wind_speed_10m": [12],
        "wind_gusts_10m": [20],
        "precipitation_probability": [10],
    }
}
Handler = Callable[[httpx.Request], httpx.Response]


class FakeSession:
    """Tracks which stored games were committed and whether a transaction is open."""

    def __init__(self, games: list[dict]) -> None:
        self.games = games
        self.pending: list[int] = []
        self.committed: list[int] = []
        self.in_transaction = False
        self.insert_error: Exception | None = None

    async def __aenter__(self) -> "FakeSession":
        return self

    async def __aexit__(self, *exc: object) -> None:
        self.pending.clear()

    async def commit(self) -> None:
        self.committed += self.pending
        self.pending.clear()
        self.in_transaction = False


def _game(game_id: int, home_team: str, kickoff: datetime | None = KICKOFF) -> dict:
    return {"game_id": game_id, "home_team": home_team, "start_utc": kickoff}


def _is_for(request: httpx.Request, team: str) -> bool:
    stadium = stadium_for_home_team(team)
    assert stadium is not None
    return float(request.url.params["latitude"]) == stadium.latitude


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    recorded: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        recorded.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    return recorded


@pytest.fixture
def setup(monkeypatch: pytest.MonkeyPatch, sleeps: list[float]) -> Callable[[list[dict], Handler], FakeSession]:
    real_client = httpx.AsyncClient

    def install(games: list[dict], handler: Handler) -> FakeSession:
        db = FakeSession(games)

        async def get_games(session: FakeSession, days_ahead: int) -> list[dict]:
            session.in_transaction = True
            return session.games

        async def insert(session: FakeSession, game_id: int, *values: object) -> int:
            if session.insert_error is not None:
                raise session.insert_error
            session.in_transaction = True
            session.pending.append(game_id)
            return game_id

        monkeypatch.setattr(nfl_weather, "SessionLocal", lambda: db)
        monkeypatch.setattr(nfl_weather.nfl_repo, "get_upcoming_games_needing_weather", get_games)
        monkeypatch.setattr(nfl_weather.nfl_repo, "insert_game_weather_snapshot", insert)
        monkeypatch.setattr(
            nfl_weather.httpx, "AsyncClient",
            lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
        )
        return db

    return install


@pytest.mark.parametrize("first_failure", ["connect_timeout", "connect_error", 429, 503])
def test_transient_failure_that_recovers_stores_the_forecast(setup, sleeps, first_failure) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls > 1:
            return httpx.Response(200, json=PAYLOAD)
        if first_failure == "connect_timeout":
            raise httpx.ConnectTimeout("", request=request)
        if first_failure == "connect_error":
            raise httpx.ConnectError("", request=request)
        return httpx.Response(first_failure)

    db = setup([_game(1, "BUF")], handler)

    counts = asyncio.run(nfl_weather.run())

    assert db.committed == [1]
    assert (counts["stored"], counts["failed"]) == (1, 0)
    assert calls == 2
    assert len(sleeps) == 1


def test_one_failing_stadium_is_logged_and_counted_while_others_are_committed(setup, caplog) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if _is_for(request, "GB"):
            raise httpx.ConnectTimeout("", request=request)
        return httpx.Response(200, json=PAYLOAD)

    db = setup([_game(1, "BUF"), _game(2, "GB"), _game(3, "CHI")], handler)

    counts = asyncio.run(nfl_weather.run())

    assert db.committed == [1, 3]
    assert (counts["outdoor"], counts["stored"], counts["failed"]) == (3, 2, 1)
    assert any("game 2" in r.getMessage() and "ConnectTimeout" in r.getMessage() for r in caplog.records)


def test_total_outage_fails_the_run_within_a_bounded_number_of_attempts(setup, sleeps) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectTimeout("", request=request)

    db = setup([_game(1, "BUF"), _game(2, "GB")], handler)

    with pytest.raises(nfl_weather.AllForecastsFailed):
        asyncio.run(nfl_weather.run())

    assert db.committed == []
    assert calls == 2 * nfl_weather.FETCH_ATTEMPTS
    assert max(sleeps) <= nfl_weather.MAX_RETRY_WAIT_S


def test_long_retry_after_is_capped(setup, sleeps) -> None:
    db = setup([_game(1, "BUF")], lambda request: httpx.Response(429, headers={"Retry-After": "3600"}))

    with pytest.raises(nfl_weather.AllForecastsFailed):
        asyncio.run(nfl_weather.run())

    assert db.committed == []
    assert set(sleeps) == {nfl_weather.MAX_RETRY_WAIT_S}


def test_permanent_status_is_not_retried(setup, sleeps) -> None:
    setup([_game(1, "BUF")], lambda request: httpx.Response(400))

    with pytest.raises(nfl_weather.AllForecastsFailed):
        asyncio.run(nfl_weather.run())

    assert sleeps == []


@pytest.mark.parametrize("games", [[], [_game(1, "DET")], [_game(1, "BUF", kickoff=None)]])
def test_run_with_nothing_to_fetch_succeeds(setup, games) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no forecast should be requested")

    setup(games, handler)

    counts = asyncio.run(nfl_weather.run())

    assert (counts["outdoor"], counts["stored"], counts["failed"]) == (0, 0, 0)


def test_no_transaction_is_open_while_waiting_on_the_provider(setup) -> None:
    open_during_fetch: list[bool] = []

    def handler(request: httpx.Request) -> httpx.Response:
        open_during_fetch.append(db.in_transaction)
        return httpx.Response(200, json=PAYLOAD)

    db = setup([_game(1, "BUF"), _game(2, "GB")], handler)

    asyncio.run(nfl_weather.run())

    assert open_during_fetch == [False, False]


def test_database_error_still_fails_the_run(setup) -> None:
    db = setup([_game(1, "BUF"), _game(2, "GB")], lambda request: httpx.Response(200, json=PAYLOAD))
    db.insert_error = OperationalError("insert", {}, Exception("connection lost"))

    with pytest.raises(OperationalError):
        asyncio.run(nfl_weather.run())
