import asyncio
import contextlib
import datetime as dt
import json
import logging

import anthropic
import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.ask_cost import max_question_cost_usd
from app.main import app
from app.routers.ask import ask_client_factory, ask_clock, ask_session_factory
from app.schemas.ask import ToolResult
from app.services.ask import answer_stream, guardrails, tools
from app.services.ask.answer_stream import ReservedStreamingResponse, ask_frames, error_kind
from app.services.ask.client import ask_prices, question_reserve_usd
from app.services.ask.stream import ERROR_MESSAGES, SSE_PING
from tests.helpers.ask_loop import (
    SETTINGS, FakeClient, FakeStream, _failing_client, _message, _slate_round, _text, _tool_use, ran,  # noqa: F401
)

NOW = dt.datetime(2026, 10, 28, 22, 0, tzinfo=dt.UTC)
# One second before midnight UTC: a test that read the wall clock for its spend
# date could disagree with the route here, and this clock never moves.
ROUTE_NOW = dt.datetime(2026, 10, 28, 23, 59, 59, tzinfo=dt.UTC)


class FakeSession:
    async def rollback(self):
        pass


class FakeSessions:
    """Stands in for SessionLocal: records that every session it opens is closed."""

    def __init__(self):
        self.opened = 0
        self.closed = 0

    def __call__(self):
        return self

    async def __aenter__(self):
        self.opened += 1
        return FakeSession()

    async def __aexit__(self, *exc):
        self.closed += 1


class RaisingMessages:
    def __init__(self, error):
        self.error = error

    def stream(self, **kwargs):
        raise self.error


class RaisingClient(FakeClient):
    def __init__(self, error):
        super().__init__()
        self.messages = RaisingMessages(error)


def _status_error(cls, status):
    response = httpx2.Response(status, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    return cls("secret detail from the provider", response=response, body=None)


def _frames(text):
    """(event, data) per frame; a comment frame reads as ("ping", None)."""
    frames = []
    for chunk in text.split("\n\n"):
        if not chunk:
            continue
        if chunk.startswith(":"):
            frames.append(("ping", None))
            continue
        event, data = chunk.split("\n")
        frames.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return frames


@pytest.fixture
def client():
    app.dependency_overrides[ask_clock] = lambda: ROUTE_NOW
    yield TestClient(app)
    app.dependency_overrides.pop(ask_clock, None)


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "ask_enabled", True)
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-test")
    # Pinned, so limits left in a local .env never decide a test.
    monkeypatch.setattr(settings, "ask_daily_spend_cap_usd", 1.0)
    monkeypatch.setattr(settings, "ask_daily_questions_per_ip", 20)


@pytest.fixture
def sessions():
    fake = FakeSessions()
    app.dependency_overrides[ask_session_factory] = lambda: fake
    yield fake
    app.dependency_overrides.pop(ask_session_factory, None)


@pytest.fixture
def use_client():
    def install(fake):
        app.dependency_overrides[ask_client_factory] = lambda: (lambda _settings: fake)
        return fake
    yield install
    app.dependency_overrides.pop(ask_client_factory, None)


@pytest.mark.parametrize(
    ("enabled", "key", "expected"),
    [(True, "sk-test", True), (True, "", False), (False, "sk-test", False), (False, "", False)],
)
def test_status_needs_the_setting_and_a_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, enabled: bool, key: str, expected: bool
) -> None:
    monkeypatch.setattr(settings, "ask_enabled", enabled)
    monkeypatch.setattr(settings, "anthropic_api_key", key)
    res = client.get("/ask/status")
    assert res.status_code == 200
    assert res.json() == {"enabled": expected}


def test_ask_is_off_by_default() -> None:
    assert type(settings).model_fields["ask_enabled"].default is False


@pytest.mark.parametrize("body", [{"question": "who plays?"}, {"question": ""}, {}])
def test_disabled_is_a_404_before_the_body_is_read(client, monkeypatch, body):
    monkeypatch.setattr(settings, "ask_enabled", False)
    assert client.post("/ask", json=body).status_code == 404


@pytest.mark.parametrize("question", ["", "   ", "x" * 501])
def test_a_bad_question_is_a_422(client, enabled, question):
    assert client.post("/ask", json={"question": question}).status_code == 422


