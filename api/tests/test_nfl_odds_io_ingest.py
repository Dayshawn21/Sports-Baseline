import asyncio
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.odds_api_io_quota import can_request
from app.ingest import game_odds_io, nfl_odds_io
from app.services.nfl.odds_source import NflOddsIoSource

NOW = datetime(2026, 10, 7, 15, tzinfo=UTC)
GAMES = [
    {"game_id": 65, "game_date": date(2026, 10, 8), "start_utc": datetime(2026, 10, 9, 0, 15, tzinfo=UTC), "home_team": "DAL", "away_team": "TB"},
    {"game_id": 66, "game_date": date(2026, 10, 7), "start_utc": datetime(2026, 10, 7, 13, 30, tzinfo=UTC), "home_team": "JAX", "away_team": "PHI"},
    {"game_id": 67, "game_date": date(2026, 10, 8), "start_utc": datetime(2026, 10, 9, 0, 15, tzinfo=UTC), "home_team": "NYG", "away_team": "WAS"},
]


def _event(event_id: int, home: str, away: str, day: str, status: str = "pending", league: str = "usa-nfl") -> dict[str, object]:
    return {"id": event_id, "home": home, "away": away, "date": f"{day}T00:15:00Z", "status": status, "league": {"slug": league}}


def test_the_floor_stops_before_a_request_would_cross_it_and_on_an_unknown_balance() -> None:
    assert can_request(21, 20)
    assert not can_request(20, 20)
    assert not can_request(None, 20)


def test_only_pending_nfl_events_for_unstarted_stored_games_are_selected() -> None:
    events = [
        _event(1, "New York Giants", "Washington Commanders", "2026-10-09"),
        _event(3, "Jacksonville Jaguars", "Philadelphia Eagles", "2026-10-07"),
        _event(4, "Dallas Cowboys", "Tampa Bay Buccaneers", "2026-10-09", status="settled"),
        _event(5, "Miami Dolphins", "Buffalo Bills", "2026-10-09"),
        _event(6, "Dallas Cowboys", "Tampa Bay Buccaneers", "2026-10-09", league="ncaa"),
    ]

    selected, counts = game_odds_io.select_events(NflOddsIoSource(), events, GAMES, NOW)

    assert {key: (value.game_id, value.homes_agree) for key, value in selected.items()} == {1: (67, True)}
    assert (counts["started"], counts["not_pending"], counts["unmatched"]) == (1, 1, 2)


def test_two_events_for_one_game_are_both_skipped_rather_than_both_stored() -> None:
    events = [
        _event(1, "Dallas Cowboys", "Tampa Bay Buccaneers", "2026-10-09"),
        _event(2, "Tampa Bay Buccaneers", "Dallas Cowboys", "2026-10-09"),
    ]
    selected, counts = game_odds_io.select_events(NflOddsIoSource(), events, GAMES, NOW)
    assert selected == {} and counts["conflicting_game"] == 2


def test_the_source_requests_draftkings_and_fanduel_on_regular_season_games() -> None:
    source = NflOddsIoSource()
    assert ",".join(source.bookmakers) == "DraftKings,FanDuel"
    assert (source.sport, source.io_sport, source.league_slug, source.game_types) == ("nfl", "american-football", "usa-nfl", ("REG",))


@pytest.mark.parametrize(("counts", "exit_code"), [
    ({"failed": 1, "failed_at_events": 1}, 1),
    ({"failed": 1}, None),
    ({"stopped_at_floor": 1}, None),
])
def test_only_a_failed_discovery_call_fails_the_job(monkeypatch: pytest.MonkeyPatch, counts: dict[str, int], exit_code: int | None) -> None:
    monkeypatch.setattr(nfl_odds_io.sys, "argv", ["nfl_odds_io"])
    monkeypatch.setattr(nfl_odds_io, "run", AsyncMock(return_value=counts))
    if exit_code is None:
        asyncio.run(nfl_odds_io._main())
        return
    with pytest.raises(SystemExit) as result:
        asyncio.run(nfl_odds_io._main())
    assert result.value.code == exit_code


@pytest.mark.parametrize(("balance", "requests", "stopped"), [(40, 1, 1), (41, 2, 0)])
def test_the_default_floor_keeps_forty_requests_for_tennis(
    monkeypatch: pytest.MonkeyPatch, balance: int, requests: int, stopped: int,
) -> None:
    events = [_event(1, "New York Giants", "Washington Commanders", "2026-10-09")]
    get = AsyncMock(side_effect=[(events, balance), ([], balance - 1)])
    monkeypatch.setattr(game_odds_io, "SessionLocal", MagicMock(return_value=AsyncMock()))
    monkeypatch.setattr(NflOddsIoSource, "load_games", AsyncMock(return_value=GAMES))
    monkeypatch.setattr(game_odds_io, "_get", get)
    monkeypatch.setattr(game_odds_io, "_now", lambda: NOW)
    monkeypatch.setattr(game_odds_io.settings, "odds_api_key", "test-secret")

    counts = asyncio.run(nfl_odds_io.run(dry_run=True))

    assert get.await_count == requests
    assert counts.get("stopped_at_floor", 0) == stopped
