"""Load soccer fixtures and results from ESPN: the five top European leagues (23b) and MLS (23g1)."""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import TypedDict, cast

import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.regular_season_week import opening_night, regular_season_week
from app.core.soccer_season import (
    EASTERN,
    EUROPE,
    MLS_COMPETITIONS,
    SEASON_GROUPS,
    SOCCER_COMPETITIONS,
    SeasonGroup,
    eastern_game_date,
    is_league_match,
    soccer_status,
)

SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/soccer/{competition}/scoreboard"
FIRST_SEASON = 2021
# A burst of about 40 calls drew 403s that cleared within minutes (23a).
PACE_SECONDS = 1.0


class _Team(TypedDict, total=False):
    id: str
    displayName: str


class _Competitor(TypedDict, total=False):
    homeAway: str
    team: _Team
    score: str


class _Competition(TypedDict, total=False):
    competitors: list[_Competitor]


class _StatusType(TypedDict, total=False):
    name: str
    completed: bool


class _Status(TypedDict, total=False):
    type: _StatusType


class _Season(TypedDict, total=False):
    year: int
    slug: str


class _Event(TypedDict, total=False):
    id: str
    date: str
    season: _Season
    status: _Status
    competitions: list[_Competition]


class Scoreboard(TypedDict, total=False):
    events: list[_Event]


@dataclass(frozen=True)
class SoccerMatch:
    event_id: str
    competition: str
    season: int
    week: int | None
    game_date: date
    start_utc: datetime
    home_team: str
    home_team_name: str
    away_team: str
    away_team_name: str
    home_score: int | None
    away_score: int | None
    status: str


def _score(competitor: _Competitor) -> int | None:
    try:
        return int(competitor.get("score", ""))
    except ValueError:
        return None


def _kickoff(value: str | None) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value or "")
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _sides(event: _Event) -> tuple[_Competitor, _Competitor] | None:
    competitions = event.get("competitions") or [{}]
    by_side = {row.get("homeAway"): row for row in competitions[0].get("competitors", [])}
    home, away = by_side.get("home"), by_side.get("away")
    if len(by_side) != 2 or home is None or away is None:
        return None
    if not all(side.get("team", {}).get("id") for side in (home, away)):
        return None
    return home, away


def _parse_event(
    event: _Event, competition: str, season: int, skipped: Counter[str], league_match: Callable[[str | None], bool],
    skip_all_star: bool,
) -> SoccerMatch | None:
    event_id = str(event.get("id") or "")
    if not event_id:
        skipped["missing_id"] += 1
        return None
    event_season = event.get("season", {})
    if not league_match(event_season.get("slug")):
        skipped["not_league_match"] += 1
        return None
    if event_season.get("year") != season:
        skipped["wrong_season"] += 1
        return None
    start = _kickoff(event.get("date"))
    if start is None:
        skipped["bad_kickoff"] += 1
        return None
    sides = _sides(event)
    if sides is None:
        skipped["missing_team"] += 1
        return None
    home, away = sides
    if skip_all_star and any("All-Star" in (side["team"].get("displayName") or "") for side in sides):
        skipped["all_star_game"] += 1
        return None
    status_type = event.get("status", {}).get("type", {})
    name = status_type.get("name", "")
    home_score, away_score = _score(home), _score(away)
    status = soccer_status(name, bool(status_type.get("completed")), home_score, away_score)
    if status is None:
        skipped[f"unknown_status:{name}"] += 1
        status = "scheduled"
    final = status == "final"
    return SoccerMatch(
        event_id=event_id, competition=competition, season=season, week=None,
        game_date=eastern_game_date(start), start_utc=start,
        home_team=str(home["team"]["id"]), home_team_name=home["team"].get("displayName", ""),
        away_team=str(away["team"]["id"]), away_team_name=away["team"].get("displayName", ""),
        home_score=home_score if final else None, away_score=away_score if final else None, status=status,
    )


def parse_scoreboard(
    payload: Scoreboard, competition: str, season: int, league_match: Callable[[str | None], bool] = is_league_match,
    skip_all_star: bool = False,
) -> tuple[list[SoccerMatch], Counter[str]]:
    skipped: Counter[str] = Counter()
    matches = [
        match for event in payload.get("events", [])
        if (match := _parse_event(event, competition, season, skipped, league_match, skip_all_star)) is not None
    ]
    return matches, skipped


def build_season(matches: Iterable[SoccerMatch]) -> list[SoccerMatch]:
    """Dedupe by event id (the later fetch wins) and number the Eastern weeks."""
    by_id = {match.event_id: match for match in matches}
    if not by_id:
        return []
    opening = opening_night(match.game_date for match in by_id.values())
    games = [replace(match, week=regular_season_week(match.game_date, opening)) for match in by_id.values()]
    return sorted(games, key=lambda game: (game.start_utc, game.event_id))


@dataclass
class SeasonFetch:
    games: list[SoccerMatch]
    skipped: Counter[str] = field(default_factory=Counter)
    failed: dict[str, str] = field(default_factory=dict)


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    return isinstance(exc, httpx.HTTPStatusError) and (
        exc.response.status_code in (403, 429) or exc.response.status_code >= 500
    )


