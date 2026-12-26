"""Mark live NHL PrizePicks lines as picks only in the slices the forward check adopted (56e).

The daily `nhl_ranking_snapshot` already stores the check, so this reads that
one row. Anything it cannot trust serves as "nothing adopted": the board stays
gray, never 503s.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
from collections.abc import Mapping, Sequence
from typing import cast

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import nhl_over_probability_fit as fit
from app.core.nhl_projection_backtest import NHL_PROJECTION_REFERENCE_VERSION
from app.core.nhl_prop_adoption import NhlLiveLine, adopted_picks
from app.core.prop_ranking_rule import BREAK_EVEN_BY_ODDS_TYPE, MIN_PERIODS, MIN_PICK_MARGIN, MIN_PICKS, Slice
from app.nhl.markets import NhlLineOnlyMarket
from app.repositories import report_snapshots
from app.schemas.nhl import (
    NhlAdoptedPickSchema, NhlModelRankingResponse, NhlPropBoardResponse, NhlValidatedPickSchema,
    NhlValidatedPropsResponse,
)
from app.schemas.prop_ranking import PropRankingRuleSchema
from app.services.nhl.projections import ProjectionInputs, core_projection, line_team
from app.services.nhl.ranking_snapshot import RANKING_REPORT

logger = logging.getLogger(__name__)

NOTHING_ADOPTED: frozenset[Slice] = frozenset()
# A backstop for pulls that stop arriving. Pulls pause about 19 hours overnight, so
# a much shorter limit would gray correct picks every afternoon.
MAX_PULL_AGE = dt.timedelta(hours=24)
_RULE = PropRankingRuleSchema(min_picks=MIN_PICKS, min_weeks=MIN_PERIODS, min_pick_margin=MIN_PICK_MARGIN)


def _trusted(check: NhlModelRankingResponse, season: int) -> bool:
    """A verdict covers only the season, versions, rule and payouts it was reached under."""
    return (
        check.season == season and check.rule == _RULE
        and check.model_version == NHL_PROJECTION_REFERENCE_VERSION
        and check.over_probability_version == fit.OVER_PROBABILITY_VERSION
        and all(
            math.isclose(row.break_even, BREAK_EVEN_BY_ODDS_TYPE[row.odds_type])
            for row in check.slices if row.verdict == "adopt"
        )
    )


async def load_adopted(db: AsyncSession, season: int) -> frozenset[Slice]:
    """The slices the stored check adopted for `season`, or none; never grades live."""
    snapshot = await report_snapshots.get_snapshot(db, RANKING_REPORT, season)
    if snapshot is None:
        logger.warning("No %s row for %s: every NHL prop line stays gray", RANKING_REPORT, season)
        return NOTHING_ADOPTED
    try:
        check = NhlModelRankingResponse.model_validate(snapshot.payload)
    except ValidationError:
        logger.warning("Malformed %s row for %s: every NHL prop line stays gray", RANKING_REPORT, season)
        return NOTHING_ADOPTED
    if not _trusted(check, season):
        logger.warning("%s row for %s has another season, version, rule or payout: every NHL prop line stays gray",
                       RANKING_REPORT, season)
        return NOTHING_ADOPTED
    return frozenset((row.odds_type, row.side) for row in check.slices if row.verdict == "adopt")


async def load_game_adopted(db: AsyncSession, game: Mapping[str, object], now: dt.datetime) -> frozenset[Slice]:
    """`load_adopted` for one game's page, skipped when the game can no longer have a pick."""
    start = cast("dt.datetime | None", game["start_utc"])
    return NOTHING_ADOPTED if start is None or start <= now else await load_adopted(db, int(str(game["season"])))


def _live_line(
    game: Mapping[str, object], row: Mapping[str, object], inputs: ProjectionInputs, newest_pull: dt.datetime,
) -> NhlLiveLine:
    market, player_id = NhlLineOnlyMarket(str(row["market"])), int(str(row["player_id"]))
    # Read again at full precision: the served line carries a rounded P(over).
    projection = core_projection(
        market, player_id, float(str(row["line"])), cast("str | None", row["position"]), line_team(game, row), inputs,
    )
    return NhlLiveLine(
        line_id=int(str(row["line_id"])), game_id=int(str(game["game_id"])), game_type=str(game["game_type"]),
        week=cast("int | None", game["week"]), status=str(game["status"]),
        start_utc=cast("dt.datetime | None", game["start_utc"]), player_id=player_id, market=market.value,
        odds_type=cast("str | None", row["odds_type"]), line=float(str(row["line"])),
        p_over=projection.p_over, p_under=projection.p_under,
        model_version=projection.model_version, over_probability_version=projection.over_probability_version,
        offered=cast(dt.datetime, row["fetched_at"]) >= newest_pull,
    )


def game_picks(
    game: Mapping[str, object], rows: Sequence[Mapping[str, object]], inputs: ProjectionInputs,
    adopted: frozenset[Slice], newest_pull: dt.datetime | None, now: dt.datetime,
) -> list[NhlAdoptedPickSchema]:
    """One game's picks, largest margin first."""
    # Every pull stores all the lines on offer, so a line, or a whole game, missing
    # from the newest one has been withdrawn.
    if not adopted or not rows or newest_pull is None or now - newest_pull >= MAX_PULL_AGE:
        return []
    payouts = {odds_type for odds_type, _ in adopted}
    by_id = {int(str(row["line_id"])): row for row in rows if row["odds_type"] in payouts}
    picks = adopted_picks([_live_line(game, row, inputs, newest_pull) for row in by_id.values()], adopted, now)
    return [
        NhlAdoptedPickSchema(
            provider_prop_id=str(by_id[line_id]["provider_prop_id"]), side=pick.side,
            probability=round(pick.probability, 4), break_even=round(pick.break_even, 4), margin=round(pick.margin, 4),
        )
        for line_id, pick in sorted(picks.items(), key=lambda item: (-item[1].margin, item[0]))
    ]


def validated_props(board: NhlPropBoardResponse) -> NhlValidatedPropsResponse:
    """The board's picks alone, largest margin first, for a page that does not need every line."""
    picks: list[NhlValidatedPickSchema] = []
    for game in board.games:
        lines = {line.provider_prop_id: line for line in game.lines}
        for pick in game.adopted_picks:
            line = lines[pick.provider_prop_id]
            picks.append(NhlValidatedPickSchema(
                **pick.model_dump(), game_id=game.game_id, away_team=game.away_team, home_team=game.home_team,
                start_utc=game.start_utc, player_id=line.player_id, player_name=line.player_name, market=line.market,
                odds_type=line.odds_type, line=line.line,
            ))
    return NhlValidatedPropsResponse(
        date=board.date, model_version=NHL_PROJECTION_REFERENCE_VERSION,
        over_probability_version=board.over_probability_version,
        picks=sorted(picks, key=lambda pick: (-pick.margin, pick.player_name, pick.provider_prop_id)),
    )
