"""Decide which ingest feeds are stale. Pure: the caller supplies every timestamp and `now`."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

FeedStatus = Literal["fresh", "stale", "missing", "inactive"]
FAILING_STATUSES: frozenset[FeedStatus] = frozenset({"stale", "missing"})


def _hours(n: float) -> timedelta:
    return timedelta(hours=n)


@dataclass(frozen=True)
class ActivityWindow:
    """A feed is judged only when `min_games` of its sport's games start from `before` ago to `after` ahead."""

    before: timedelta
    after: timedelta
    min_games: int = 1


# Wide enough that an off-season stays quiet and a break of a day or two does not.
DEFAULT_ACTIVITY = ActivityWindow(_hours(72), _hours(72))


@dataclass(frozen=True)
class FeedRule:
    name: str
    sport: str
    max_age: timedelta
    activity: ActivityWindow = DEFAULT_ACTIVITY


# Tennis starts come from the match feed itself, so this reaches past that feed's
# 34 h limit: an outage must go stale before the matches it last stored run out.
TENNIS_MATCHES_ACTIVITY = ActivityWindow(_hours(48), _hours(72))
# Odds and predictions are written only for matches about to start.
TENNIS_SLATE_ACTIVITY = ActivityWindow(_hours(24), _hours(0), min_games=3)
# PrizePicks posts no tennis board for the last few Challenger matches of a season.
# Counting only ATP and WTA matches would skip Challenger weeks that do have lines.
TENNIS_PROPS_ACTIVITY = ActivityWindow(_hours(24), _hours(0), min_games=12)

# Each allowed age is 1.25 x the longest gap between writes from 2026-11-17 to 12-01
# (GitHub starts schedules late and skips some), rounded up to an even hour.
# Upsert-only feeds keep just their latest time, so their gaps come from the
# writer workflow's successful runs; NHL borrows NBA Ingest's, since NHL Ingest
# was failing. Re-measure before tightening one.
FEEDS: tuple[FeedRule, ...] = (
    FeedRule("tennis matches", "tennis", _hours(34), TENNIS_MATCHES_ACTIVITY),
    FeedRule("tennis odds", "tennis", _hours(24), TENNIS_SLATE_ACTIVITY),
    FeedRule("tennis prop lines", "tennis", _hours(32), TENNIS_PROPS_ACTIVITY),
    FeedRule("tennis predictions", "tennis", _hours(40), TENNIS_SLATE_ACTIVITY),
    FeedRule("nba games", "nba", _hours(36)),
    FeedRule("nba odds", "nba", _hours(40)),
    FeedRule("nba prop lines", "nba", _hours(36)),
    FeedRule("nba injuries", "nba", _hours(20)),
    FeedRule("nba ranking snapshot", "nba", _hours(36)),
    FeedRule("nhl games", "nhl", _hours(36)),
    FeedRule("nhl odds", "nhl", _hours(28)),
    FeedRule("nhl prop lines", "nhl", _hours(34)),
    FeedRule("nhl context", "nhl", _hours(24)),
    FeedRule("nhl ranking snapshot", "nhl", _hours(36)),
    FeedRule("nfl games", "nfl", _hours(34)),
    FeedRule("nfl odds", "nfl", _hours(20)),
    FeedRule("nfl prop lines", "nfl", _hours(88)),
    FeedRule("nfl slate snapshot", "nfl", _hours(34)),
    FeedRule("nfl ranking snapshot", "nfl", timedelta(days=9)),
    FeedRule("nfl line grading snapshot", "nfl", timedelta(days=9)),
    # No run history yet (23b): one daily run, given the 36 hours the other daily games feeds use.
    FeedRule("soccer games", "soccer", _hours(36)),
    # No run history yet (23c): runs every 6 hours, so 20 hours is three missed runs.
    FeedRule("soccer odds", "soccer", _hours(20)),
)

# How far either side of now the caller must read games to decide every rule.
GAME_LOOKUP_WINDOW = max(max(rule.activity.before, rule.activity.after) for rule in FEEDS)


@dataclass(frozen=True)
class FeedObservation:
    name: str
    newest: datetime | None


@dataclass(frozen=True)
class FeedResult:
    rule: FeedRule
    status: FeedStatus
    newest: datetime | None
    age: timedelta | None


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware, got {value!r}")


def _is_active(window: ActivityWindow, starts: Sequence[datetime], now: datetime) -> bool:
    return sum(now - window.before <= start <= now + window.after for start in starts) >= window.min_games


def _status(rule: FeedRule, age: timedelta | None, active: bool) -> FeedStatus:
    if not active:
        return "inactive"
    if age is None:
        return "missing"
    return "stale" if age > rule.max_age else "fresh"


def evaluate(
    rules: Iterable[FeedRule],
    observations: Iterable[FeedObservation],
    game_starts: Mapping[str, Sequence[datetime]],
    now: datetime,
) -> list[FeedResult]:
    """One result per rule, in rule order. A feed whose sport has too few games in its window never fails."""
    _require_aware(now, "now")
    newest_by_name = {obs.name: obs.newest for obs in observations}
    results = []
    for rule in rules:
        if rule.name not in newest_by_name:
            raise ValueError(f"no observation for feed {rule.name!r}")
        newest = newest_by_name[rule.name]
        age = None
        if newest is not None:
            _require_aware(newest, f"newest write for {rule.name!r}")
            age = now - newest
        active = _is_active(rule.activity, game_starts.get(rule.sport, ()), now)
        results.append(FeedResult(rule, _status(rule, age, active), newest, age))
    return results


def has_failures(results: Iterable[FeedResult]) -> bool:
    return any(result.status in FAILING_STATUSES for result in results)
