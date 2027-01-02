from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.tennis_prop_evidence import EvidenceItem, EvidenceNote, PropEvidence
from app.core.tennis_prop_reasons import PropReasons, Reason, RecentSummary, RecentValue
from app.db.pool import get_db
from app.repositories.props import Prop
from app.routers import props as props_router
from app.schemas.props import PropLine
from app.services.tennis.prop_reasons import PropReasonsResult

FETCHED = datetime(2026, 11, 10, 12, tzinfo=UTC)
COMPUTED = datetime(2026, 11, 10, 9, tzinfo=UTC)


def stored(line: Decimal | None = Decimal("7.5")) -> Prop:
    return Prop(
        id=7, player_id=812, player_name="A. Player", match_id=55, source="prizepicks",
        stat_type="Aces", line=line, odds_type="standard", fetched_at=FETCHED, start_time=FETCHED,
    )


EXPLAINED = PropEvidence(
    "book", 23.5, "11.2% × 68.0 × 1.04 × 1.00 = about 7.9",
    (EvidenceItem("ace_rate", "Ace rate", "11.2% of serve points", "summary", 0.112),),
    (EvidenceNote("no_opponent_stats", "The opponent has no stored stats, so defaults were used for them."),),
)
NOTHING = PropEvidence(None, None, None, (), ())


def client(
    monkeypatch, prop: Prop | None, evidence: PropEvidence = EXPLAINED, status: str = "ok",
) -> TestClient:
    async def lookup(_db, _prop_id):
        return prop

    async def build(_db, asked, now):
        chart = [RecentValue(date(2026, 10, d), "B. Rival", "Hard", 3, v) for d, v in ((20, 6), (27, 9))]
        reasons = PropReasons(
            over=(Reason("hit_rate", "Cleared the line in 8 of 10 recent matches"),),
            under=(),
            caveats=(Reason("stale_stats", "Rolling stats are out of date"),),
            summary=RecentSummary(10, 8, 2, 0, 9.6, 9.0),
        )
        line = PropLine(
            id=asked.id, player_id=asked.player_id, match_id=asked.match_id, source=asked.source,
            stat_type=asked.stat_type, odds_type=asked.odds_type, fetched_at=asked.fetched_at,
            start_time=asked.start_time, stat_avg=7.92, matches_count=23, stats_computed_at=COMPUTED,
            projection_status=status,
        )
        return PropReasonsResult(reasons, chart, line, evidence, "Hard", now, match_started=True)

    monkeypatch.setattr(props_router, "get_prizepicks_prop", lookup)
    monkeypatch.setattr(props_router, "build_prop_reasons", build)
    app = FastAPI()
    app.include_router(props_router.router, prefix="/tennis/props")
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app)


def test_an_unknown_or_non_prizepicks_id_is_404(monkeypatch):
    response = client(monkeypatch, None).get("/tennis/props/prizepicks/7/reasons")
    assert response.status_code == 404


def test_a_line_without_a_number_is_422(monkeypatch):
    response = client(monkeypatch, stored(line=None)).get("/tennis/props/prizepicks/7/reasons")
    assert response.status_code == 422


def test_reasons_come_back_camel_cased_with_the_chart_in_order(monkeypatch):
    body = client(monkeypatch, stored()).get("/tennis/props/prizepicks/7/reasons").json()
    assert (body["propId"], body["playerId"], body["statType"], body["line"]) == (7, 812, "Aces", 7.5)
    assert body["version"] == "reasons-v1"
    assert [(v["matchDate"], v["value"], v["bestOf"]) for v in body["recent"]] == [("2026-10-20", 6, 3), ("2026-10-27", 9, 3)]
    assert body["summary"] == {"matches": 10, "over": 8, "under": 2, "push": 0, "average": 9.6, "median": 9.0}
    assert body["over"] == [{"key": "hit_rate", "text": "Cleared the line in 8 of 10 recent matches"}]
    assert (body["under"], body["caveats"][0]["key"]) == ([], "stale_stats")


def test_a_non_numeric_id_does_not_reach_the_route(monkeypatch):
    assert client(monkeypatch, stored()).get("/tennis/props/prizepicks/audit/reasons").status_code == 404


def test_the_evidence_comes_back_with_the_rows_numbers_and_no_raw_values(monkeypatch):
    evidence = client(monkeypatch, stored()).get("/tennis/props/prizepicks/7/reasons").json()["evidence"]
    assert datetime.fromisoformat(evidence.pop("calculatedAt")).tzinfo is not None
    assert evidence == {
        "source": "prizepicks", "lineSeenAt": "2026-11-10T12:00:00Z", "projection": 7.92, "status": "ok",
        "matchStarted": True, "matches": 23, "statsSurface": "Hard", "statsComputedAt": "2026-11-10T09:00:00Z",
        "lengthSource": "book", "matchLength": 23.5, "formula": "11.2% × 68.0 × 1.04 × 1.00 = about 7.9",
        "inputs": [{"key": "ace_rate", "label": "Ace rate", "text": "11.2% of serve points", "group": "summary"}],
        "notes": [{"key": "no_opponent_stats",
                   "text": "The opponent has no stored stats, so defaults were used for them."}],
    }


def test_a_line_without_a_projection_says_why_and_lists_no_inputs(monkeypatch):
    evidence = client(monkeypatch, stored(), NOTHING, "missing_stats").get(
        "/tennis/props/prizepicks/7/reasons").json()["evidence"]
    assert (evidence["projection"], evidence["status"]) == (None, "missing_stats")
    assert (evidence["inputs"], evidence["formula"], evidence["matchLength"]) == ([], None, None)
