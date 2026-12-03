import asyncio
from datetime import UTC, date, datetime

import httpx
import pytest

from app.core.soccer_season import MLS, MLS_COMPETITIONS, SOCCER_COMPETITIONS, is_mls_league_match
from app.ingest import espn_soccer
from app.ingest.espn_soccer import (
    Scoreboard,
    SeasonFetch,
    SoccerMatch,
    _retryable,
    build_season,
    fetch_season,
    format_summary,
    parse_scoreboard,
    run,
)


def _event(
    event_id: str = "401",
    kickoff: str | None = "2026-11-28T15:00Z",
    status: str = "STATUS_FULL_TIME",
    completed: bool = True,
    home: tuple[str, str, str | None] = ("357", "Leeds United", "2"),
    away: tuple[str, str, str | None] = ("359", "Arsenal", "1"),
    season: int = 2026,
    slug: str = "2026-27-english-premier-league",
) -> dict[str, object]:
    def competitor(side: str, team: tuple[str, str, str | None]) -> dict[str, object]:
        row: dict[str, object] = {"homeAway": side, "team": {"id": team[0], "displayName": team[1]}}
        if team[2] is not None:
            row["score"] = team[2]
        return row

    event: dict[str, object] = {
        "id": event_id,
        "season": {"year": season, "slug": slug},
        "status": {"type": {"name": status, "completed": completed}},
        "competitions": [{"competitors": [competitor("home", home), competitor("away", away)]}],
    }
    if kickoff is not None:
        event["date"] = kickoff
    return event


def _parse(*events: dict[str, object], season: int = 2026) -> tuple[list[SoccerMatch], dict[str, int]]:
    payload: Scoreboard = {"events": list(events)}  # type: ignore[typeddict-item]
    matches, skipped = parse_scoreboard(payload, "eng.1", season)
    return matches, dict(skipped)


def test_final_match_keeps_ids_kickoff_and_90_minute_score() -> None:
    matches, skipped = _parse(_event())
    assert skipped == {}
    (match,) = matches
    assert match.event_id == "401"
    assert match.competition == "eng.1"
    assert match.season == 2026
    assert match.week is None
    assert match.start_utc == datetime(2026, 11, 28, 15, 0, tzinfo=UTC)
    assert match.game_date == date(2026, 11, 28)
    assert (match.home_team, match.home_team_name) == ("357", "Leeds United")
    assert (match.away_team, match.away_team_name) == ("359", "Arsenal")
    assert (match.home_score, match.away_score, match.status) == (2, 1, "final")


def test_scheduled_match_drops_espn_placeholder_scores() -> None:
    (match,), _ = _parse(_event(status="STATUS_SCHEDULED", completed=False, home=("357", "Leeds", "0"), away=("359", "Arsenal", "0")))
    assert (match.status, match.home_score, match.away_score) == ("scheduled", None, None)


def test_postponed_match_is_stored_without_score() -> None:
    (match,), _ = _parse(_event(status="STATUS_POSTPONED", completed=False, home=("357", "Leeds", None), away=("359", "Arsenal", None)))
    assert (match.status, match.home_score, match.away_score) == ("postponed", None, None)


def test_unknown_status_is_stored_scheduled_without_score_and_counted() -> None:
    matches, skipped = _parse(_event(status="STATUS_FINAL_AET"), _event(event_id="402", status="STATUS_SECOND_HALF", completed=False))
    assert [(m.status, m.home_score, m.away_score) for m in matches] == [("scheduled", None, None)] * 2
    assert skipped == {"unknown_status:STATUS_FINAL_AET": 1, "unknown_status:STATUS_SECOND_HALF": 1}


def test_abandoned_match_keeps_no_partial_score() -> None:
    (match,), skipped = _parse(_event(status="STATUS_ABANDONED", completed=False, home=("357", "Nantes", "0"), away=("359", "Toulouse", "0")))
    assert (match.status, match.home_score, match.away_score) == ("abandoned", None, None)
    assert skipped == {}


def test_completed_match_missing_a_score_is_unknown() -> None:
    (match,), skipped = _parse(_event(away=("359", "Arsenal", None)))
    assert (match.status, match.home_score, match.away_score) == ("scheduled", None, None)
    assert skipped == {"unknown_status:STATUS_FULL_TIME": 1}


