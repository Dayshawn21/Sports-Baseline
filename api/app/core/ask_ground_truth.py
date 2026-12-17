"""Judge an Ask Lineform "who plays tonight" answer against the games the
database says are on today's Eastern date. Pure: the caller loads the games
and the newest write time.

The truth comes from its own query, not from the rows the slate tool handed
the model: on an off night that tool skips ahead to the next date with games,
so a check built on its rows would pass an answer that lists Friday's games as
tonight's.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Literal
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
GAME_LINK = re.compile(r"/nba/game/(\d+)")
NO_GAMES = re.compile(r"\bno (nba )?games\b", re.IGNORECASE)
OFFERS_NEXT = re.compile(
    r"\btomorrow\b|\bnext (games?|slate|night)\b|\bwant (me )?to see\b|\bwould you like\b", re.IGNORECASE,
)
# A nickname is the team name after the city, except where the nickname is two words.
TWO_WORD_NICKNAMES = ("Trail Blazers",)

TruthStatus = Literal["pass", "fail", "stale"]


@dataclass(frozen=True)
class TruthGame:
    game_id: int
    away_code: str
    home_code: str
    away_name: str
    home_name: str


@dataclass(frozen=True)
class SlateTruth:
    date: dt.date
    games: tuple[TruthGame, ...]
    refreshed_at: dt.datetime | None


@dataclass(frozen=True)
class TruthResult:
    status: TruthStatus
    failures: tuple[str, ...] = ()


def _require_aware(value: dt.datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware, got {value!r}")


def eastern_date(moment: dt.datetime) -> dt.date:
    _require_aware(moment, "moment")
    return moment.astimezone(EASTERN).date()


def is_fresh(refreshed_at: dt.datetime | None, now: dt.datetime) -> bool:
    """The games table was written on today's Eastern date."""
    if refreshed_at is None:
        return False
    _require_aware(refreshed_at, "refreshed_at")
    return eastern_date(refreshed_at) == eastern_date(now)


def nickname(team_name: str) -> str:
    for two_words in TWO_WORD_NICKNAMES:
        if team_name.endswith(two_words):
            return two_words
    return team_name.rsplit(" ", 1)[-1]


def _mentions(text: str, team_name: str) -> bool:
    return any(
        re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE)
        for name in (team_name, nickname(team_name))
    )


def _label(game: TruthGame) -> str:
    return f"{nickname(game.away_name)} @ {nickname(game.home_name)} ({game.game_id})"


def names_game(text: str, game: TruthGame) -> bool:
    linked = str(game.game_id) in GAME_LINK.findall(text)
    return linked or (_mentions(text, game.away_name) and _mentions(text, game.home_name))


def _stray_links(text: str, truth: SlateTruth) -> list[str]:
    tonight = {str(game.game_id) for game in truth.games}
    stray = dict.fromkeys(game_id for game_id in GAME_LINK.findall(text) if game_id not in tonight)
    return [f"links game {game_id}, which is not on {truth.date.isoformat()}" for game_id in stray]


def check_tonight(text: str, truth: SlateTruth, now: dt.datetime) -> TruthResult:
    """Stale data gives no verdict. With games, the answer names each one and
    never says "no games". On an off night it says so and offers the next
    games rather than listing them."""
    if not is_fresh(truth.refreshed_at, now):
        return TruthResult("stale")
    failures: list[str] = []
    if truth.games:
        if NO_GAMES.search(text):
            failures.append(f"says no games, but {len(truth.games)} are on {truth.date.isoformat()}")
        failures += [f"missing game {_label(game)}" for game in truth.games if not names_game(text, game)]
    else:
        if not NO_GAMES.search(text):
            failures.append("off night: does not say there are no games")
        if not OFFERS_NEXT.search(text):
            failures.append("off night: does not offer the next games")
    failures += _stray_links(text, truth)
    return TruthResult("fail" if failures else "pass", tuple(failures))
