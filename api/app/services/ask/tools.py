"""Ask Lineform tool executors (47a). Each calls the same service as the page it
cites, trims the response in `app.core.ask_results`, and returns a ToolResult.
Missing data is a `note` on the result, never an exception, so the model can
say what is not covered."""
from __future__ import annotations

import datetime as dt
import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from typing import assert_never
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import JsonValue, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ask_detail import (
    first_matching,
    nfl_lines,
    trim_clv_record,
    trim_nba_game,
    trim_nfl_game,
    trim_nfl_player,
    trim_nhl_game,
    trim_nhl_player,
    trim_ranking_record,
    trim_tennis_grading,
    trim_tennis_match,
    trim_tennis_player,
)
from app.core.ask_docs import MAX_DISTANCE, docs_result
from app.core.ask_find import Candidate, match_candidates
from app.core.ask_links import AskSport, board_path, game_path, model_path, player_path, slate_path
from app.core.ask_results import (
    SCORE_PENDING,
    SCORE_PENDING_NOTE,
    Row,
    nhl_status,
    trim_nba_gaps,
    trim_nba_slate,
    trim_nfl_slate,
    trim_nhl_picks,
    trim_nhl_slate,
    trim_tennis_picks,
    trim_tennis_slate,
)
from app.ml.registry import ModelRegistry
from app.repositories import doc_chunks as doc_chunks_repo
from app.repositories import nba as nba_repo
from app.repositories import nfl as nfl_repo
from app.repositories import nhl as nhl_repo
from app.core.nfl_odds import team_full_name
from app.core.nfl_targets_projection import NFL_TARGETS_MODEL_VERSION
from app.schemas.ask import (
    FindInput,
    GetGameDetailInput,
    GetModelTrackRecordInput,
    GetPlayerInput,
    GetSlateInput,
    GetTopPropsInput,
    SEARCH_TOOL,
    SearchDocsInput,
    TOOL_INPUTS,
    ToolResult,
    tool_definitions,
)
from app.schemas.nhl import NhlSlateResponse, NhlValidatedPropsResponse
from app.services.ask.embeddings import EmbeddingError, SearchLimitReached
from app.services.nba import track_record as nba_track_record
from app.services.nba.game_detail import build_game_detail as build_nba_game
from app.services.nba.props import build_props as build_nba_props
from app.services.nba.slate import build_slate as build_nba_slate
from app.services.nba.slate_gaps import build_slate_gaps
from app.services.nfl import track_record as nfl_track_record
from app.services.nfl.game_detail import build_game_detail as build_nfl_game
from app.services.nfl.game_notes import build_game_notes
from app.services.nfl.player_detail import build_player_detail as build_nfl_player
from app.services.nfl.slate_cache import cached_slate_json
from app.services.nhl import track_record as nhl_track_record
from app.services.nhl.game_detail import build_game_detail as build_nhl_game
from app.services.nhl.line_only_props import build_line_only_props as build_nhl_props
from app.services.nhl.player_props import build_player_props as build_nhl_player
from app.services.nhl.prop_board_cache import cached_validated_props_json
from app.services.nhl.ranking_snapshot import get_ranking_response as get_nhl_ranking
from app.services.nhl.slate import cached_slate as cached_nhl_slate
from app.services.tennis import track_record as tennis_track_record
from app.services.tennis.best_picks_response import PredictionsUnavailable, best_picks_for, slate_predictions
from app.services.tennis.match_detail import build_match_detail
from app.services.tennis.player_detail import build_player_detail as build_tennis_player
from app.services.tennis.player_detail import build_player_matches

EASTERN = ZoneInfo("America/New_York")

DocsEmbedder = Callable[[str], Awaitable[tuple[float, ...]]]

DOCS_UNAVAILABLE = "Lineform's docs search is not available here; answer from the other tools or say it is not covered."
DOCS_FAILED = "Lineform's docs search failed just now; tell the user the docs could not be checked."
DOCS_LIMIT = "This question has used all its docs searches; answer from the sections already found."


@dataclass(frozen=True)
class ToolContext:
    db: AsyncSession
    registry: ModelRegistry | None
    now: dt.datetime
    production: bool
    # The question's QueryEmbedder when Voyage is configured; None sends the
    # six-tool prompt, so search_docs is never offered (71c).
    docs: DocsEmbedder | None = None

    @property
    def eastern_today(self) -> dt.date:
        return self.now.astimezone(EASTERN).date()


