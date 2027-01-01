import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core.tennis_book_coverage import DayCoverage
from app.ingest import tennis_book_check as check

NOW = datetime(2027, 1, 10, 15, tzinfo=timezone.utc)
START = datetime(2027, 1, 10, 18, tzinfo=timezone.utc)
ROWS = [
    {"match_id": n, "start_utc": START, "tour": "CHALLENGER", "p1_name": f"Ann {name}", "p2_name": f"Bea {name}son"}
    for n, name in enumerate(("Alder", "Birch", "Cedar"), start=1)
]


def _event(n: int, status: str = "pending", league: str = "Challenger - Canberra, Australia") -> dict:
    row = ROWS[n - 1]
    return {"id": 100 + n, "home": row["p2_name"], "away": row["p1_name"],
            "status": status, "league": {"name": league}}


class Provider:
    """Answers like Odds-API.io, counting requests."""

    def __init__(self, listed: dict, remaining: int = 90, selected: httpx.Response | None = None):
        self.listed, self.remaining, self.asked = listed, remaining, []
        self.selected = selected or httpx.Response(200, json=["FanDuel", "DraftKings", "Other"])

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.remaining -= 1
        headers = {"x-ratelimit-remaining": str(self.remaining)}
        if request.url.path.endswith("/bookmakers/selected"):
            self.asked.append("selected")
            return self.selected
        book = request.url.params["bookmaker"]
        self.asked.append(book)
        answer = self.listed[book]
        if isinstance(answer, int):
            return httpx.Response(answer, json={"error": "no"}, headers=headers)
        return httpx.Response(200, json=[_event(n) for n in answer], headers=headers)


def _run(provider: Provider, tmp_path, now: datetime = NOW, **kwargs):
    rows = [{**row, "start_utc": now + timedelta(hours=3)} for row in ROWS]
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as client:
            return await check.run_day(client, "secret-key", rows, now, tmp_path, **{"min_challenger": 1, **kwargs})
    return asyncio.run(go())


LISTED = {"FanDuel": [1], "BetMGM": [1, 2, 3], "Caesars": [1], "BetRivers": [1, 2]}


def test_a_day_costs_four_requests_plus_one_selection_read(tmp_path):
    provider = Provider(LISTED)
    day = _run(provider, tmp_path)
    assert provider.asked == ["FanDuel", "BetMGM", "Caesars", "BetRivers", "selected"]
    assert (day.stored, day.baseline, day.added) == (3, 1, {"BetMGM": 2, "Caesars": 0, "BetRivers": 1})
    assert (day.start, day.end) == (NOW, NOW + timedelta(hours=24))
    assert check.load_days(tmp_path) == [day]


@pytest.mark.parametrize("answer", [403, []])
def test_the_second_day_skips_the_selection_read_and_books_that_listed_nothing(tmp_path, answer):
    _run(Provider({**LISTED, "Caesars": answer}), tmp_path)
    provider = Provider(LISTED)
    _run(provider, tmp_path, now=NOW + timedelta(hours=24))
    assert provider.asked == ["FanDuel", "BetMGM", "BetRivers"]


def test_a_second_window_that_overlaps_the_first_sends_nothing(tmp_path):
    _run(Provider(LISTED), tmp_path, now=datetime(2027, 1, 10, 23, 50, tzinfo=timezone.utc))
    provider = Provider(LISTED)
    with pytest.raises(check.BookCheckStopped, match="overlap"):
        _run(provider, tmp_path, now=datetime(2027, 1, 11, 0, 10, tzinfo=timezone.utc))
    assert provider.asked == []


@pytest.mark.parametrize("answer", [403, []])
def test_no_usable_candidate_is_inconclusive_and_saves_nothing(tmp_path, answer):
    with pytest.raises(check.BookCheckStopped, match="inconclusive"):
        _run(Provider({"FanDuel": [1], "BetMGM": answer, "Caesars": answer, "BetRivers": answer}), tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_overlapping_runs_spend_one_day_of_requests(tmp_path):
    provider = Provider(LISTED)
    rows = [{**row, "start_utc": NOW + timedelta(hours=3)} for row in ROWS]

    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.01)
        return provider(request)

    async def both():
        async with httpx.AsyncClient(transport=httpx.MockTransport(slow)) as client:
            runs = [check.run_day(client, "k", rows, NOW, tmp_path, min_challenger=1) for _ in range(2)]
            return await asyncio.gather(*runs, return_exceptions=True)
    outcomes = asyncio.run(both())
    assert [type(outcome) for outcome in outcomes] == [DayCoverage, check.BookCheckStopped]
    assert len(provider.asked) == 5


