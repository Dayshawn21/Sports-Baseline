"""One stored NHL date of line-only offerings, built from the same rows and ordering as each game's props endpoint."""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nhl_projection import served_over_probability_version
from app.core.prop_ranking_rule import Slice
from app.core.slate_dates import adjacent_dates, slate_date
from app.repositories import nhl
from app.schemas.nhl import NhlPropBoardGameSchema, NhlPropBoardResponse
from app.core.nhl_projection_backtest import NhlHistoryRow
from app.schemas.nhl_context import NhlGameContextSchema
from app.services.nhl.line_only_props import line_only_props
from app.services.nhl.prop_adoption import NOTHING_ADOPTED, game_picks, load_adopted
from app.services.nhl.projections import ProjectionInputs, load_projection_inputs


def prop_board_response(
    date: dt.date,
    previous_date: dt.date | None,
    next_date: dt.date | None,
    games: Sequence[Mapping[str, object]],
    lines_by_game: Mapping[int, Sequence[Mapping[str, object]]],
    history: Mapping[int, Sequence[NhlHistoryRow]],
    contexts: Mapping[int, NhlGameContextSchema],
    *,
    adopted: frozenset[Slice],
    newest_pull: dt.datetime | None,
    now: dt.datetime,
) -> NhlPropBoardResponse:
    inputs = {
        int(str(game["game_id"])): ProjectionInputs(history, contexts.get(int(str(game["game_id"])))) for game in games
    }
    served = {
        int(str(game["game_id"])): line_only_props(
            game, lines_by_game.get(int(str(game["game_id"])), []),
            inputs[int(str(game["game_id"]))],
        )
        for game in games
    }
    return NhlPropBoardResponse(
        over_probability_version=served_over_probability_version(), date=date, previous_date=previous_date, next_date=next_date,
        games=[
            NhlPropBoardGameSchema(
                game_id=int(str(game["game_id"])), away_team=str(game["away_team"]), home_team=str(game["home_team"]),
                start_utc=cast(dt.datetime | None, game["start_utc"]), status=str(game["status"]),
                lines=served[int(str(game["game_id"]))].lines, projections=served[int(str(game["game_id"]))].projections,
                adopted_picks=game_picks(
                    game, lines_by_game.get(int(str(game["game_id"])), []), inputs[int(str(game["game_id"]))], adopted,
                    newest_pull, now,
                ),
            )
            for game in games
        ],
    )


async def build_prop_board(
    db: AsyncSession, requested: dt.date | None, today: dt.date, *, as_of: dt.datetime | None = None,
) -> NhlPropBoardResponse:
    dates = await nhl.get_game_dates(db)
    selected = slate_date(requested, today, dates)
    previous_date, next_date = adjacent_dates(selected, dates)
    games = await nhl.get_games_on(db, selected)
    clock = as_of if as_of is not None else dt.datetime.now(dt.timezone.utc)
    # Before the context read: once that fails, nothing else can query in this transaction.
    adopted = await load_adopted(db, int(str(games[0]["season"]))) if games else NOTHING_ADOPTED
    # Before the lines: a pull stored between the two reads must not make every line look withdrawn.
    newest_pull = await nhl.get_newest_prop_pull(db) if adopted else None
    lines = await nhl.get_date_line_only_lines(db, selected) if games else {}
    history, contexts = await load_projection_inputs(db, games, lines, clock)
    return prop_board_response(
        selected, previous_date, next_date, games, lines, history, contexts,
        adopted=adopted, newest_pull=newest_pull, now=clock,
    )
