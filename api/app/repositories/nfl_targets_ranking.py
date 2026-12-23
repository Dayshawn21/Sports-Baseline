"""Read frozen Rec Targets and coverage without changing v4's grading inputs."""
from __future__ import annotations

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nfl_targets_grading import TargetsSettlementInput, settle_targets
from app.core.nfl_targets_projection import NFL_TARGETS_MODEL_VERSION
from app.core.prop_ranking_check import FrozenLine
from app.repositories.nfl_side_model_ranking import side_model_coverage_sql, side_model_frozen_sql


_MARKET_FILTER = "l.market = 'receiving_targets'"
_ODDS_TYPE_FILTER = "l.odds_type = 'standard'"
_IDENTITY_FILTER = "p.model_version = :model_version AND p.over_probability_version IS NULL"

_FROZEN_SQL = side_model_frozen_sql(
    market_filter=_MARKET_FILTER, odds_type_filter=_ODDS_TYPE_FILTER, identity_filter=_IDENTITY_FILTER,
    prediction_columns="p.p_over, p.p_under, p.model_version, p.over_probability_version", stat_column="targets",
)
_COVERAGE_SQL = side_model_coverage_sql(
    market_filter=_MARKET_FILTER, odds_type_filter=_ODDS_TYPE_FILTER, identity_filter=_IDENTITY_FILTER,
)


def _frozen_line(row: RowMapping) -> FrozenLine:
    settled = settle_targets(TargetsSettlementInput(
        line=float(row["line"]) if row["line"] is not None else None,
        targets=float(row["targets"]) if row["targets"] is not None else None,
        player_has_stats=bool(row["player_has_stats"]), offense_snaps=row["offense_snaps"],
        game_has_stats=bool(row["game_has_stats"]),
    ))
    return FrozenLine(
        line_id=row["id"], period=row["week"], player_id=row["player_id"], game_id=row["game_id"],
        market=row["market"], odds_type=row["odds_type"], outcome=settled.outcome,
        p_over=row["p_over"], p_under=row["p_under"], model_version=row["model_version"],
        over_probability_version=row["over_probability_version"],
    )


async def get_frozen_gradeable_lines(db: AsyncSession, season: int) -> list[FrozenLine]:
    """Each prop's latest targets-version pre-kickoff frozen line, settled on targets."""
    rows = await db.execute(text(_FROZEN_SQL), {"season": season, "model_version": NFL_TARGETS_MODEL_VERSION})
    return [_frozen_line(row) for row in rows.mappings()]


async def get_frozen_coverage(db: AsyncSession, season: int) -> dict[int, tuple[int, int]]:
    """Eligible full-game standard props and those frozen under the targets/null-version identity."""
    rows = await db.execute(text(_COVERAGE_SQL), {"season": season, "model_version": NFL_TARGETS_MODEL_VERSION})
    return {row["week"]: (int(row["lines"]), int(row["frozen"])) for row in rows.mappings()}