def test_a_leftover_lock_is_reported_and_kept(tmp_path):
    provider = Provider(LISTED)
    (tmp_path / check.LOCK_NAME).touch()
    with pytest.raises(check.BookCheckStopped, match="running"):
        _run(provider, tmp_path)
    assert provider.asked == []
    assert (tmp_path / check.LOCK_NAME).exists()


@pytest.mark.parametrize("listed", [
    {**LISTED, "FanDuel": []},
    {**LISTED, "FanDuel": 403},
    {**LISTED, "BetMGM": 500},
    {**LISTED, "BetMGM": 429},
    dict.fromkeys(LISTED, [1, 2]),
])
def test_an_unusable_answer_stops_the_day_and_saves_nothing(tmp_path, listed):
    with pytest.raises(check.BookCheckStopped) as stopped:
        _run(Provider(listed), tmp_path)
    assert "secret-key" not in str(stopped.value)
    assert list(tmp_path.iterdir()) == []


def test_an_empty_fanduel_list_costs_one_request(tmp_path):
    provider = Provider({**LISTED, "FanDuel": []})
    with pytest.raises(check.BookCheckStopped):
        _run(provider, tmp_path)
    assert provider.asked == ["FanDuel"]


def test_it_leaves_the_shared_quota_for_the_odds_jobs(tmp_path):
    provider = Provider(LISTED, remaining=check.MIN_REQUESTS_REMAINING + 1)
    with pytest.raises(check.BookCheckStopped, match="floor"):
        _run(provider, tmp_path)
    assert provider.asked == ["FanDuel"]


def test_a_refused_book_still_counts_against_the_quota_floor(tmp_path):
    provider = Provider({**LISTED, "BetMGM": 403}, remaining=check.MIN_REQUESTS_REMAINING + 2)
    with pytest.raises(check.BookCheckStopped, match="floor"):
        _run(provider, tmp_path)
    assert provider.asked == ["FanDuel", "BetMGM"]


def test_the_selection_read_is_skipped_at_the_floor_and_the_full_day_is_kept(tmp_path):
    provider = Provider(LISTED, remaining=check.MIN_REQUESTS_REMAINING + 4)
    day = _run(provider, tmp_path)
    assert provider.asked == ["FanDuel", "BetMGM", "Caesars", "BetRivers"]
    assert check.load_days(tmp_path) == [day]


@pytest.mark.parametrize("selected", [
    httpx.Response(403, json={"error": "bad apiKey=secret-key"}),
    httpx.Response(200, json=["FanDuel", "secret-key"]),
    httpx.Response(200, json={"bookmakers": [{"name": "FanDuel"}], "apiKey": "secret-key"}),
    httpx.Response(200, text="apiKey=secret-key"),
])
def test_the_selection_read_never_logs_the_providers_own_text(tmp_path, caplog, selected):
    with caplog.at_level(logging.DEBUG):
        _run(Provider(LISTED, selected=selected), tmp_path)
    assert "secret-key" not in caplog.text
    assert "Selected books" in caplog.text


def test_nothing_is_sent_on_a_thin_slate_a_repeat_or_after_two_days(tmp_path):
    provider = Provider(LISTED)
    with pytest.raises(check.BookCheckStopped, match="Challenger"):
        _run(provider, tmp_path, min_challenger=4)
    for days_ago, reason in ((0, "overlap"), (2, "finished")):
        start = NOW - timedelta(days=days_ago)
        body = {"start": start.isoformat(), "end": (start + timedelta(days=1)).isoformat(),
                "stored": 1, "baseline": 1, "added": {"BetMGM": 0}}
        (tmp_path / f"{start.date()}.json").write_text(json.dumps(body))
        with pytest.raises(check.BookCheckStopped, match=reason):
            _run(provider, tmp_path)
    assert provider.asked == []


def test_only_unstarted_singles_that_match_a_stored_row_count():
    events = [_event(1), _event(2, status="live"), _event(3, league="Challenger - Canberra, Doubles")]
    assert check.linked_matches(ROWS, events) == {1}


def test_the_command_sends_nothing_without_the_spend_flag():
    assert check.parse_args([]).spend is False
    assert check.parse_args(["--spend"]).spend is True
