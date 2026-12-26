from pathlib import Path

from app.core.error_tracking import FAILED_STATUS_CODES, scrub_event, sentry_options

DSN = "https://public@o0.ingest.sentry.io/0"


def test_no_dsn_means_no_sentry():
    assert sentry_options("", "production", "abc123") is None
    assert sentry_options("   ", "production", "abc123") is None


def test_options_keep_personal_data_and_bodies_out():
    options = sentry_options(DSN, "production", "abc123")

    assert options is not None
    assert options["dsn"] == DSN
    assert options["send_default_pii"] is False
    assert options["max_request_body_size"] == "never"
    assert options["include_local_variables"] is False
    assert options["auto_session_tracking"] is False
    assert options["trace_propagation_targets"] == []
    assert options["before_send"] is scrub_event
    assert "traces_sample_rate" not in options
    assert "profiles_sample_rate" not in options


def test_environment_and_release_come_from_settings():
    options = sentry_options(f"  {DSN} ", " Production ", " abc123 ")

    assert options is not None
    assert options["dsn"] == DSN
    assert options["environment"] == "production"
    assert options["release"] == "abc123"


def test_a_local_run_without_a_commit_has_no_release():
    options = sentry_options(DSN, "dev", "")

    assert options is not None
    assert options["environment"] == "dev"
    assert "release" not in options


def test_server_errors_are_reported_except_the_deliberate_503():
    assert 500 in FAILED_STATUS_CODES
    assert 502 in FAILED_STATUS_CODES
    assert 599 in FAILED_STATUS_CODES
    assert 503 not in FAILED_STATUS_CODES
    assert 404 not in FAILED_STATUS_CODES
    assert 600 not in FAILED_STATUS_CODES


def _event():
    return {
        "level": "error",
        "exception": {"values": [{"type": "ValueError", "value": "boom", "stacktrace": {"frames": [{"function": "f"}]}}]},
        "request": {
            "url": "https://api.example.com/ask",
            "method": "POST",
            "query_string": "date=2026-12-01",
            "headers": {"X-API-Key": "secret", "CF-Connecting-IP": "203.0.113.9"},
            "cookies": {"session": "x"},
            "data": {"question": "Who wins tonight?"},
            "env": {"REMOTE_ADDR": "203.0.113.9"},
        },
        "user": {"ip_address": "203.0.113.9"},
        "breadcrumbs": {"values": [{"category": "uvicorn.access", "message": '203.0.113.9:0 - "POST /ask HTTP/1.1" 200'}]},
    }


def test_scrub_removes_headers_cookies_body_env_user_and_breadcrumbs():
    scrubbed = scrub_event(_event(), {})

    assert scrubbed is not None
    assert scrubbed["request"] == {
        "url": "https://api.example.com/ask",
        "method": "POST",
        "query_string": "date=2026-12-01",
    }
    assert "user" not in scrubbed
    assert "breadcrumbs" not in scrubbed
    assert scrubbed["exception"] == _event()["exception"]
    assert scrubbed["level"] == "error"


def test_scrub_leaves_the_input_event_unchanged():
    event = _event()
    scrub_event(event, {})

    assert event == _event()


def test_scrub_handles_an_event_without_a_request():
    event = {"level": "error", "message": "no request here"}

    assert scrub_event(event, {}) == event


def test_core_module_never_imports_the_sdk():
    source = (Path(__file__).resolve().parents[1] / "app" / "core" / "error_tracking.py").read_text(encoding="utf-8")

    imports = [line for line in source.splitlines() if line.lstrip().startswith(("import ", "from "))]
    assert imports
    assert not [line for line in imports if "sentry_sdk" in line]