def _result(
    tool: str, sport: str, url: str | None, ctx: ToolContext,
    data: JsonValue = None, note: str | None = None, truncated: bool = False,
) -> ToolResult:
    if truncated and note is None:
        note = "More rows exist than shown; narrow the request (a tour, market or date) to see others."
    return ToolResult(tool=tool, sport=sport, url=url, as_of=ctx.now, note=note, truncated=truncated, data=data)


def _notes(*parts: str | None) -> str | None:
    return " ".join(part for part in parts if part) or None


async def _nfl_slate(ctx: ToolContext, week: int | None) -> tuple[int, int, list[dict[str, object]]] | None:
    """(season, week, games) from the stored slate; production never builds one on request."""
    current = await nfl_repo.get_current_week(ctx.db, ctx.now)
    if current is None:
        return None
    season, current_week = current
    week = week or current_week
    return season, week, await _nfl_week_games(ctx, season, week)


async def _nfl_week_games(ctx: ToolContext, season: int, week: int) -> list[dict[str, object]]:
    body = await cached_slate_json(ctx.db, season, week, ctx.production)
    return [] if body is None else json.loads(body)["games"]


async def _tennis_predictions(ctx: ToolContext, date: dt.date | None) -> list[dict[str, object]] | None:
    if ctx.registry is None:
        return None
    try:
        predictions = await slate_predictions(ctx.db, ctx.registry, date, dt.date.today())
    except PredictionsUnavailable:
        return None
    return [asdict(p) for p in predictions]


NHL_SLATE_UNAVAILABLE = "The NHL slate is unavailable right now."


async def _nhl_slate(ctx: ToolContext, date: dt.date | None) -> NhlSlateResponse | None:
    """The NHL page's own cached slate. None when it cannot be served."""
    try:
        return await cached_nhl_slate(ctx.db, date, ctx.eastern_today, as_of=ctx.now)
    except HTTPException:
        # A failed read aborts the transaction, which the question's next tool call would inherit.
        await ctx.db.rollback()
        return None


def _nhl_date_note(slate: NhlSlateResponse, requested: dt.date | None, today: dt.date) -> str | None:
    if not slate.games:
        return f"No NHL games on {slate.date}."
    if requested is not None or slate.date == today:
        return None
    which = "next" if slate.date > today else "last"
    return f"No NHL games today ({today}). Showing the {which} date with games, {slate.date}."


async def get_slate(inp: GetSlateInput, ctx: ToolContext) -> ToolResult:
    if inp.sport == "nba":
        slate = await build_nba_slate(ctx.db, inp.date, ctx.eastern_today)
        rows, truncated = trim_nba_slate([g.model_dump(mode="json") for g in slate.games])
        note = None if rows else f"No NBA games on {slate.date}."
        return _result("get_slate", "nba", slate_path("nba", date=slate.date), ctx, rows, note, truncated)
    if inp.sport == "nfl":
        loaded = await _nfl_slate(ctx, inp.week)
        if loaded is None:
            return _result("get_slate", "nfl", slate_path("nfl"), ctx, [], "No NFL regular-season games are loaded.")
        season, week, games = loaded
        rows, truncated = trim_nfl_slate(games)
        note = None if rows else f"The NFL slate for {season} week {week} is not available yet."
        return _result("get_slate", "nfl", slate_path("nfl", season=season, week=week), ctx, rows, note, truncated)
    if inp.sport == "nhl":
        slate = await _nhl_slate(ctx, inp.date)
        if slate is None:
            return _result("get_slate", "nhl", slate_path("nhl", date=inp.date), ctx, [], NHL_SLATE_UNAVAILABLE)
        rows, truncated = trim_nhl_slate([g.model_dump(mode="json") for g in slate.games], ctx.now)
        pending = any(row["status"] == SCORE_PENDING for row in rows)
        note = _notes(_nhl_date_note(slate, inp.date, ctx.eastern_today), SCORE_PENDING_NOTE if pending else None)
        return _result("get_slate", "nhl", slate_path("nhl", date=slate.date), ctx, rows, note, truncated)
    if inp.sport != "tennis":
        assert_never(inp.sport)
    predictions = await _tennis_predictions(ctx, inp.date)
    if predictions is None:
        return _result("get_slate", "tennis", slate_path("tennis"), ctx, [], "Tennis predictions are unavailable right now.")
    if inp.tour:
        predictions = [p for p in predictions if str(p["tour"]).upper() == inp.tour]
    rows, truncated = trim_tennis_slate(predictions, ctx.now)
    note = None if rows else "No tennis matches found for that day."
    return _result("get_slate", "tennis", slate_path("tennis"), ctx, rows, note, truncated)


