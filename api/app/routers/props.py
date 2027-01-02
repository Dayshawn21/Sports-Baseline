import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tennis_prop_reasons import REASONS_VERSION
from app.db.pool import get_db
from app.repositories.props import get_prizepicks_prop, get_today_props
from app.schemas.props import (
    EvidenceItemSchema,
    PropEvidenceSchema,
    PropReasonSchema,
    PropsAuditResponse,
    PropsResponse,
    RecentSummarySchema,
    RecentValueSchema,
    TennisPropBoardResponse,
    TennisPropReasonsResponse,
)
from app.services.tennis.prop_board_cache import cached_dk_json, cached_prizepicks_json, cached_prop_board_json
from app.services.tennis.prop_enrichment import audit_summary, enrich_props
from app.services.tennis.prop_reasons import PropReasonsResult, build_prop_reasons, shown_projection

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/prizepicks/audit", response_model=PropsAuditResponse)
async def get_prizepicks_props_audit(db: AsyncSession = Depends(get_db)):
    try:
        props = await get_today_props(db, source="prizepicks")
        enriched = await enrich_props(db, props, now=datetime.now(UTC))
        return PropsAuditResponse(
            source="prizepicks",
            count=len(enriched),
            props=enriched,
            summary=audit_summary(enriched),
        )
    except Exception as e:
        logger.exception("PrizePicks audit failed")
        raise HTTPException(status_code=500, detail="The PrizePicks audit is temporarily unavailable.") from e


@router.get("/board", response_model=TennisPropBoardResponse)
async def get_prop_board(db: AsyncSession = Depends(get_db)) -> Response:
    body = await cached_prop_board_json(db, datetime.now(UTC))
    if body is None:
        raise HTTPException(status_code=503, detail="The tennis prop board is temporarily unavailable.")
    return Response(content=body, media_type="application/json")


@router.get("/prizepicks", response_model=PropsResponse)
async def get_prizepicks_props(db: AsyncSession = Depends(get_db)) -> Response:
    body = await cached_prizepicks_json(db, datetime.now(UTC))
    if body is None:
        raise HTTPException(status_code=500, detail="PrizePicks props are temporarily unavailable.")
    return Response(content=body, media_type="application/json")


def _evidence_schema(result: PropReasonsResult) -> PropEvidenceSchema:
    line, evidence = result.line, result.evidence
    return PropEvidenceSchema(
        source=line.source,
        line_seen_at=line.fetched_at,
        calculated_at=result.calculated_at,
        match_started=result.match_started,
        projection=shown_projection(line),
        status=line.projection_status,
        matches=line.matches_count,
        stats_surface=result.stats_surface,
        stats_computed_at=line.stats_computed_at,
        length_source=evidence.length_source,
        match_length=round(evidence.match_length, 1) if evidence.match_length is not None else None,
        formula=evidence.formula,
        inputs=[EvidenceItemSchema.model_validate(item) for item in evidence.inputs],
        notes=[PropReasonSchema.model_validate(note) for note in evidence.notes],
    )


@router.get("/prizepicks/{prop_id:int}/reasons", response_model=TennisPropReasonsResponse)
async def get_prizepicks_prop_reasons(prop_id: int, db: AsyncSession = Depends(get_db)) -> TennisPropReasonsResponse:
    prop = await get_prizepicks_prop(db, prop_id)
    if prop is None:
        raise HTTPException(status_code=404, detail="PrizePicks line not found")
    if prop.line is None:
        raise HTTPException(status_code=422, detail="This line has no number to compare against")
    result = await build_prop_reasons(db, prop, datetime.now(UTC))
    reasons = result.reasons
    return TennisPropReasonsResponse(
        prop_id=prop.id,
        player_id=prop.player_id,
        stat_type=prop.stat_type,
        line=float(prop.line),
        version=REASONS_VERSION,
        recent=[RecentValueSchema.model_validate(v) for v in result.chart],
        summary=RecentSummarySchema.model_validate(reasons.summary) if reasons.summary else None,
        over=[PropReasonSchema.model_validate(r) for r in reasons.over],
        under=[PropReasonSchema.model_validate(r) for r in reasons.under],
        caveats=[PropReasonSchema.model_validate(r) for r in reasons.caveats],
        evidence=_evidence_schema(result),
    )


@router.get("/dk", response_model=PropsResponse)
async def get_dk_props(db: AsyncSession = Depends(get_db)) -> Response:
    body = await cached_dk_json(db, datetime.now(UTC))
    if body is None:
        raise HTTPException(status_code=503, detail="DraftKings props are temporarily unavailable.")
    return Response(content=body, media_type="application/json")
