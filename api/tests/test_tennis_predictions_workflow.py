"""When each part of tennis-predictions.yml runs, by evaluating its own conditions."""
import re
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "tennis-predictions.yml"
JOB = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["predictions"]

DAILY = {"event_name": "schedule", "event": {"schedule": "30 13 * * *"}}
AFTER_ODDS = {"event_name": "workflow_run", "event": {"workflow_run": {"conclusion": "success"}}}
AFTER_FAILED_ODDS = {"event_name": "workflow_run", "event": {"workflow_run": {"conclusion": "failure"}}}
MANUAL = {"event_name": "workflow_dispatch", "event": {"inputs": {"job": "predictions"}}}
MANUAL_ELO_ONLY = {"event_name": "workflow_dispatch", "event": {"inputs": {"job": "tennis-elo-comparison"}}}


def _holds(condition: str | None, github: dict) -> bool:
    if condition is None:
        return True

    def value(match: re.Match[str]) -> str:
        found: object = github
        for key in match.group(1).split("."):
            found = found.get(key) if isinstance(found, dict) else None
        return repr(found)

    expression = re.sub(r"github\.([\w.]+)", value, condition)
    expression = expression.replace("&&", " and ").replace("||", " or ")
    return bool(eval(" ".join(expression.split()), {"__builtins__": {}}))


def _step(module: str) -> dict:
    return next(step for step in JOB["steps"] if module in step.get("run", ""))


@pytest.mark.parametrize(("github", "runs"), [
    (DAILY, True),
    (MANUAL, True),
    (AFTER_ODDS, True),
    (AFTER_FAILED_ODDS, False),
    (MANUAL_ELO_ONLY, False),
])
def test_forecasts_are_saved_daily_and_after_each_good_odds_update(github, runs):
    assert _holds(JOB["if"], github) is runs
    assert _holds(_step("app.ingest.predictions").get("if"), github)


@pytest.mark.parametrize(("github", "runs"), [(DAILY, True), (MANUAL, True), (AFTER_ODDS, False)])
def test_odds_updates_leave_prop_snapshots_to_their_own_schedule(github, runs):
    assert _holds(_step("app.ingest.prop_snapshots").get("if"), github) is runs