async def _nhl_picks(inp: GetTopPropsInput, ctx: ToolContext) -> ToolResult:
    """The server's adopted picks on the board's current date; NHL gaps are never ranked."""
    url, today = board_path("nhl"), ctx.eastern_today
    body = await cached_validated_props_json(ctx.db, today)
    if body is None:
        # The date read may have failed on this session.
        await ctx.db.rollback()
        return _result("get_top_props", "nhl", url, ctx, [], "NHL validated picks are unavailable right now.")
    board = NhlValidatedPropsResponse.model_validate_json(body)
    if inp.date is not None and inp.date != board.date:
        note = f"Validated NHL picks are listed for {board.date} only, not {inp.date}."
        return _result("get_top_props", "nhl", url, ctx, [], note)
    rows, total = trim_nhl_picks([p.model_dump(mode="json") for p in board.picks], inp.market, inp.limit, ctx.now)
    if not rows:
        scope = f"{inp.market} on {board.date}" if inp.market else str(board.date)
        note = f"No validated NHL picks are open for {scope}. Other NHL lines are reference only, on the NHL props page."
        return _result("get_top_props", "nhl", url, ctx, [], note)
    note = _notes(
        f"No NHL games today ({today}). These picks are for {board.date}." if board.date != today else None,
        f"{total} validated picks match; showing {len(rows)}, largest margin first." if total > len(rows) else None,
    )
    return _result("get_top_props", "nhl", url, ctx, rows, note, total > len(rows))


async def get_top_props(inp: GetTopPropsInput, ctx: ToolContext) -> ToolResult:
    if inp.sport == "nba":
        date = inp.date or ctx.eastern_today
        # One extra row tells the trimmer whether more exist.
        gaps = await build_slate_gaps(ctx.db, date, ctx.now, inp.market, inp.limit + 1)
        rows, truncated = trim_nba_gaps([i.model_dump(mode="json") for i in gaps.items], inp.limit)
        note = None if rows else f"No upcoming NBA modelled lines on {date} (games may have tipped or lines not posted)."
        return _result("get_top_props", "nba", slate_path("nba", date=date), ctx, rows, note, truncated)
    if inp.sport == "nhl":
        return await _nhl_picks(inp, ctx)
    if inp.sport != "tennis":
        assert_never(inp.sport)
    picks = await best_picks_for(ctx.db, ctx.registry, inp.date, dt.date.today()) if ctx.registry else None
    if picks is None:
        return _result("get_top_props", "tennis", slate_path("tennis"), ctx, [], "Tennis picks are unavailable right now.")
    rows, truncated = trim_tennis_picks(
        [m.model_dump(mode="json") for m in picks.matches], inp.market, inp.limit, ctx.now
    )
    note = None if rows else "No upcoming tennis picks match that request."
    return _result("get_top_props", "tennis", slate_path("tennis"), ctx, rows, note, truncated)


def _team_and_game_candidates(sport: AskSport, games: Sequence[Row]) -> list[Candidate]:
    candidates: list[Candidate] = []
    for game in games:
        game_id = int(str(game["game_id"]))
        url = game_path(sport, game_id)
        candidates.append(Candidate("game", str(game["matchup"]), url, game_id, game_id))
        for team in str(game["matchup"]).split(" @ "):
            candidates.append(Candidate("team", team, url, None, game_id))
    return candidates