def test_no_key_is_a_503(client, monkeypatch):
    monkeypatch.setattr(settings, "ask_enabled", True)
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    res = client.post("/ask", json={"question": "who plays?"})
    assert res.status_code == 503
    assert res.json() == {"detail": "Ask Lineform is not configured"}


def test_a_two_tool_question_streams_status_text_then_done(client, enabled, sessions, use_client, monkeypatch):
    async def slate(inp, ctx):
        return ToolResult(tool="get_slate", sport=inp.sport, url="/nba", as_of=NOW)

    monkeypatch.setitem(tools.EXECUTORS, "get_slate", slate)
    fake = use_client(FakeClient(
        _message(
            _text("Let me check."),
            _tool_use("toolu_1", "get_slate", {"sport": "nba"}),
            _tool_use("toolu_2", "get_weather", {}),
            stop="tool_use",
        ),
        _message(_text("Two games "), _text("tonight.")),
    ))

    res = client.post("/ask", json={"question": "  who plays tonight?  "})

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    assert res.headers["cache-control"] == "no-cache"
    assert _frames(res.text) == [
        ("text", {"delta": "Let me check."}),
        ("tool_start", {"name": "get_slate", "sport": "nba"}),
        ("tool_end", {"name": "get_slate", "ok": True}),
        ("tool_start", {"name": "get_weather", "sport": None}),
        ("tool_end", {"name": "get_weather", "ok": False}),
        ("text", {"delta": "Two games "}),
        ("text", {"delta": "tonight."}),
        ("done", {"stop": "answered", "text": "Two games tonight."}),
    ]
    assert fake.messages.calls[0]["messages"][0]["content"].endswith("\n\nwho plays tonight?")
    assert fake.closed
    assert (sessions.opened, sessions.closed) == (1, 1)


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (_status_error(anthropic.RateLimitError, 429), "busy"),
        (_status_error(anthropic.OverloadedError, 529), "busy"),
        (_status_error(anthropic.InternalServerError, 500), "unavailable"),
        (anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com")), "unavailable"),
        (RuntimeError("password=hunter2"), "failed"),
    ],
)
def test_a_raised_error_ends_with_fixed_copy(client, enabled, sessions, use_client, error, kind):
    fake = use_client(RaisingClient(error))
    res = client.post("/ask", json={"question": "who plays?"})

    assert res.status_code == 200
    assert _frames(res.text) == [("error", {"message": ERROR_MESSAGES[kind]})]
    assert "secret" not in res.text and "hunter2" not in res.text
    assert fake.closed
    assert sessions.closed == sessions.opened == 1


def test_error_kind_covers_every_sdk_error():
    assert error_kind(_status_error(anthropic.BadRequestError, 400)) == "unavailable"
    assert error_kind(ValueError()) == "failed"


class HangingStream:
    def __init__(self):
        self.exited = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.exited = True

    @property
    async def text_stream(self):
        await asyncio.Event().wait()
        yield ""


class HangingMessages:
    def __init__(self):
        self.stream_opened = HangingStream()

    def stream(self, **kwargs):
        return self.stream_opened


class HangingClient(FakeClient):
    def __init__(self):
        super().__init__()
        self.messages = HangingMessages()


RESERVE = 0.05
ONE_REQUEST = max_question_cost_usd(ask_prices(SETTINGS), 1, SETTINGS.ask_max_tokens)


def _reserve():
    return guardrails.spend.reserve(NOW.date(), RESERVE, 1.0)


def _frames_for(fake, sessions, ping_seconds=0.01, reservation=None):
    reservation = reservation or _reserve()
    return ask_frames("who plays?", fake, sessions, None, SETTINGS, NOW, True, reservation, ping_seconds=ping_seconds)


def test_silence_sends_a_ping_and_a_disconnect_closes_everything():
    fake, sessions = HangingClient(), FakeSessions()

    async def run():
        frames = _frames_for(fake, sessions)
        first = await anext(frames)
        await frames.aclose()  # what Starlette does when the browser goes away
        return first

    assert asyncio.run(run()) == SSE_PING
    assert fake.messages.stream_opened.exited
    assert fake.closed
    assert (sessions.opened, sessions.closed) == (1, 1)


QUESTION_LOG = "app.services.ask.answer_stream"


def _question_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == QUESTION_LOG and r.getMessage().startswith("ask question")]


def _drain(frames):
    async def run():
        return [frame async for frame in frames]
    return asyncio.run(run())