def test_play_off_wrong_season_bad_kickoff_and_missing_team_are_skipped() -> None:
    matches, skipped = _parse(
        _event(event_id="1", slug="relegation-playoff"),
        _event(event_id="2", season=2025),
        _event(event_id="3", kickoff=None),
        _event(event_id="4", kickoff="not a date"),
        _event(event_id="5", home=("", "Leeds United", "2")),
        _event(event_id=""),
    )
    assert matches == []
    assert skipped == {"not_league_match": 1, "wrong_season": 1, "bad_kickoff": 2, "missing_team": 1, "missing_id": 1}


def test_event_without_one_home_and_one_away_side_is_missing_team() -> None:
    event = _event()
    competitors = event["competitions"][0]["competitors"]  # type: ignore[index]
    competitors[1]["homeAway"] = "home"
    _, skipped = _parse(event)
    assert skipped == {"missing_team": 1}


def test_late_evening_eastern_kickoff_keeps_the_eastern_date() -> None:
    (match,), _ = _parse(_event(kickoff="2026-08-15T02:30Z"))
    assert match.game_date == date(2026, 8, 14)


def _match(event_id: str, day: date, competition: str = "eng.1", status: str = "final") -> SoccerMatch:
    return SoccerMatch(
        event_id=event_id, competition=competition, season=2026, week=None, game_date=day,
        start_utc=datetime(day.year, day.month, day.day, 15, tzinfo=UTC),
        home_team="1", home_team_name="Home", away_team="2", away_team_name="Away",
        home_score=None, away_score=None, status=status,
    )


def test_week_one_holds_the_first_match_in_any_league() -> None:
    games = build_season([
        _match("a", date(2026, 8, 21), "eng.1"),
        _match("b", date(2026, 8, 14), "fra.1"),
        _match("c", date(2026, 8, 17), "esp.1"),
        _match("d", date(2026, 8, 23), "ger.1"),
        _match("e", date(2026, 8, 24), "ita.1"),
    ])
    assert {game.event_id: game.week for game in games} == {"b": 1, "a": 2, "c": 2, "d": 2, "e": 3}
    assert [game.event_id for game in games] == ["b", "c", "a", "d", "e"]


def test_a_match_seen_twice_keeps_the_later_fetch() -> None:
    games = build_season([
        _match("a", date(2026, 8, 15), status="postponed"),
        _match("b", date(2026, 8, 16)),
        _match("a", date(2026, 9, 30), status="scheduled"),
    ])
    assert len(games) == 2
    replayed = next(game for game in games if game.event_id == "a")
    assert (replayed.game_date, replayed.status, replayed.week) == (date(2026, 9, 30), "scheduled", 8)


def test_empty_season_builds_nothing() -> None:
    assert build_season([]) == []


def _scoreboard_client(failing: str | None = None, seen: list[str] | None = None) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        competition = request.url.path.split("/")[-2]
        month = request.url.params["dates"]
        if seen is not None:
            seen.append(f"{competition} {month}")
        if competition == failing:
            return httpx.Response(404, json={})
        if month != "202608":
            return httpx.Response(200, json={"events": []})
        day = 14 if competition == "fra.1" else 22
        return httpx.Response(200, json={"events": [
            _event(event_id=f"{competition}-1", kickoff=f"2026-08-{day}T15:00Z"),
            _event(event_id=f"{competition}-2", kickoff=f"2026-08-{day + 7}T15:00Z", status="STATUS_SCHEDULED", completed=False),
        ]})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _fetch_season(failing: str | None = None, seen: list[str] | None = None) -> SeasonFetch:
    async def go() -> SeasonFetch:
        async with _scoreboard_client(failing, seen) as client:
            return await fetch_season(client, 2026, SOCCER_COMPETITIONS, pace=0)
    return asyncio.run(go())


def test_season_fetch_calls_each_league_for_each_month_and_numbers_weeks() -> None:
    seen: list[str] = []
    result = _fetch_season(seen=seen)
    assert len(seen) == 60
    assert seen[:2] == ["eng.1 202607", "eng.1 202608"]
    assert result.failed == {}
    assert len(result.games) == 10
    weeks = {game.event_id: game.week for game in result.games}
    assert weeks["fra.1-1"] == 1
    assert weeks["eng.1-1"] == 2
    assert weeks["eng.1-2"] == 3


def test_a_failed_league_is_recorded_and_the_others_still_load() -> None:
    result = _fetch_season(failing="ger.1")
    assert result.failed == {"ger.1": "http_404"}
    assert {game.competition for game in result.games} == {"eng.1", "esp.1", "ita.1", "fra.1"}