async def _nba_roster_candidates(ctx: ToolContext, games: Sequence[Row]) -> list[Candidate]:
    """Full team names, and every rostered player, so a player with no posted line still reaches the game."""
    candidates: list[Candidate] = []
    team_games: dict[str, int] = {}
    for game in games:
        game_id = int(str(game["game_id"]))
        for side in ("away", "home"):
            team_games[str(game[f"{side}_team"])] = game_id
            candidates.append(Candidate("team", str(game[f"{side}_team_name"]), game_path("nba", game_id), None, game_id))
    for player in await nba_repo.get_team_players(ctx.db, list(team_games)):
        game_id = team_games[str(player["team"])]
        candidates.append(
            Candidate("player", str(player["player_name"]), game_path("nba", game_id), int(str(player["player_id"])), game_id)
        )
    return candidates


async def _nhl_candidates(inp: FindInput, ctx: ToolContext) -> tuple[list[Candidate], str, str | None]:
    """The date's games, teams by code and full name, and the players with a line on it."""
    slate = await _nhl_slate(ctx, inp.date)
    if slate is None:
        return [], slate_path("nhl", date=inp.date), NHL_SLATE_UNAVAILABLE
    rows, _ = trim_nhl_slate([g.model_dump(mode="json") for g in slate.games], ctx.now)
    candidates = _team_and_game_candidates("nhl", rows)
    for game in slate.games:
        candidates += [
            Candidate("team", name, game_path("nhl", game.game_id), None, game.game_id)
            for name in (game.away_team_name, game.home_team_name)
        ]
    for game_id, lines in (await nhl_repo.get_date_line_only_lines(ctx.db, slate.date)).items():
        players = {int(str(line["player_id"])): str(line["player_name"]) for line in lines}
        candidates += [
            Candidate("player", name, player_path("nhl", player_id), player_id, game_id)
            for player_id, name in players.items()
        ]
    return candidates, slate_path("nhl", date=slate.date), _nhl_date_note(slate, inp.date, ctx.eastern_today)


async def _find_candidates(inp: FindInput, ctx: ToolContext) -> tuple[list[Candidate], str, str | None]:
    """The searchable names, the page they are on, and anything to say about that page."""
    if inp.sport == "nba":
        date = inp.date or ctx.eastern_today
        slate = await build_nba_slate(ctx.db, date, ctx.eastern_today)
        games = [g.model_dump(mode="json") for g in slate.games]
        rows, _ = trim_nba_slate(games)
        candidates = _team_and_game_candidates("nba", rows)
        candidates += await _nba_roster_candidates(ctx, games)
        for game_id, lines in (await nba_repo.get_date_modelled_lines(ctx.db, slate.date)).items():
            candidates += [
                Candidate("player", str(line["player_name"]), game_path("nba", game_id), int(str(line["player_id"])), game_id)
                for line in lines
            ]
        return candidates, slate_path("nba", date=slate.date), None
    if inp.sport == "nfl":
        loaded = await _nfl_slate(ctx, inp.week)
        if loaded is None:
            return [], slate_path("nfl"), None
        season, week, games = loaded
        rows, _ = trim_nfl_slate(games)
        candidates = _team_and_game_candidates("nfl", rows)
        candidates += [
            replace(c, name=name) for c in candidates if c.kind == "team" and (name := team_full_name(c.name))
        ]
        for game in games:
            lines = game.get("lines")
            candidates += [
                Candidate("player", str(line["playerName"]), player_path("nfl", int(str(line["playerId"]))),
                          int(str(line["playerId"])), int(str(game["gameId"])))
                for line in (lines if isinstance(lines, list) else []) if isinstance(line, dict)
            ]
        return candidates, slate_path("nfl", season=season, week=week), None
    if inp.sport == "nhl":
        return await _nhl_candidates(inp, ctx)
    if inp.sport != "tennis":
        assert_never(inp.sport)
    candidates: list[Candidate] = []
    for p in await _tennis_predictions(ctx, inp.date) or []:
        match_id = int(str(p["match_id"]))
        url = game_path("tennis", match_id)
        candidates.append(Candidate("game", f"{p['p1_name']} vs {p['p2_name']}", url, match_id, match_id))
        for side in ("p1", "p2"):
            player_id = p.get(f"{side}_id")
            player_url = player_path("tennis", int(str(player_id))) if player_id is not None else url
            entity = int(str(player_id)) if player_id is not None else None
            candidates.append(Candidate("player", str(p[f"{side}_name"]), player_url, entity, match_id))
        if p.get("tournament"):
            candidates.append(Candidate("tournament", str(p["tournament"]), slate_path("tennis"), None, match_id))
    return candidates, slate_path("tennis"), None


