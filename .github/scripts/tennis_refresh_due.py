"""Whether the tennis chain is due, from when matches were last ingested.

Standard library only, so the check needs no install step.
"""
from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta, timezone
from typing import TypedDict

INTERVAL = timedelta(hours=4)
INGEST_JOB = "livetennisapi Match Ingest"


class Run(TypedDict):
    status: str
    conclusion: str | None
    updated_at: str


class Job(TypedDict):
    name: str
    conclusion: str | None
    completed_at: str


def is_due(ingest_runs: Sequence[Run], refresh_jobs: Sequence[Job], now: datetime) -> bool:
    """True when no ingest is running and the last good one finished INTERVAL ago or more.

    The ingest runs on its own and inside the chain. A chain run that was not due
    still ends in success, so only its ingest job counts.
    """
    if any(run["status"] != "completed" for run in ingest_runs):
        return False
    finished = [run["updated_at"] for run in ingest_runs if run["conclusion"] == "success"]
    finished += [
        job["completed_at"] for job in refresh_jobs
        if job["name"].endswith(INGEST_JOB) and job["conclusion"] == "success"
    ]
    return all(now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) >= INTERVAL for stamp in finished)


def _get(path: str) -> dict:
    repository = os.environ["GITHUB_REPOSITORY"]
    result = subprocess.run(
        ["gh", "api", f"repos/{repository}/actions/{path}"], check=True, stdout=subprocess.PIPE, text=True,
    )
    return json.loads(result.stdout)


def _refresh_jobs(now: datetime) -> Iterator[Job]:
    # An hour more than the interval, for a run that started before the window.
    since = (now - INTERVAL - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    runs = _get(f"workflows/tennis-refresh.yml/runs?per_page=100&created=%3E%3D{since}")["workflow_runs"]
    for run in runs:
        yield from _get(f"runs/{run['id']}/jobs?per_page=100")["jobs"]


def main() -> None:
    now = datetime.now(timezone.utc)
    ingest_runs = _get("workflows/tennis-ingest.yml/runs?per_page=10")["workflow_runs"]
    due = is_due(ingest_runs, list(_refresh_jobs(now)), now)
    print(f"Tennis chain due: {due}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"due={str(due).lower()}\n")


if __name__ == "__main__":
    main()