def test_a_finished_question_records_its_cost_and_logs_one_line(caplog):
    caplog.set_level(logging.INFO, logger=QUESTION_LOG)
    fake = FakeClient(_message(_text("Two games tonight."), input_tokens=2000, output_tokens=100))

    _drain(_frames_for(fake, FakeSessions()))

    # 2,000 input at $0.10 and 100 output at $0.50 per million tokens.
    assert guardrails.spend.spent(NOW.date()) == pytest.approx(0.00025)
    assert guardrails.spend.held(NOW.date()) == 0.0
    [line] = _question_lines(caplog)
    assert "stop=answered requests=1 input=2000 output=100 cache_read=0 cache_write=0 cost_usd=0.000250" in line
    assert "tools= " in line
    assert "who plays?" not in line and "Two games" not in line


def test_a_failed_round_still_records_the_rounds_before_it(caplog, ran):
    caplog.set_level(logging.INFO, logger=QUESTION_LOG)
    fake = _failing_client(_slate_round(900, 60), RuntimeError("secret detail"))

    frames = _frames(''.join(_drain(_frames_for(fake, FakeSessions()))))

    assert frames[-1][0] == "error"
    assert guardrails.spend.spent(NOW.date()) == pytest.approx(0.00012)
    [line] = _question_lines(caplog)
    assert "stop=error requests=1 input=900 output=60" in line
    assert "tools=get_slate " in line
    assert "secret detail" not in line


class ScriptedMessages:
    def __init__(self, *streams):
        self.streams = list(streams)

    def stream(self, **kwargs):
        return self.streams.pop(0)


def test_a_disconnect_after_a_round_records_it_as_cancelled(caplog, ran):
    caplog.set_level(logging.INFO, logger=QUESTION_LOG)
    fake = FakeClient()
    fake.messages = ScriptedMessages(FakeStream(_slate_round(900, 60)), HangingStream())

    async def run():
        frames = _frames_for(fake, FakeSessions(), ping_seconds=5)
        seen = [await anext(frames), await anext(frames)]  # tool_start, tool_end
        await frames.aclose()
        return seen

    seen = asyncio.run(run())

    assert [event for event, _ in _frames("".join(seen))] == ["tool_start", "tool_end"]
    # Round 2 was cut off mid-stream: round 1's 0.00012 plus one request's worst case (F-81, F-82).
    assert guardrails.spend.spent(NOW.date()) == pytest.approx(0.00012 + ONE_REQUEST)
    assert guardrails.spend.held(NOW.date()) == 0.0
    [line] = _question_lines(caplog)
    assert "stop=cancelled requests=1" in line
    assert line.endswith("partial=1")


def _cancel_first_round(reservation=None):
    async def run():
        frames = _frames_for(HangingClient(), FakeSessions(), reservation=reservation)
        await anext(frames)  # a ping: the stream is open, no usage yet
        await frames.aclose()

    asyncio.run(run())


def test_a_disconnect_during_the_first_round_counts_one_request(caplog):
    caplog.set_level(logging.INFO, logger=QUESTION_LOG)

    _cancel_first_round()

    assert guardrails.spend.spent(NOW.date()) == pytest.approx(ONE_REQUEST)
    assert guardrails.spend.held(NOW.date()) == 0.0
    [line] = _question_lines(caplog)
    assert "stop=cancelled requests=0" in line
    assert line.endswith("partial=1")


def test_a_cut_off_round_never_settles_above_the_hold():
    small = guardrails.spend.reserve(NOW.date(), ONE_REQUEST / 2, 1.0)

    _cancel_first_round(reservation=small)

    assert guardrails.spend.spent(NOW.date()) == pytest.approx(ONE_REQUEST / 2)
    assert guardrails.spend.held(NOW.date()) == 0.0


def test_a_question_that_never_reached_claude_records_nothing(caplog):
    caplog.set_level(logging.INFO, logger=QUESTION_LOG)
    error = _status_error(anthropic.RateLimitError, 429)

    _drain(_frames_for(RaisingClient(error), FakeSessions()))

    assert guardrails.spend.spent(NOW.date()) == 0.0
    assert guardrails.spend.held(NOW.date()) == 0.0
    assert _question_lines(caplog) == []


