"""Season, date and status rules for soccer matches loaded from ESPN (item 23b)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

SOCCER_COMPETITIONS = ("eng.1", "esp.1", "ger.1", "ita.1", "fra.1")
MLS_COMPETITIONS = ("usa.1",)
# MLS moves to a summer-to-spring calendar from July 2027 (23g1 Step 1). The
# 2027 Sprint Season is the last one whose ESPN season year is known.
LAST_MLS_SEASON = 2027
_LAST_MLS_MONTH = 6
_MLS_LEAGUE_SLUGS = frozenset({"regular-season", "sprint-season"})
EASTERN = ZoneInfo("America/New_York")

# Only names seen from ESPN soccer (23a, 23b Step 1). Anything else, including
# extra-time and penalty finals, returns None so it is stored without a score.
_FULL_TIME = frozenset({"STATUS_FULL_TIME"})
_PASS_THROUGH = {
    "STATUS_SCHEDULED": "scheduled",
    "STATUS_POSTPONED": "postponed",
    "STATUS_CANCELED": "canceled",
    # Owner's call (23b): a match stopped early keeps no score and never reads as upcoming.
    "STATUS_ABANDONED": "abandoned",
}


def current_soccer_season(today: date) -> int:
    """Start year of the season in progress; the five leagues run August to May."""
    return today.year if today.month >= 7 else today.year - 1


def season_months(season: int) -> list[str]:
    """ESPN `dates` values, July of the start year through June of the next."""
    return [f"{season}{month:02d}" for month in range(7, 13)] + [f"{season + 1}{month:02d}" for month in range(1, 7)]


def current_mls_season(today: date) -> int:
    """MLS season in progress: the calendar year, through the 2027 Sprint Season."""
    if (today.year, today.month) > (LAST_MLS_SEASON, _LAST_MLS_MONTH):
        raise ValueError("the MLS 2027-28 season rule is not set; ESPN's season year for it is unknown")
    return today.year


def mls_season_months(season: int) -> list[str]:
    """ESPN `dates` values for one MLS season; 2027 stops at June so 2027-28 is never read."""
    if season > LAST_MLS_SEASON:
        raise ValueError(f"MLS seasons after {LAST_MLS_SEASON} have no rule yet")
    last = _LAST_MLS_MONTH if season == LAST_MLS_SEASON else 12
    return [f"{season}{month:02d}" for month in range(1, last + 1)]


def eastern_game_date(start_utc: datetime) -> date:
    if start_utc.tzinfo is None:
        raise ValueError("kick-off time must be timezone-aware")
    return start_utc.astimezone(EASTERN).date()


def soccer_status(name: str, completed: bool, home_score: int | None, away_score: int | None) -> str | None:
    """Stored status, or None for a name or state that must never be graded."""
    if name in _FULL_TIME:
        return "final" if completed and home_score is not None and away_score is not None else None
    return _PASS_THROUGH.get(name)


def is_league_match(season_slug: str | None) -> bool:
    """Serie A lists its 2022-23 relegation play-off under the league slug."""
    return "playoff" not in (season_slug or "")


def is_mls_league_match(season_slug: str | None) -> bool:
    """An allow-list: MLS play-off slugs vary and their penalty finals must never be stored."""
    return season_slug in _MLS_LEAGUE_SLUGS


@dataclass(frozen=True)
class SeasonGroup:
    """Leagues loaded, stored and week-numbered together under one season rule."""

    name: str
    competitions: tuple[str, ...]
    current_season: Callable[[date], int]
    months: Callable[[int], list[str]]
    is_league_match: Callable[[str | None], bool]
    # ESPN filed the 2026 MLS All-Star game under `regular-season` (23g1 Step 6).
    skips_all_star_games: bool = False


EUROPE = SeasonGroup("europe", SOCCER_COMPETITIONS, current_soccer_season, season_months, is_league_match)
MLS = SeasonGroup(
    "mls", MLS_COMPETITIONS, current_mls_season, mls_season_months, is_mls_league_match, skips_all_star_games=True,
)
SEASON_GROUPS = {group.name: group for group in (EUROPE, MLS)}
