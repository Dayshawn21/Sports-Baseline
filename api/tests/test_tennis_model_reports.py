"""The precomputed tennis model page: a current stored copy is served as built,
and a missing, outdated or unreadable one falls back to the live build."""
import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from app.ingest import tennis_model_snapshot
from app.repositories import report_snapshots
from app.repositories.report_snapshots import StoredSnapshot
from app.schemas.tennis import ModelPredictionsResponse, ModelPrizePicksLinesResponse, ModelPropTiersResponse
from app.services.tennis import model_reports, track_record
from tests.helpers.track_record_service import AS_OF, GRADED_AT, _line, _row, _snap

RESPONSES = {
    "predictions": ModelPredictionsResponse.model_validate(
        track_record.build_prediction_grading([_row(1, close=0.62), _row(2, tour="WTA")], model_reports.DEFAULT_MODEL_VERSION, GRADED_AT)),
    "lines": ModelPrizePicksLinesResponse.model_validate(
        track_record.build_line_settlement([_line(1, 18.5), _line(2, 25.5, "goblin")], {}, GRADED_AT)),
    "tiers": ModelPropTiersResponse.model_validate(
        track_record.build_tier_grading([_snap(1)], {}, AS_OF, GRADED_AT)),
}
GETTERS = {
    "predictions": lambda: model_reports.get_predictions(None, model_reports.DEFAULT_MODEL_VERSION),
    "lines": lambda: model_reports.get_lines(None),
    "tiers": lambda: model_reports.get_tiers(None),
}
REPORTS = {
    "predictions": model_reports.PREDICTIONS_REPORT, "lines": model_reports.LINES_REPORT, "tiers": model_reports.TIERS_REPORT,
}
KINDS = sorted(REPORTS)


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Which reports were built live; each returns its response."""
    built: list[str] = []

    def builder(kind: str):
        async def build(*_args):
            built.append(kind)
            return RESPONSES[kind]
        return build

    for kind in KINDS:
        monkeypatch.setattr(model_reports, f"build_{kind}", builder(kind))
    return built


def _store(monkeypatch: pytest.MonkeyPatch, payload: dict[str, object], age: timedelta) -> list[tuple[str, int]]:
    reads: list[tuple[str, int]] = []

    async def get(_db, report, season):
        reads.append((report, season))
        return StoredSnapshot(payload, datetime.now(UTC) - age)

    monkeypatch.setattr(report_snapshots, "get_snapshot", get)
    return reads


@pytest.mark.parametrize("kind", KINDS)
def test_a_current_copy_is_served_as_built(monkeypatch, live, kind):
    payload = json.loads(json.dumps(RESPONSES[kind].model_dump(mode="json")))
    reads = _store(monkeypatch, payload, timedelta(hours=30))

    assert asyncio.run(GETTERS[kind]()) == RESPONSES[kind]
    assert reads == [(REPORTS[kind], model_reports.ALL_SEASONS)]
    assert live == []


@pytest.mark.parametrize("kind", KINDS)
def test_an_outdated_copy_is_built_live(monkeypatch, live, kind):
    _store(monkeypatch, RESPONSES[kind].model_dump(mode="json"), model_reports.MAX_AGE + timedelta(minutes=1))

    assert asyncio.run(GETTERS[kind]()) == RESPONSES[kind]
    assert live == [kind]


@pytest.mark.parametrize("kind", KINDS)
def test_an_unreadable_copy_is_built_live(monkeypatch, live, kind):
    _store(monkeypatch, {"graded_at": "2026-12-22T11:00:00Z"}, timedelta(hours=1))

    assert asyncio.run(GETTERS[kind]()) == RESPONSES[kind]
    assert live == [kind]


def test_an_older_model_version_never_reads_the_stored_copy(monkeypatch, live):
    reads = _store(monkeypatch, RESPONSES["predictions"].model_dump(mode="json"), timedelta(hours=1))

    asyncio.run(model_reports.get_predictions(None, "ensemble-v1+lgbm-v5"))

    assert (reads, live) == ([], ["predictions"])


class FakeSession:
    async def __aenter__(self) -> "FakeSession":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def commit(self) -> None:
        return None


class FakeEngine:
    async def dispose(self) -> None:
        return None


@pytest.fixture
def writes(monkeypatch: pytest.MonkeyPatch, live) -> list[str]:
    from app.db import pool

    stored: list[str] = []

    async def upsert(_db, report, _season, _payload, _computed_at):
        stored.append(report)

    monkeypatch.setattr(pool, "SessionLocal", FakeSession)
    monkeypatch.setattr(pool, "engine", FakeEngine())
    monkeypatch.setattr(report_snapshots, "upsert_snapshot", upsert)
    return stored


def test_the_job_stores_every_report(writes):
    assert asyncio.run(tennis_model_snapshot._main(dry_run=False)) == 0
    assert sorted(writes) == sorted(REPORTS.values())


def test_a_dry_run_stores_nothing(writes):
    assert asyncio.run(tennis_model_snapshot._main(dry_run=True)) == 0
    assert writes == []


def test_a_failed_report_keeps_its_copy_and_fails_the_job(monkeypatch, writes):
    async def failed(*_args):
        return None

    monkeypatch.setattr(model_reports, "build_lines", failed)

    assert asyncio.run(tennis_model_snapshot._main(dry_run=False)) == 1
    assert sorted(writes) == sorted([REPORTS["predictions"], REPORTS["tiers"]])