def _failure(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"http_{exc.response.status_code}"
    return "network_error" if isinstance(exc, httpx.TransportError) else "bad_response"


async def _get_scoreboard(client: httpx.AsyncClient, competition: str, month: str) -> Scoreboard:
    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(5), wait=wait_exponential(multiplier=5, max=120),
        retry=retry_if_exception(_retryable), reraise=True,
    ):
        with attempt:
            response = await client.get(SCOREBOARD.format(competition=competition), params={"dates": month}, timeout=20)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError(f"ESPN {competition} {month} response is not an object")
            return cast(Scoreboard, payload)
    raise RuntimeError("unreachable")


async def fetch_season(
    client: httpx.AsyncClient, season: int, competitions: Sequence[str], pace: float = PACE_SECONDS,
    group: SeasonGroup = EUROPE,
) -> SeasonFetch:
    """One call per league per month; a failed league is recorded and the rest still load.

    Weeks are numbered within the group, so MLS never counts from a European opener.
    """
    result = SeasonFetch(games=[])
    first_call = True
    for competition in competitions:
        try:
            for month in group.months(season):
                if not first_call:
                    await asyncio.sleep(pace)
                first_call = False
                payload = await _get_scoreboard(client, competition, month)
                matches, skipped = parse_scoreboard(
                    payload, competition, season, group.is_league_match, group.skips_all_star_games,
                )
                result.games.extend(matches)
                result.skipped.update(skipped)
        except (httpx.HTTPError, ValueError) as exc:
            result.failed[competition] = _failure(exc)
    result.games = build_season(result.games)
    return result


async def store_season(games: Sequence[SoccerMatch]) -> None:
    from app.db.pool import SessionLocal
    from app.repositories import soccer as repo

    names: dict[str, str] = {}
    for game in games:
        names[game.home_team] = game.home_team_name
        names[game.away_team] = game.away_team_name
    async with SessionLocal() as db, db.begin():
        team_ids = {code: await repo.upsert_team(db, code, name) for code, name in sorted(names.items())}
        await repo.upsert_games(db, games, team_ids)


async def run(
    season: int, competitions: Sequence[str] | None = None, dry_run: bool = False,
    today: date | None = None, pace: float = PACE_SECONDS, group: SeasonGroup = EUROPE,
) -> SeasonFetch:
    today = today or datetime.now(EASTERN).date()
    competitions = group.competitions if competitions is None else tuple(competitions)
    if season < FIRST_SEASON or season > group.current_season(today):
        raise ValueError(f"{group.name} season must be between {FIRST_SEASON} and the season in progress")
    unknown = [competition for competition in competitions if competition not in group.competitions]
    if unknown:
        raise ValueError(f"unknown {group.name} competition: {', '.join(unknown)}")
    # Week 1 holds the group's first match in any of its leagues, so a partial
    # load would number weeks from the wrong match.
    if not dry_run and competitions != group.competitions:
        raise ValueError(f"--competition is for dry runs; a real run loads every {group.name} league")
    async with httpx.AsyncClient(follow_redirects=True) as client:
        result = await fetch_season(client, season, competitions, pace, group)
    if not dry_run and not result.failed:
        await store_season(result.games)
    return result


def format_summary(result: SeasonFetch, season: int, competitions: Sequence[str], dry_run: bool) -> list[str]:
    if result.failed and not dry_run:
        lines = [f"Soccer stored nothing for the {season} season: {len(result.failed)} league(s) failed"]
    else:
        lines = [f"Soccer {'would load' if dry_run else 'loaded'} {len(result.games)} matches for the {season} season"]
    for competition in competitions:
        if competition in result.failed:
            lines.append(f"  {competition}: FAILED ({result.failed[competition]})")
            continue
        statuses = Counter(game.status for game in result.games if game.competition == competition)
        teams = {team for game in result.games if game.competition == competition for team in (game.home_team, game.away_team)}
        counts = ", ".join(f"{status} {count}" for status, count in sorted(statuses.items())) or "no matches"
        lines.append(f"  {competition}: {counts}; {len(teams)} teams")
    lines.append("Skipped: " + (", ".join(f"{key} {value}" for key, value in sorted(result.skipped.items())) or "none"))
    return lines


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Load soccer fixtures and results from ESPN")
    parser.add_argument("--group", choices=sorted(SEASON_GROUPS), default=EUROPE.name, help="europe (default) or mls")
    parser.add_argument(
        "--season", type=int,
        help="ESPN season year: the start year for europe (2026 = 2026-27), the calendar year for mls; "
        "default the season in progress",
    )
    parser.add_argument(
        "--competition", choices=SOCCER_COMPETITIONS + MLS_COMPETITIONS, action="append",
        help="one league of the group (dry runs only)",
    )
    parser.add_argument("--dry-run", action="store_true", help="fetch and count without database writes")
    args = parser.parse_args()
    group = SEASON_GROUPS[args.group]
    competitions = tuple(args.competition) if args.competition else group.competitions
    try:
        season = args.season if args.season is not None else group.current_season(datetime.now(EASTERN).date())
        result = await run(season, competitions, args.dry_run, group=group)
    except ValueError as exc:
        print(f"Soccer ingest failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    print("\n".join(format_summary(result, season, competitions, args.dry_run)))
    if result.failed:
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