def test_a_disconnect_after_the_answer_finished_keeps_its_stop(caplog):
    caplog.set_level(logging.INFO, logger=QUESTION_LOG)
    fake = FakeClient(_message(_text("Two games tonight.")))

    async def run():
        frames = _frames_for(fake, FakeSessions(), ping_seconds=5)
        await anext(frames)  # the text delta; the answer has finished, `done` is not yet sent
        await asyncio.sleep(0)
        await frames.aclose()

    asyncio.run(run())

    [line] = _question_lines(caplog)
    assert "stop=answered " in line


def _today():
    return ROUTE_NOW.date()


@pytest.fixture
def counted_client():
    """Installs a factory that counts how many clients the route constructed."""
    made = []

    def install(*responses):
        def factory(_settings):
            fake = FakeClient(*responses)
            made.append(fake)
            return fake
        app.dependency_overrides[ask_client_factory] = lambda: factory
        return made
    yield install
    app.dependency_overrides.pop(ask_client_factory, None)


def test_a_visitor_past_the_daily_limit_gets_a_429_and_costs_nothing(client, enabled, sessions, counted_client, monkeypatch):
    monkeypatch.setattr(settings, "ask_daily_questions_per_ip", 3)
    made = counted_client(_message(_text("ok")))

    for _ in range(3):
        assert client.post("/ask", json={"question": "who plays?"}).status_code == 200
    res = client.post("/ask", json={"question": "who plays?"})

    assert res.status_code == 429
    assert res.json() == {"detail": "You've used today's 3 questions. Try again tomorrow."}
    assert int(res.headers["Retry-After"]) > 0
    assert len(made) == 3


def test_a_spent_budget_is_a_503_that_does_not_use_a_question(client, enabled, sessions, counted_client, monkeypatch):
    monkeypatch.setattr(settings, "ask_daily_questions_per_ip", 1)
    made = counted_client(_message(_text("ok")))
    guardrails.spend.record(_today(), settings.ask_daily_spend_cap_usd)

    res = client.post("/ask", json={"question": "who plays?"})
    assert res.status_code == 503
    assert res.json() == {"detail": "Ask Lineform has reached today's limit. It resets at midnight UTC."}
    assert made == []

    monkeypatch.setattr(guardrails, "spend", guardrails.DailySpend())
    assert client.post("/ask", json={"question": "who plays?"}).status_code == 200


def test_a_bad_or_disabled_question_counts_nothing(client, enabled, sessions, counted_client, monkeypatch):
    monkeypatch.setattr(settings, "ask_daily_questions_per_ip", 1)
    counted_client(_message(_text("ok")))

    assert client.post("/ask", json={"question": "   "}).status_code == 422
    monkeypatch.setattr(settings, "ask_enabled", False)
    assert client.post("/ask", json={"question": "who plays?"}).status_code == 404
    monkeypatch.setattr(settings, "ask_enabled", True)
    assert client.post("/ask", json={"question": "who plays?"}).status_code == 200


def test_an_answered_question_adds_to_the_cap_the_route_checks(client, enabled, sessions, counted_client, monkeypatch):
    # The real loop settles spend under the same UTC date the route checks: room
    # for one reservation plus less than the first question's $0.00025.
    monkeypatch.setattr(settings, "ask_daily_spend_cap_usd", question_reserve_usd(settings) + 0.0001)
    counted_client(_message(_text("ok"), input_tokens=2000, output_tokens=100))

    assert client.post("/ask", json={"question": "who plays?"}).status_code == 200
    assert client.post("/ask", json={"question": "who plays?"}).status_code == 503


def test_a_question_in_flight_holds_its_reserve_against_the_next(client, enabled, sessions, counted_client, monkeypatch):
    # Room for one reservation and a bit: before F-26 every question in flight passed.
    monkeypatch.setattr(settings, "ask_daily_spend_cap_usd", question_reserve_usd(settings) * 1.5)
    made = counted_client(_message(_text("ok")))
    in_flight = guardrails.spend.reserve(_today(), question_reserve_usd(settings), settings.ask_daily_spend_cap_usd)

    assert client.post("/ask", json={"question": "who plays?"}).status_code == 503
    assert made == []

    in_flight.settle(0.001)
    assert client.post("/ask", json={"question": "who plays?"}).status_code == 200
    assert guardrails.spend.held(_today()) == 0.0


