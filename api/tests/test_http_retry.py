import logging
import sys
from datetime import datetime, timezone

import httpx
import pytest
import requests
from tenacity import RetryCallState, wait_fixed

from app.ingest.http_retry import InvalidRetryAfter, log_retry, retry_after_seconds, wait_retry_after

NOW = datetime(2026, 10, 24, 16, 30, tzinfo=timezone.utc)
REQUEST = httpx.Request("GET", "https://provider.test/feed")


@pytest.mark.parametrize("header,delay", [
    ("5", 5.0), (" 30 ", 30.0), ("1.5", 1.5), ("0", 0.0),
    ("Sat, 24 Oct 2026 16:30:05 GMT", 5.0),
    ("Sat, 24 Oct 2026 16:29:00 GMT", 0.0),
])
def test_retry_after_reads_seconds_and_aware_http_dates(header: str, delay: float) -> None:
    assert retry_after_seconds(header, NOW) == delay


@pytest.mark.parametrize("header", ["", "soon", "-5", "nan", "inf", "Sat, 24 Oct 2026 16:30:05"])
def test_retry_after_rejects_what_it_cannot_trust(header: str) -> None:
    with pytest.raises(InvalidRetryAfter):
        retry_after_seconds(header, NOW)


def _httpx_error(status: int, headers: dict[str, str] | None = None) -> httpx.HTTPStatusError:
    response = httpx.Response(status, headers=headers, request=REQUEST)
    return httpx.HTTPStatusError("status", request=REQUEST, response=response)


def _requests_error(status: int, headers: dict[str, str] | None = None) -> requests.HTTPError:
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers or {})
    return requests.HTTPError("status", response=response)


def _state(exc: BaseException, attempt: int = 1) -> RetryCallState:
    state = RetryCallState(retry_object=None, fn=None, args=(), kwargs={})  # type: ignore[arg-type]
    state.attempt_number = attempt
    try:
        raise exc
    except BaseException:
        state.set_exception(sys.exc_info())  # type: ignore[arg-type]
    return state


def _wait(**kwargs: float) -> wait_retry_after:
    return wait_retry_after(wait_fixed(7), now=lambda: NOW, **kwargs)


@pytest.mark.parametrize("exc", [
    _httpx_error(429, {"Retry-After": "12"}),
    _requests_error(429, {"Retry-After": "12"}),
    _httpx_error(503, {"Retry-After": "Sat, 24 Oct 2026 16:30:12 GMT"}),
])
def test_provider_retry_after_wins_over_the_fallback(exc: BaseException) -> None:
    assert _wait()(_state(exc)) == 12.0


@pytest.mark.parametrize("exc", [
    _httpx_error(429), _httpx_error(429, {"Retry-After": "soon"}),
    _requests_error(500), httpx.ConnectError("down", request=REQUEST), ValueError("bad json"),
])
def test_missing_or_bad_retry_after_uses_the_fallback(exc: BaseException) -> None:
    assert _wait()(_state(exc)) == 7.0


def test_requests_error_without_a_response_uses_the_fallback() -> None:
    assert _wait()(_state(requests.HTTPError("no response"))) == 7.0


def test_zero_retry_after_is_raised_to_the_minimum() -> None:
    assert _wait(minimum=1.0)(_state(_httpx_error(429, {"Retry-After": "0"}))) == 1.0


def test_long_retry_after_is_capped_at_the_maximum() -> None:
    assert _wait(maximum=120.0)(_state(_httpx_error(429, {"Retry-After": "99999"}))) == 120.0


def test_retry_log_names_the_status_and_wait_without_upstream_text(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        log_retry(logging.getLogger("t"), "leagues", 5)(_with_sleep(_state(_httpx_error(429), attempt=2), 12.0))
        log_retry(logging.getLogger("t"), "leagues", 5)(_with_sleep(_state(ValueError("secret=abc")), 3.0))
    assert "leagues: HTTP 429, retrying in 12s (attempt 2/5)" in caplog.text
    assert "leagues: ValueError, retrying in 3s (attempt 1/5)" in caplog.text
    assert "secret" not in caplog.text


def _with_sleep(state: RetryCallState, seconds: float) -> RetryCallState:
    state.next_action = type("Action", (), {"sleep": seconds})()  # type: ignore[assignment]
    return state
