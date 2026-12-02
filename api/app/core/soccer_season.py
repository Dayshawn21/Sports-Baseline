"""Season, date and status rules for soccer matches loaded from ESPN (item 23b)."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

SOCCER_COMPETITIONS = ("eng.1", "esp.1", "ger.1", "ita.1", "fra.1")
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