def test_a_refused_visitor_holds_nothing(client, enabled, sessions, counted_client, monkeypatch):
    monkeypatch.setattr(settings, "ask_daily_questions_per_ip", 1)
    counted_client(_message(_text("ok"), input_tokens=0, output_tokens=0))

    assert client.post("/ask", json={"question": "who plays?"}).status_code == 200
    assert client.post("/ask", json={"question": "who plays?"}).status_code == 429
    assert guardrails.spend.held(_today()) == 0.0


def test_a_missing_key_holds_nothing(client, enabled, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    assert client.post("/ask", json={"question": "who plays?"}).status_code == 503
    assert guardrails.spend.held(_today()) == 0.0


def test_a_disconnect_before_the_stream_starts_releases_the_hold():
    fake, sessions = HangingClient(), FakeSessions()
    reservation = _reserve()
    response = ReservedStreamingResponse(_frames_for(fake, sessions, reservation=reservation), reservation, {})

    async def receive():
        await asyncio.sleep(0)  # lets the response reach its first send
        return {"type": "http.disconnect"}

    async def send(message):
        await asyncio.Event().wait()  # the browser left while the headers were going out

    asyncio.run(response({"type": "http"}, receive, send))

    # The body never ran, so its own `finally` never could: the response released the hold.
    assert sessions.opened == 0
    assert guardrails.spend.held(NOW.date()) == 0.0
    assert guardrails.spend.spent(NOW.date()) == 0.0


def test_a_body_left_suspended_is_closed_and_settled():
    fake = FakeClient(_message(_text("Two games tonight."), input_tokens=2000, output_tokens=100))
    sessions = FakeSessions()
    reservation = _reserve()
    response = ReservedStreamingResponse(_frames_for(fake, sessions, ping_seconds=5, reservation=reservation), reservation, {})

    async def receive():
        await asyncio.Event().wait()

    async def send(message):
        if message["type"] == "http.response.body":
            raise OSError("socket went away")

    with pytest.raises((OSError, ExceptionGroup)):
        asyncio.run(response({"type": "http"}, receive, send))

    # The real cost lands before the release, so the release cannot drop it.
    assert guardrails.spend.spent(NOW.date()) == pytest.approx(0.00025)
    assert guardrails.spend.held(NOW.date()) == 0.0
    assert (sessions.opened, sessions.closed) == (1, 1)


def test_a_search_adds_its_embedding_tokens_to_the_settled_cost(caplog, monkeypatch):
    caplog.set_level(logging.INFO, logger=QUESTION_LOG)

    @contextlib.asynccontextmanager
    async def fake_embedder(settings, usage):
        async def embed(query):
            usage.add_embedding(1_000)
            return (0.1,) * 1024
        yield embed

    async def nearest(db, vector, limit=4):
        return []

    monkeypatch.setattr(answer_stream, "docs_embedder", fake_embedder)
    monkeypatch.setattr(tools.doc_chunks_repo, "nearest_chunks", nearest)
    fake = FakeClient(
        _message(_tool_use("t1", "search_docs", {"query": "what is CLV"}), stop="tool_use"),
        _message(_text("The docs do not cover it.")),
    )

    _drain(_frames_for(fake, FakeSessions()))

    # Two rounds of 900 input and 60 output ($0.00012 each), plus 1,000 Voyage tokens at $0.06 per million.
    assert guardrails.spend.spent(NOW.date()) == pytest.approx(0.00024 + 0.00006)
    [line] = _question_lines(caplog)
    assert "requests=2" in line and "tools=search_docs " in line and " embed=1000 " in line
    assert fake.messages.calls[0]["tools"] is tools.TOOLS_WITH_SEARCH


def test_without_a_voyage_key_the_question_gets_no_search_tool():
    fake = FakeClient(_message(_text("No games tonight.")))
    _drain(_frames_for(fake, FakeSessions()))
    assert fake.messages.calls[0]["tools"] is tools.TOOLS


def test_without_a_voyage_key_the_question_opens_no_http_client(monkeypatch):
    def no_client(*args, **kwargs):
        raise AssertionError("an HTTP client was opened with no Voyage key")

    monkeypatch.setattr(httpx, "AsyncClient", no_client)
    fake = FakeClient(_message(_text("No games tonight.")))
    _drain(_frames_for(fake, FakeSessions()))
    assert fake.messages.calls[0]["tools"] is tools.TOOLS