@pytest.mark.parametrize("status", [400, 403, 404, 429, 500, 503])
def test_rate_limits_and_server_errors_are_retried(status: int) -> None:
    request = httpx.Request("GET", "https://example.test/soccer")
    error = httpx.HTTPStatusError("failed", request=request, response=httpx.Response(status, request=request))
    assert _retryable(error) is (status in (403, 429) or status >= 500)
    assert _retryable(httpx.ConnectError("unavailable"))
    assert not _retryable(ValueError("malformed payload"))


@pytest.mark.parametrize(
    ("season", "competitions", "dry_run"),
    [
        (2020, SOCCER_COMPETITIONS, True),
        (2027, SOCCER_COMPETITIONS, True),
        (2026, ("usa.1",), True),
        (2026, ("eng.1",), False),
    ],
)
def test_invalid_inputs_fail_before_any_http_or_database_call(
    season: int, competitions: tuple[str, ...], dry_run: bool,
) -> None:
    with pytest.raises(ValueError):
        asyncio.run(run(season, competitions, dry_run, today=date(2026, 12, 2), pace=0))


def test_summary_counts_statuses_per_league_and_names_a_failure() -> None:
    result = _fetch_season(failing="ger.1")
    lines = format_summary(result, 2026, SOCCER_COMPETITIONS, dry_run=False)
    assert lines[0] == "Soccer stored nothing for the 2026 season: 1 league(s) failed"
    assert "  eng.1: final 1, scheduled 1; 2 teams" in lines
    assert "  ger.1: FAILED (http_404)" in lines
    assert lines[-1] == "Skipped: none"
    assert format_summary(_fetch_season(), 2026, SOCCER_COMPETITIONS, dry_run=True)[0] == (
        "Soccer would load 10 matches for the 2026 season"
    )


def _run_with(monkeypatch: pytest.MonkeyPatch, failed: dict[str, str], dry_run: bool) -> list[list[SoccerMatch]]:
    games = [_match("a", date(2026, 8, 15))]
    stored: list[list[SoccerMatch]] = []

    async def fake_fetch(
        client: httpx.AsyncClient, season: int, competitions: object, pace: float, group: object,
    ) -> SeasonFetch:
        return SeasonFetch(games=list(games), failed=dict(failed))

    async def fake_store(rows: list[SoccerMatch]) -> None:
        stored.append(list(rows))

    monkeypatch.setattr(espn_soccer, "fetch_season", fake_fetch)
    monkeypatch.setattr(espn_soccer, "store_season", fake_store)
    asyncio.run(run(2026, SOCCER_COMPETITIONS, dry_run, today=date(2026, 12, 2), pace=0))
    return stored


def test_a_real_run_with_every_league_loaded_stores_the_season_once(monkeypatch: pytest.MonkeyPatch) -> None:
    stored = _run_with(monkeypatch, failed={}, dry_run=False)
    assert [[game.event_id for game in rows] for rows in stored] == [["a"]]


def test_a_real_run_with_a_failed_league_stores_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _run_with(monkeypatch, failed={"ger.1": "http_404"}, dry_run=False) == []


@pytest.mark.parametrize("failed", [{}, {"ger.1": "http_404"}])
def test_a_dry_run_never_stores(monkeypatch: pytest.MonkeyPatch, failed: dict[str, str]) -> None:
    assert _run_with(monkeypatch, failed=failed, dry_run=True) == []


def _parse_mls(*events: dict[str, object], season: int = 2025) -> tuple[list[SoccerMatch], dict[str, int]]:
    payload: Scoreboard = {"events": list(events)}  # type: ignore[typeddict-item]
    matches, skipped = parse_scoreboard(payload, "usa.1", season, is_mls_league_match, skip_all_star=True)
    return matches, dict(skipped)


def test_mls_keeps_regular_and_sprint_season_matches_only() -> None:
    matches, skipped = _parse_mls(
        _event(event_id="reg", season=2025, slug="regular-season"),
        _event(event_id="pen", season=2025, slug="western-conference-playoffs---round-one", status="STATUS_FINAL_PEN"),
        _event(event_id="cup", season=2025, slug="mls-cup"),
        _event(event_id="star", season=2025, slug="all-star-game"),
    )
    assert [match.event_id for match in matches] == ["reg"]
    assert skipped == {"not_league_match": 3}
    (sprint,), _ = _parse_mls(
        _event(event_id="spr", season=2027, slug="sprint-season", status="STATUS_SCHEDULED", completed=False),
        season=2027,
    )
    assert (sprint.competition, sprint.season, sprint.status) == ("usa.1", 2027, "scheduled")


