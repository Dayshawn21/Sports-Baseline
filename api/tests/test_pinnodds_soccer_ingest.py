import asyncio
import logging
from collections import Counter
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core.game_odds import THREE_WAY_MONEYLINE, GameMarket
from app.ingest import pinnodds_soccer
from app.ingest.pinnodds_soccer import FetchFailure, fetch_board, run, select_markets

KEY = "k" * 24
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
KICKOFF = NOW + timedelta(hours=3)


def _board(**overrides: object) -> dict[str, object]:
    event: dict[str, object] = {
        "event_id": 1001, "league_id": 1980, "parent_id": None, "event_type": "prematch",
        "home": "Man United", "away": "Nottingham Forest", "starts": KICKOFF.isoformat().replace("+00:00", "Z"),
        "periods": {"num_0": {"money_line": {"home": 2.0, "draw": 3.5, "away": 4.0}}},
    }
    event.update(overrides)
    return {"events": [event, {**event, "event_id": 1002, "parent_id": 1001}]}


GAME = {"game_id": 7, "competition": "eng.1", "start_utc": KICKOFF, "home_team": "360", "away_team": "393"}


def _client(status: int = 200, body: object | None = None, seen: list[httpx.Request] | None = None) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=_board() if body is None else body)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _fetch(status: int = 200, body: object | None = None, seen: list[httpx.Request] | None = None) -> object:
    async def go() -> object:
        async with _client(status, body, seen) as client:
            return await fetch_board(client, KEY)
    return asyncio.run(go())


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int, GameMarket]]:
    rows: list[tuple[int, int, GameMarket]] = []

    async def fake_load(days_ahead: int) -> list[dict[str, object]]:
        return [dict(GAME)]

    async def fake_store(markets: list[tuple[int, int, GameMarket]], counts: Counter[str]) -> None:
        rows.extend(markets)
        counts["written"] += len(markets)

    monkeypatch.setattr(pinnodds_soccer, "load_games", fake_load)
    monkeypatch.setattr(pinnodds_soccer, "store", fake_store)
    monkeypatch.setattr(pinnodds_soccer, "_now", lambda: NOW)
    monkeypatch.setattr(pinnodds_soccer.settings, "pinnodds_api_key", KEY)
    return rows


def _run(client: httpx.AsyncClient, dry_run: bool = False) -> dict[str, int]:
    async def go() -> dict[str, int]:
        async with client:
            return await run(7, dry_run, client=client)
    return asyncio.run(go())


def test_the_board_request_sends_the_key_as_a_header_only() -> None:
    seen: list[httpx.Request] = []
    assert _fetch(seen=seen) == _board()
    assert len(seen) == 1
    assert seen[0].headers["x-portal-apikey"] == KEY
    assert KEY not in str(seen[0].url)
    assert seen[0].url.params["sport_id"] == "1"


@pytest.mark.parametrize(("status", "body", "category"), [
    (429, {}, "rate_limited"),
    (500, {}, "http_500"),
    (401, {}, "http_401"),
    (200, [], "invalid_payload"),
    (200, {"events": None}, "invalid_payload"),
])
def test_fetch_failures_are_safe_categories(status: int, body: object, category: str) -> None:
    with pytest.raises(FetchFailure) as caught:
        _fetch(status, body)
    assert str(caught.value) == category
    assert caught.value.__cause__ is None


def test_select_markets_ties_a_board_match_to_its_stored_game() -> None:
    counts: Counter[str] = Counter()
    selected = select_markets(_board(), [GAME], NOW, counts)
    assert [(game_id, event_id) for game_id, event_id, _ in selected] == [(7, 1001)]
    assert selected[0][2].market == THREE_WAY_MONEYLINE
    assert counts["matched"] == 1
    assert counts["child_event"] == 1


def test_select_markets_skips_a_started_match_and_counts_unmapped_names() -> None:
    counts: Counter[str] = Counter()
    assert select_markets(_board(), [GAME], KICKOFF, counts) == []
    assert counts["started"] == 1
    counts.clear()
    assert select_markets(_board(home="Real Mallorca B"), [GAME], NOW, counts) == []
    assert counts["unmapped_team"] == 1


def test_no_stored_games_means_no_request(monkeypatch: pytest.MonkeyPatch, stored: list[object]) -> None:
    async def no_games(days_ahead: int) -> list[dict[str, object]]:
        return []

    monkeypatch.setattr(pinnodds_soccer, "load_games", no_games)
    seen: list[httpx.Request] = []
    counts = _run(_client(seen=seen))
    assert seen == []
    assert counts["requests"] == 0
    assert stored == []


def test_a_real_run_writes_one_three_way_market(stored: list[tuple[int, int, GameMarket]]) -> None:
    counts = _run(_client())
    assert counts["requests"] == 1
    assert counts["written"] == 1
    assert [(game_id, event_id, market.market) for game_id, event_id, market in stored] == [
        (7, 1001, THREE_WAY_MONEYLINE),
    ]


def test_a_dry_run_requests_once_and_writes_nothing(stored: list[object]) -> None:
    counts = _run(_client(), dry_run=True)
    assert counts["requests"] == 1
    assert counts["matched"] == 1
    assert stored == []


@pytest.mark.parametrize(("status", "flag"), [(429, "rate_limited"), (500, "failed")])
def test_a_failed_request_writes_nothing_and_never_logs_the_key(
    status: int, flag: str, stored: list[object], caplog: pytest.LogCaptureFixture,
) -> None:
    seen: list[httpx.Request] = []
    with caplog.at_level(logging.DEBUG):
        counts = _run(_client(status, {}, seen))
    assert len(seen) == 1
    assert counts[flag] == 1
    assert stored == []
    assert all(KEY not in record.getMessage() for record in caplog.records)
    assert KEY not in str(counts)


def test_a_missing_key_with_games_to_price_is_an_error(monkeypatch: pytest.MonkeyPatch, stored: list[object]) -> None:
    monkeypatch.setattr(pinnodds_soccer.settings, "pinnodds_api_key", " ")
    with pytest.raises(ValueError, match="PINNODDS_API_KEY"):
        _run(_client())


def test_the_default_window_spans_an_international_break() -> None:
    assert pinnodds_soccer.DEFAULT_DAYS_AHEAD == 14


@pytest.mark.parametrize("days_ahead", [0, 15, True])
def test_invalid_days_ahead_fails_before_any_call(days_ahead: object, stored: list[object]) -> None:
    with pytest.raises(ValueError, match="days_ahead"):
        asyncio.run(run(days_ahead))  # type: ignore[arg-type]


def test_store_writes_through_the_shared_writer(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    class FakeSession:
        async def __aenter__(self) -> "FakeSession":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        def begin(self) -> "FakeSession":
            return self

    async def fake_insert(db: object, sport: str, game_id: int, provider: str, book: str, market: GameMarket, **kwargs: object) -> int:
        calls.append({"sport": sport, "game_id": game_id, "provider": provider, "book": book, **kwargs})
        return 1

    monkeypatch.setattr(pinnodds_soccer, "SessionLocal", FakeSession)
    monkeypatch.setattr(pinnodds_soccer.sport_game_odds, "insert_snapshot", fake_insert)
    counts: Counter[str] = Counter()
    market = select_markets(_board(), [GAME], NOW, Counter())[0][2]
    asyncio.run(pinnodds_soccer.store([(7, 1001, market)], counts))
    assert counts["written"] == 1
    assert calls == [{
        "sport": "soccer", "game_id": 7, "provider": "pinnodds", "book": "pinnacle",
        "game_types": ("REG",), "event_id": 1001, "books": {"pinnacle"},
    }]
