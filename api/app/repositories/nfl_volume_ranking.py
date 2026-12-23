"""Read frozen `nfl-volume-v1` receptions rows and coverage without changing v4's grading inputs (49d).

Receptions is also a v4 market, so every predicate that picks the newest frozen
row is applied to the volume identity first; another model's row can neither
displace nor cover a volume row here, and (since 49c) a volume row cannot do
either to v4's.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nfl_line_grading import GradeableLine, settle_line
from app.core.nfl_volume_anchor import ANCHOR_MARKET, NFL_VOLUME_ANCHOR_VERSION
from app.core.nfl_volume_projection import NFL_VOLUME_MODEL_VERSION
from app.core.prop_ranking_check import FrozenLine
from app.repositories.nfl_side_model_ranking import side_model_coverage_sql, side_model_frozen_sql
from app.repositories.nfl_volume_serving import VOLUME_SERVING_ODDS_TYPES

Q_VOL_UNAVAILABLE = "q_vol_unavailable"
PROBABILITY_UNAVAILABLE = "probability_unavailable"


@dataclass(frozen=True)
class VolumeFrozenLine:
    """A frozen row settled on receptions, with the raw projection chance the log-loss clause compares to."""

    frozen: FrozenLine
    q_vol: float | None


_MARKET_FILTER = "l.market = :market"
_ODDS_TYPE_FILTER = "l.odds_type = ANY(CAST(:odds_types AS text[]))"
_IDENTITY_FILTER = "p.model_version = :model_version AND p.over_probability_version = :over_probability_version"

_FROZEN_SQL = side_model_frozen_sql(
    market_filter=_MARKET_FILTER, odds_type_filter=_ODDS_TYPE_FILTER, identity_filter=_IDENTITY_FILTER,
    prediction_columns=(
        "p.p_over, p.p_under, p.model_version, p.over_probability_version, p.feature_snapshot ->> 'q_vol' AS q_vol"
    ),
    stat_column="receptions",
)
_COVERAGE_SQL = side_model_coverage_sql(
    market_filter=_MARKET_FILTER, odds_type_filter=_ODDS_TYPE_FILTER, identity_filter=_IDENTITY_FILTER,
)

_PARAMS = {
    "market": ANCHOR_MARKET, "model_version": NFL_VOLUME_MODEL_VERSION,
    "over_probability_version": NFL_VOLUME_ANCHOR_VERSION, "odds_types": list(VOLUME_SERVING_ODDS_TYPES),
}


def _number(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if isfinite(number) else None


def _valid_probability(value: float | None) -> bool:
    return value is not None and 0.0 <= value <= 1.0


def _outcome(row: RowMapping, q_vol: float | None, p_over: float | None, p_under: float | None) -> str:
    if q_vol is None or not 0.0 < q_vol < 1.0:
        return Q_VOL_UNAVAILABLE
    if not (_valid_probability(p_over) and _valid_probability(p_under)) or (p_over or 0.0) + (p_under or 0.0) <= 0.0:
        return PROBABILITY_UNAVAILABLE
    stat = _number(row["receptions"])
    if row["receptions"] is not None and (stat is None or stat < 0):
        return "stat_unavailable"
    line = _number(row["line"])
    if line is None or line < 0:
        return "invalid_line"
    return settle_line(GradeableLine(
        line_id=row["id"], season=row["season"], week=row["week"], game_id=row["game_id"],
        player_id=row["player_id"], market=row["market"], segment=row["segment"], odds_type=row["odds_type"],
        line=line, fetched_at=row["fetched_at"], stat_value=stat, offense_snaps=row["offense_snaps"],
        game_has_stats=bool(row["game_has_stats"]),
    )).outcome


def _volume_line(row: RowMapping) -> VolumeFrozenLine:
    q_vol, p_over, p_under = _number(row["q_vol"]), _number(row["p_over"]), _number(row["p_under"])
    return VolumeFrozenLine(
        frozen=FrozenLine(
            line_id=row["id"], period=row["week"], player_id=row["player_id"], game_id=row["game_id"],
            market=row["market"], odds_type=row["odds_type"], outcome=_outcome(row, q_vol, p_over, p_under),
            p_over=p_over, p_under=p_under, model_version=row["model_version"],
            over_probability_version=row["over_probability_version"],
        ),
        q_vol=q_vol,
    )


async def get_frozen_volume_lines(db: AsyncSession, season: int) -> list[VolumeFrozenLine]:
    """Each prop's latest volume-identity pre-kickoff frozen line, settled on receptions."""
    rows = await db.execute(text(_FROZEN_SQL), {"season": season, **_PARAMS})
    return [_volume_line(row) for row in rows.mappings()]


async def get_frozen_gradeable_lines(db: AsyncSession, season: int) -> list[FrozenLine]:
    return [item.frozen for item in await get_frozen_volume_lines(db, season)]


async def get_frozen_coverage(db: AsyncSession, season: int) -> dict[int, tuple[int, int]]:
    """Eligible full-game standard, goblin and demon props and those frozen under the volume model and its probability version."""
    rows = await db.execute(text(_COVERAGE_SQL), {"season": season, **_PARAMS})
    return {row["week"]: (int(row["lines"]), int(row["frozen"])) for row in rows.mappings()}