async def find(inp: FindInput, ctx: ToolContext) -> ToolResult:
    candidates, url, about = await _find_candidates(inp, ctx)
    matches = match_candidates(inp.query, candidates)
    rows: list[Row] = [
        {"kind": c.kind, "name": c.name, "id": c.entity_id, "game_id": c.game_id, "url": c.url, "signal": "none"}
        for c in matches
    ]
    note = None
    if about and not candidates:
        return _result("find", inp.sport, url, ctx, rows, about)
    if not rows:
        note = f"Nothing named {inp.query!r} on this {inp.sport} slate. It may play on another day or week."
        if inp.sport == "nhl":
            note += " NHL players are listed only when they have a prop line that day."
    elif len(rows) > 1:
        note = "Several matches; pick the one the user means, or ask them."
    return _result("find", inp.sport, url, ctx, rows, _notes(about, note))


def _not_found(tool: str, sport: str, what: str, ctx: ToolContext) -> ToolResult:
    return _result(tool, sport, None, ctx, None, f"not_found: no {sport} {what} with that id")


def _plain(obj: object) -> dict[str, JsonValue]:
    """A dataclass as JSON-ready values (dates and datetimes become strings)."""
    return json.loads(json.dumps(asdict(obj), default=str))


async def _nhl_game(inp: GetGameDetailInput, ctx: ToolContext, url: str) -> ToolResult:
    try:
        detail = await build_nhl_game(ctx.db, inp.game_id, as_of=ctx.now)
        props = await build_nhl_props(ctx.db, inp.game_id, as_of=ctx.now) if detail else None
    except HTTPException:
        await ctx.db.rollback()
        return _result("get_game_detail", "nhl", url, ctx, None, "NHL game detail is unavailable right now.")
    if detail is None:
        return _not_found("get_game_detail", "nhl", "game", ctx)
    data, note = trim_nhl_game(
        detail.model_dump(mode="json"), props.model_dump(mode="json") if props else None, inp.player_id, ctx.now
    )
    pending = nhl_status(detail.model_dump(), ctx.now) == SCORE_PENDING
    return _result("get_game_detail", "nhl", url, ctx, data, _notes(note, SCORE_PENDING_NOTE if pending else None))


async def get_game_detail(inp: GetGameDetailInput, ctx: ToolContext) -> ToolResult:
    url = game_path(inp.sport, inp.game_id)
    if inp.sport == "nba":
        detail = await build_nba_game(ctx.db, inp.game_id)
        if detail is None:
            return _not_found("get_game_detail", "nba", "game", ctx)
        props = await build_nba_props(ctx.db, inp.game_id)
        data, note = trim_nba_game(
            detail.model_dump(mode="json"), props.model_dump(mode="json") if props else None, inp.player_id
        )
        return _result("get_game_detail", "nba", url, ctx, data, note)
    if inp.sport == "nfl":
        detail = await build_nfl_game(ctx.db, inp.game_id)
        if detail is None:
            return _not_found("get_game_detail", "nfl", "game", ctx)
        games = await _nfl_week_games(ctx, detail.season, detail.week)
        notes = await build_game_notes(ctx.db, detail.season, detail.week)
        data, note = trim_nfl_game(
            detail.model_dump(mode="json"),
            first_matching(games, "gameId", inp.game_id),
            first_matching([g.model_dump(mode="json") for g in notes.games], "game_id", inp.game_id),
            inp.player_id,
        )
        return _result("get_game_detail", "nfl", url, ctx, data, note)
    if inp.sport == "nhl":
        return await _nhl_game(inp, ctx, url)
    if inp.sport != "tennis":
        assert_never(inp.sport)
    if ctx.registry is None:
        return _result("get_game_detail", "tennis", url, ctx, None, "Tennis match detail is unavailable right now.")
    match = await build_match_detail(ctx.db, ctx.registry, inp.game_id, dt.date.today())
    if match is None:
        return _not_found("get_game_detail", "tennis", "match", ctx)
    return _result("get_game_detail", "tennis", url, ctx, trim_tennis_match(_plain(match)))