def _mls_client(seen: list[str]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        month = request.url.params["dates"]
        seen.append(f"{request.url.path.split('/')[-2]} {month}")
        if month != "202502":
            return httpx.Response(200, json={"events": []})
        return httpx.Response(200, json={"events": [
            _event(event_id="m1", kickoff="2025-02-22T21:45Z", season=2025, slug="regular-season"),
            _event(event_id="m2", kickoff="2025-03-01T21:45Z", season=2025, slug="regular-season"),
        ]})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _fetch_mls(season: int) -> tuple[SeasonFetch, list[str]]:
    seen: list[str] = []

    async def go() -> SeasonFetch:
        async with _mls_client(seen) as client:
            return await fetch_season(client, season, MLS_COMPETITIONS, pace=0, group=MLS)
    return asyncio.run(go()), seen


def test_mls_season_fetch_reads_the_calendar_year_and_numbers_weeks_from_the_mls_opener() -> None:
    result, seen = _fetch_mls(2025)
    assert seen == [f"usa.1 2025{month:02d}" for month in range(1, 13)]
    assert {game.event_id: game.week for game in result.games} == {"m1": 1, "m2": 2}


def test_the_2027_sprint_season_fetch_stops_at_june() -> None:
    _, seen = _fetch_mls(2027)
    assert seen[-1] == "usa.1 202706"
    assert len(seen) == 6


@pytest.mark.parametrize(
    ("season", "competitions", "dry_run", "today"),
    [
        (2027, MLS_COMPETITIONS, True, date(2026, 12, 2)),
        (2020, MLS_COMPETITIONS, True, date(2026, 12, 2)),
        (2026, ("eng.1",), True, date(2026, 12, 2)),
        (2027, MLS_COMPETITIONS, False, date(2027, 7, 1)),
    ],
)
def test_invalid_mls_inputs_fail_before_any_http_or_database_call(
    season: int, competitions: tuple[str, ...], dry_run: bool, today: date,
) -> None:
    with pytest.raises(ValueError):
        asyncio.run(run(season, competitions, dry_run, today=today, pace=0, group=MLS))


def test_a_real_mls_run_stores_its_season(monkeypatch: pytest.MonkeyPatch) -> None:
    stored: list[list[SoccerMatch]] = []
    groups: list[object] = []

    async def fake_fetch(
        client: httpx.AsyncClient, season: int, competitions: object, pace: float, group: object,
    ) -> SeasonFetch:
        groups.append(group)
        return SeasonFetch(games=[_match("m", date(2026, 3, 1), "usa.1")])

    async def fake_store(rows: list[SoccerMatch]) -> None:
        stored.append(list(rows))

    monkeypatch.setattr(espn_soccer, "fetch_season", fake_fetch)
    monkeypatch.setattr(espn_soccer, "store_season", fake_store)
    asyncio.run(run(2026, dry_run=False, today=date(2026, 12, 2), pace=0, group=MLS))
    assert groups == [MLS]
    assert [[game.competition for game in rows] for rows in stored] == [["usa.1"]]


def test_an_all_star_game_listed_as_regular_season_is_skipped() -> None:
    matches, skipped = _parse_mls(
        _event(
            event_id="star", season=2026, slug="regular-season",
            home=("9817", "MLS All-Stars", "1"), away=("20279", "Liga MX All-Stars", "1"),
        ),
        season=2026,
    )
    assert matches == []
    assert skipped == {"all_star_game": 1}


def test_the_all_star_name_check_never_runs_for_the_european_leagues() -> None:
    (match,), skipped = _parse(_event(home=("1", "Liga All-Stars", "1"), away=("359", "Arsenal", "0")))
    assert match.home_team_name == "Liga All-Stars"
    assert skipped == {}


def test_an_mls_team_with_a_null_name_is_stored_not_a_crash() -> None:
    event = _event(event_id="nul", season=2025, slug="regular-season")
    event["competitions"][0]["competitors"][0]["team"]["displayName"] = None  # type: ignore[index]
    matches, skipped = _parse_mls(event)
    assert [match.event_id for match in matches] == ["nul"]
    assert skipped == {}
