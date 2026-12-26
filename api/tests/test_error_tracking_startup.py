"""How the API starts Sentry, with the SDK's transport kept in memory."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import main

API_DIR = Path(__file__).resolve().parents[1]

# A subprocess, because sentry_sdk.init patches Starlette and httpx for the whole process.
PROBE = '''
import json
import httpx
import sentry_sdk
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

items = []

class Memory(Transport):
    def capture_envelope(self, envelope):
        items.extend((item.type, item.get_event()) for item in envelope.items)

real_init = sentry_sdk.init
sentry_sdk.init = lambda **options: real_init(**options, transport=Memory)

from app.main import app

sent = []

def upstream(request):
    sent.append(sorted(request.headers.keys()))
    return httpx.Response(200)

@app.post("/probe/{code}")
async def probe(code: int, request: Request):
    question = (await request.json())["question"]
    async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
        await client.get("https://third-party.example/")
    if code == 500:
        raise RuntimeError("probe failed")
    raise HTTPException(code, "probe")

client = TestClient(app, raise_server_exceptions=False)
counts = {}
for code in (404, 503, 502, 500):
    before = len(items)
    client.post(f"/probe/{code}", json={"question": "body-marker"},
                headers={"X-API-Key": "key-marker", "CF-Connecting-IP": "203.0.113.9"})
    counts[code] = len(items) - before
print("PROBE " + json.dumps({"counts": counts, "types": sorted({kind for kind, _ in items}),
                             "events": [event for _, event in items], "sent": sent}, default=str))
'''


@pytest.fixture(scope="module")
def probe():
    env = {
        **os.environ, "API_ENV": "dev", "RENDER_GIT_COMMIT": "abc123",
        "SENTRY_DSN": "https://publickey@o0.ingest.sentry.io/4242",
    }
    result = subprocess.run(
        [sys.executable, "-c", PROBE], cwd=API_DIR, env=env, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    line = next(line for line in result.stdout.splitlines() if line.startswith("PROBE "))
    return json.loads(line.removeprefix("PROBE ")), result.stderr


def test_only_unexpected_server_errors_are_reported(probe):
    report, _ = probe

    assert report["counts"] == {"404": 0, "503": 0, "502": 1, "500": 1}
    assert report["types"] == ["event"]


def test_a_reported_error_holds_no_visitor_data(probe):
    report, _ = probe
    events = json.dumps(report["events"])

    assert "probe failed" in events
    for marker in ("body-marker", "key-marker", "203.0.113.9"):
        assert marker not in events


def test_outgoing_requests_carry_no_sentry_headers(probe):
    report, _ = probe

    assert len(report["sent"]) == 4
    for headers in report["sent"]:
        assert not {"sentry-trace", "baggage", "traceparent"} & set(headers)


def test_startup_logs_the_project_but_not_the_key(probe):
    _, log = probe

    assert "Error tracking on: Sentry project 4242, environment dev, release abc123" in log
    assert "publickey" not in log


def test_startup_says_when_error_tracking_is_off(monkeypatch, caplog):
    monkeypatch.setattr(main.settings, "sentry_dsn", "")

    with caplog.at_level("INFO", logger="app"):
        main.configure_error_tracking()

    assert "Error tracking off: SENTRY_DSN is not set" in caplog.text


@pytest.mark.parametrize("dsn", ["not-a-dsn", "https://o0.ingest.sentry.io/1", "https://badkey@o0.ingest.sentry.io/"])
def test_a_malformed_dsn_leaves_error_tracking_off(monkeypatch, caplog, dsn):
    monkeypatch.setattr(main.settings, "sentry_dsn", dsn)

    with caplog.at_level("INFO", logger="app"):
        main.configure_error_tracking()

    assert [record.levelname for record in caplog.records] == ["ERROR"]
    assert "Error tracking off: SENTRY_DSN is not a valid DSN" in caplog.text
    assert dsn not in caplog.text
