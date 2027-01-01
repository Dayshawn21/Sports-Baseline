"""When the tennis odds and prediction workflows run, by evaluating their own conditions."""
import re
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def _workflow(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _triggers(workflow: dict) -> dict:
    return workflow[True]  # YAML 1.1 reads the bare key `on` as true.


INGEST = _workflow("tennis-ingest.yml")
ODDS = _workflow("tennis-odds.yml")
PREDICTIONS = _workflow("tennis-predictions.yml")
JOB = PREDICTIONS["jobs"]["predictions"]

DAILY = {"event_name": "schedule", "event": {"schedule": "30 13 * * *"}}
AFTER_RUN = {"event_name": "workflow_run", "event": {"workflow_run": {"conclusion": "success"}}}
AFTER_FAILED_RUN = {"event_name": "workflow_run", "event": {"workflow_run": {"conclusion": "failure"}}}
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


@pytest.mark.parametrize(("workflow", "follows"), [(ODDS, INGEST), (PREDICTIONS, ODDS)])
def test_each_workflow_follows_the_one_whose_data_it_needs(workflow, follows):
    assert _triggers(workflow).get("workflow_run") == {"workflows": [follows["name"]], "types": ["completed"]}


@pytest.mark.parametrize(("github", "runs"), [
    ({"event_name": "schedule"}, True),
    ({"event_name": "workflow_dispatch"}, True),
    (AFTER_RUN, True),
    (AFTER_FAILED_RUN, False),
])
def test_odds_refresh_on_schedule_and_after_each_good_match_ingest(github, runs):
    assert _holds(ODDS["jobs"]["odds"].get("if"), github) is runs


@pytest.mark.parametrize(("github", "runs"), [
    (DAILY, True),
    (MANUAL, True),
    (AFTER_RUN, True),
    (AFTER_FAILED_RUN, False),
    (MANUAL_ELO_ONLY, False),
])
def test_forecasts_are_saved_daily_and_after_each_good_odds_update(github, runs):
    assert _holds(JOB["if"], github) is runs
    assert _holds(_step("app.ingest.predictions").get("if"), github)


@pytest.mark.parametrize(("github", "runs"), [(DAILY, True), (MANUAL, True), (AFTER_RUN, False)])
def test_odds_updates_leave_prop_snapshots_to_their_own_schedule(github, runs):
    assert _holds(_step("app.ingest.prop_snapshots").get("if"), github) is runs
