"""The tennis chain that other scheduled jobs start, and when it is due."""
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

GITHUB = Path(__file__).resolve().parents[2] / ".github"
WORKFLOWS = GITHUB / "workflows"
CHAIN = ("tennis-ingest.yml", "tennis-odds.yml", "tennis-predictions.yml")
NOW = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)


def _workflow(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _triggers(workflow: dict) -> dict:
    return workflow[True]  # YAML 1.1 reads the bare key `on` as true.


def _script():
    spec = importlib.util.spec_from_file_location("tennis_refresh_due", GITHUB / "scripts" / "tennis_refresh_due.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(hours_ago: float, conclusion: str | None = "success", status: str = "completed") -> dict:
    return {"status": status, "conclusion": conclusion, "updated_at": _stamp(hours_ago)}


def _job(hours_ago: float, conclusion: str | None = "success", name: str = "Matches / livetennisapi Match Ingest") -> dict:
    return {"name": name, "conclusion": conclusion, "completed_at": _stamp(hours_ago)}


def _stamp(hours_ago: float) -> str:
    return (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.mark.parametrize(("runs", "jobs", "due"), [
    ([], [], True),
    ([_run(4.1)], [], True),
    ([_run(3.9)], [], False),
    ([_run(9), _run(1)], [], False),
    ([_run(1, "failure")], [], True),
    ([_run(0, None, "in_progress")], [], False),
    ([_run(0, None, "queued")], [], False),
    ([_run(9)], [_job(2)], False),
    ([_run(9)], [_job(5)], True),
    ([_run(9)], [_job(2, "failure")], True),
    ([_run(9)], [_job(2, "skipped")], True),
    ([_run(9)], [_job(0.1, name="Check")], True),
])
def test_the_chain_is_due_four_hours_after_the_last_good_match_ingest(runs, jobs, due):
    assert _script().is_due(runs, jobs, NOW) is due


def test_every_scheduled_job_outside_the_chain_can_start_it():
    scheduled = {
        workflow["name"] for path in WORKFLOWS.glob("*.yml")
        if path.name not in CHAIN and "schedule" in _triggers(workflow := _workflow(path.name))
    }
    trigger = _triggers(_workflow("tennis-refresh.yml"))["workflow_run"]
    assert set(trigger["workflows"]) == scheduled
    assert trigger["types"] == ["completed"]


def test_only_trusted_jobs_start_it():
    """A workflow_run job reads the secrets, so a pull request must never reach it."""
    names = set(_triggers(_workflow("tennis-refresh.yml"))["workflow_run"]["workflows"])
    for path in WORKFLOWS.glob("*.yml"):
        workflow = _workflow(path.name)
        if workflow["name"] in names:
            assert set(_triggers(workflow)) <= {"schedule", "workflow_dispatch"}


def test_matches_then_odds_then_forecasts_run_only_when_due():
    jobs = _workflow("tennis-refresh.yml")["jobs"]
    assert jobs["matches"]["if"] == "needs.check.outputs.due == 'true'"
    assert [jobs[name]["needs"] for name in ("matches", "odds", "forecasts")] == ["check", "matches", "odds"]
    for name, file in zip(("matches", "odds", "forecasts"), CHAIN, strict=True):
        assert jobs[name]["uses"] == f"./.github/workflows/{file}"
        assert jobs[name]["secrets"] == "inherit"
        assert "workflow_call" in _triggers(_workflow(file))


def test_it_follows_only_successful_scheduled_runs():
    """The called workflows read the same event and skip themselves after a failed one.

    A listed job started by hand must not write matches or spend odds requests.
    """
    condition = " ".join(_workflow("tennis-refresh.yml")["jobs"]["check"]["if"].split())
    assert condition == (
        "github.event.workflow_run.conclusion == 'success' && github.event.workflow_run.event == 'schedule'"
    )


def test_the_match_ingest_job_keeps_the_name_the_due_check_reads():
    assert _workflow("tennis-ingest.yml")["jobs"]["livetennis"]["name"] == _script().INGEST_JOB