async def _nhl_player(inp: GetPlayerInput, ctx: ToolContext, url: str) -> ToolResult:
    today = ctx.eastern_today
    try:
        detail = await build_nhl_player(ctx.db, inp.player_id, None, today, as_of=ctx.now)
    except HTTPException:
        await ctx.db.rollback()
        return _result("get_player", "nhl", url, ctx, None, "NHL player lines are unavailable right now.")
    if detail is None:
        return _not_found("get_player", "nhl", "player", ctx)
    if not detail.markets:
        about = f"{detail.name} has no NHL prop lines on {detail.date}."
    else:
        about = f"These lines are for {detail.date}, not today ({today})." if detail.date != today else None
    pending = detail.game is not None and nhl_status(detail.game.model_dump(), ctx.now) == SCORE_PENDING
    data = trim_nhl_player(detail.model_dump(mode="json"), ctx.now)
    return _result("get_player", "nhl", url, ctx, data, _notes(about, SCORE_PENDING_NOTE if pending else None))


async def get_player(inp: GetPlayerInput, ctx: ToolContext) -> ToolResult:
    url = player_path(inp.sport, inp.player_id)
    if inp.sport == "nfl":
        detail = await build_nfl_player(ctx.db, inp.player_id, ctx.now)
        if detail is None:
            return _not_found("get_player", "nfl", "player", ctx)
        games = await _nfl_week_games(ctx, detail.season, detail.week)
        this_week = [line for game in games for line in nfl_lines(game) if line["player_id"] == inp.player_id]
        return _result("get_player", "nfl", url, ctx, trim_nfl_player(detail.model_dump(mode="json"), this_week))
    if inp.sport == "nhl":
        return await _nhl_player(inp, ctx, url)
    if inp.sport != "tennis":
        assert_never(inp.sport)
    today = dt.date.today()
    detail = await build_tennis_player(ctx.db, inp.player_id, today)
    if detail is None:
        return _not_found("get_player", "tennis", "player", ctx)
    matches = await build_player_matches(ctx.db, inp.player_id, 8, today)
    data = trim_tennis_player(_plain(detail), _plain(matches) if matches else None)
    return _result("get_player", "tennis", url, ctx, data)


UNAVAILABLE_RECORD = "The track record is being computed or failed; try again shortly."


async def _nba_record(inp: GetModelTrackRecordInput, ctx: ToolContext) -> ToolResult:
    url = model_path("nba")
    season = inp.season or await nba_track_record.nba_season(ctx.db, ctx.now)
    record = await nba_track_record.get_ranking_record(ctx.db, season) if season else None
    if record is None:
        return _result("get_model_track_record", "nba", url, ctx, None, UNAVAILABLE_RECORD)
    data = trim_ranking_record(_plain(record), "nba", "NBA forward ranking check (frozen pre-tip predictions)")
    return _result("get_model_track_record", "nba", url, ctx, data)


async def _nfl_record(inp: GetModelTrackRecordInput, ctx: ToolContext) -> ToolResult:
    url = model_path("nfl")
    current = await nfl_repo.get_current_week(ctx.db, ctx.now)
    season = inp.season or (current[0] if current else None)
    if season is None:
        return _result("get_model_track_record", "nfl", url, ctx, None, "No NFL season is loaded.")
    v4 = await nfl_track_record.get_ranking_record(ctx.db, season)
    targets = await nfl_track_record.get_ranking_record(ctx.db, season, NFL_TARGETS_MODEL_VERSION)
    clv = await nfl_track_record.get_clv_record(ctx.db, season)
    data: dict[str, JsonValue] = {
        "prop_ranking": trim_ranking_record(_plain(v4), "nfl", "NFL prop ranking check (nine v4 markets)") if v4 else None,
        "rec_targets_ranking": trim_ranking_record(
            _plain(targets), "nfl", "NFL Rec Targets, graded separately; no P(over), so no probability picks"
        ) if targets else None,
        "game_line_clv": trim_clv_record(_plain(clv)) if clv else None,
    }
    return _result("get_model_track_record", "nfl", url, ctx, data, None if v4 and clv else UNAVAILABLE_RECORD)


