"""The tennis model page's three reports, precomputed daily.

Each live build grades every settled match or line: 1.8, 3.0 and 6.9 s on the
hosted API whenever the 15-minute cache had expired (2026-12-22). The
`tennis_model_snapshot` CLI stores the responses and the API serves those
copies. A missing, outdated or unreadable copy falls back to the live build,
as the page always worked before, so it never waits on the job to exist.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.track_record import TIER_RULE_VERSION
from app.repositories import report_snapshots
from app.schemas.tennis import ModelPredictionsResponse, ModelPrizePicksLinesResponse, ModelPropTiersResponse
from app.services.tennis import track_record
from app.services.tennis.track_record import DEFAULT_MODEL_VERSION

logger = logging.getLogger(__name__)

# The version is in the name, so a new one never serves its predecessor's grading.
PREDICTIONS_REPORT = f"tennis_model_predictions:{DEFAULT_MODEL_VERSION}"
LINES_REPORT = "tennis_model_prizepicks_lines"
TIERS_REPORT = f"tennis_model_prop_tiers:{TIER_RULE_VERSION}"
# These reports cover every season; `report_snapshots` needs one.
ALL_SEASONS = 0
# The job is daily; past two missed runs a slow page beats an old one.
MAX_AGE = timedelta(days=2)

Report = TypeVar("Report", bound=BaseModel)


async def _stored(db: AsyncSession, report: str, schema: type[Report], now: datetime) -> Report | None:
    snapshot = await report_snapshots.get_snapshot(db, report, ALL_SEASONS)
    if snapshot is None or now - snapshot.computed_at > MAX_AGE:
        return None
    try:
        return schema.model_validate(snapshot.payload)
    except ValidationError:
        logger.warning("Stored %s does not match its response model; building live", report)
        return None


async def build_predictions(db: AsyncSession, model_version: str) -> ModelPredictionsResponse | None:
    grading = await track_record.get_prediction_grading(db, model_version)
    return None if grading is None else ModelPredictionsResponse.model_validate(grading)


async def build_lines(db: AsyncSession) -> ModelPrizePicksLinesResponse | None:
    settlement = await track_record.get_line_settlement(db)
    return None if settlement is None else ModelPrizePicksLinesResponse.model_validate(settlement)


async def build_tiers(db: AsyncSession) -> ModelPropTiersResponse | None:
    grading = await track_record.get_tier_grading(db)
    return None if grading is None else ModelPropTiersResponse.model_validate(grading)


async def get_predictions(db: AsyncSession, model_version: str) -> ModelPredictionsResponse | None:
    """Only the served version is stored; an older one picked on the page is graded live."""
    if model_version == DEFAULT_MODEL_VERSION:
        stored = await _stored(db, PREDICTIONS_REPORT, ModelPredictionsResponse, datetime.now(UTC))
        # After a version switch the copy still describes the old one until the daily job runs.
        if stored is not None and stored.model_version == model_version:
            return stored
    return await build_predictions(db, model_version)


async def get_lines(db: AsyncSession) -> ModelPrizePicksLinesResponse | None:
    return await _stored(db, LINES_REPORT, ModelPrizePicksLinesResponse, datetime.now(UTC)) or await build_lines(db)


async def get_tiers(db: AsyncSession) -> ModelPropTiersResponse | None:
    return await _stored(db, TIERS_REPORT, ModelPropTiersResponse, datetime.now(UTC)) or await build_tiers(db)
