import asyncio
import json
from datetime import date, datetime, timezone

import httpx
import pytest

from app.ingest import tennis_book_check as check

DAY = date(2027, 1, 10)
START = datetime(2027, 1, 10, 18, tzinfo=timezone.utc)
ROWS = [
    {"match_id": n, "start_utc": START, "tour": "CHALLENGER", "p1_name": f"Ann {name}", "p2_name": f"Bea {name}son"}
    for n, name in enumerate(("Alder", "Birch", "Cedar"), start=1)
]


def _event(n: int, status: str = "pending", league: str = "Challenger - Canberra, Australia") -> dict:
    row = ROWS[n - 1]
    return {"id": 100 + n, "home": row["p2_name"], "away": row["p1_name"], "date": "2027-01-10T18:00:00Z",
            "status": status, "league": {"name": league}}


class Provider:
    """Answers like Odds-API.io, counting requests."""

    def __init__(self, listed: dict, remaining: int = 90):
        self.listed, self.remaining, self.asked = listed, remaining, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.remaining -= 1
        headers = {"x-ratelimit-remaining": str(self.remaining)}
        if request.url.path.endswith("/bookmakers/selected"):
            self.asked.append("selected")
            return httpx.Response(200, json=["FanDuel", "DraftKings"], headers=headers)
        book = request.url.params["bookmaker"]
        self.asked.append(book)
        answer = self.listed[book]
        if isinstance(answer, int):
            return httpx.Response(answer, json={"error": "no"}, headers=headers)
        return httpx.Response(200, json=[_event(n) for n in answer], headers=headers)


def _run(provider: Provider, tmp_path, **kwargs):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as client:
            return await check.run_day(client, "secret-key", ROWS, DAY, tmp_path, **{"min_challenger": 1, **kwargs})
    return asyncio.run(go())


LISTED = {"FanDuel": [1], "BetMGM": [1, 2, 3], "Caesars": [1], "BetRivers": []}


def test_a_day_costs_four_requests_plus_one_selection_read(tmp_path):
    provider = Provider(LISTED)
    day = _run(provider, tmp_path)
    assert provider.asked == ["FanDuel", "BetMGM", "Caesars", "BetRivers", "selected"]
    assert (day.stored, day.baseline, day.added) == (3, 1, {"BetMGM": 2, "Caesars": 0, "BetRivers": 0})
    assert check.load_days(tmp_path) == [day]


def test_the_second_day_skips_the_selection_read_and_refused_books(tmp_path):
    _run(Provider({**LISTED, "Caesars": 403}), tmp_path)
    provider = Provider(LISTED)

    async def second():
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as client:
            return await check.run_day(client, "k", ROWS, date(2027, 1, 11), tmp_path, min_challenger=1)
    asyncio.run(second())
    assert provider.asked == ["FanDuel", "BetMGM", "BetRivers"]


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


def test_nothing_is_sent_on_a_thin_slate_a_repeat_day_or_after_two_days(tmp_path):
    provider = Provider(LISTED)
    with pytest.raises(check.BookCheckStopped, match="Challenger"):
        _run(provider, tmp_path, min_challenger=4)
    for name in ("2027-01-10", "2027-01-08"):
        (tmp_path / f"{name}.json").write_text(json.dumps({"stored": 1, "baseline": 1, "added": {}}))
        with pytest.raises(check.BookCheckStopped, match="already"):
            _run(provider, tmp_path)
    assert provider.asked == []


def test_only_unstarted_singles_that_match_a_stored_row_count():
    events = [_event(1), _event(2, status="live"), _event(3, league="Challenger - Canberra, Doubles")]
    assert check.linked_matches(ROWS, events) == {1}


def test_the_command_sends_nothing_without_the_spend_flag():
    assert check.parse_args([]).spend is False
    assert check.parse_args(["--spend"]).spend is True