async def _nhl_record(inp: GetModelTrackRecordInput, ctx: ToolContext) -> ToolResult:
    url = model_path("nhl")
    season = inp.season or await nhl_track_record.nhl_season(ctx.db, ctx.now)
    if season is None:
        return _result("get_model_track_record", "nhl", url, ctx, None, "No NHL regular-season games are loaded.")
    record = await get_nhl_ranking(ctx.db, season, ctx.production)
    if record is None:
        note = f"Lineform has no NHL track record ready for the {season} season."
        return _result("get_model_track_record", "nhl", url, ctx, None, note)
    data = trim_ranking_record(
        record.model_dump(mode="json"), "nhl", "NHL forward ranking check (frozen pre-puck-drop predictions)"
    )
    return _result("get_model_track_record", "nhl", url, ctx, data)


async def _tennis_record(inp: GetModelTrackRecordInput, ctx: ToolContext) -> ToolResult:
    predictions = await tennis_track_record.get_prediction_grading(ctx.db)
    tiers = await tennis_track_record.get_tier_grading(ctx.db)
    data = trim_tennis_grading(_plain(predictions) if predictions else None, _plain(tiers) if tiers else None)
    note = "Tennis grading covers every season; the season input is ignored." if inp.season else None
    if predictions is None or tiers is None:
        note = UNAVAILABLE_RECORD
    return _result("get_model_track_record", "tennis", model_path("tennis"), ctx, data, note)


async def get_model_track_record(inp: GetModelTrackRecordInput, ctx: ToolContext) -> ToolResult:
    if inp.sport == "nba":
        return await _nba_record(inp, ctx)
    if inp.sport == "nfl":
        return await _nfl_record(inp, ctx)
    if inp.sport == "nhl":
        return await _nhl_record(inp, ctx)
    if inp.sport != "tennis":
        assert_never(inp.sport)
    return await _tennis_record(inp, ctx)


async def search_docs(inp: SearchDocsInput, ctx: ToolContext) -> ToolResult:
    if ctx.docs is None:
        return _result(SEARCH_TOOL, "docs", None, ctx, [], DOCS_UNAVAILABLE)
    try:
        vector = await ctx.docs(inp.query)
    except SearchLimitReached:
        return _result(SEARCH_TOOL, "docs", None, ctx, [], DOCS_LIMIT)
    except EmbeddingError:
        return _result(SEARCH_TOOL, "docs", None, ctx, [], DOCS_FAILED)
    rows, note = docs_result(await doc_chunks_repo.nearest_chunks(ctx.db, vector), MAX_DISTANCE)
    return _result(SEARCH_TOOL, "docs", None, ctx, rows, note)


EXECUTORS: dict[str, Callable[..., Awaitable[ToolResult]]] = {
    "get_slate": get_slate,
    "get_top_props": get_top_props,
    "get_game_detail": get_game_detail,
    "get_player": get_player,
    "get_model_track_record": get_model_track_record,
    "find": find,
    SEARCH_TOOL: search_docs,
}

# The Messages API `tools` lists, built once so every request sends identical bytes.
TOOLS = tool_definitions()
TOOLS_WITH_SEARCH = tool_definitions(search=True)


class UnknownToolError(Exception):
    """The model asked for a tool that does not exist."""


class ToolInputError(Exception):
    """The model's arguments failed validation; the message is written for the model."""


def validation_message(tool: str, error: ValidationError) -> str:
    """'get_slate: week applies to nfl only; ...' rather than pydantic's full report,
    which echoes the input back and links to its docs."""
    parts = []
    for issue in error.errors():
        message = str(issue["msg"]).removeprefix("Value error, ")
        field = ".".join(str(part) for part in issue["loc"])
        parts.append(f"{field}: {message}" if field else message)
    return f"{tool}: " + "; ".join(parts)


async def run_tool(name: str, raw_input: Mapping[str, object], ctx: ToolContext) -> ToolResult:
    """Validate and run one tool call. Raises UnknownToolError or ToolInputError,
    which the loop turns into an is_error tool_result the model can correct."""
    if name not in EXECUTORS:
        raise UnknownToolError(f"unknown tool {name!r}; available: {', '.join(EXECUTORS)}")
    try:
        inp = TOOL_INPUTS[name].model_validate(raw_input)
    except ValidationError as error:
        raise ToolInputError(validation_message(name, error)) from error
    return await EXECUTORS[name](inp, ctx)
