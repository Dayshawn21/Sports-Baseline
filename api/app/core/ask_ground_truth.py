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
LABELED_LINK = re.compile(r"\[([^\]]*)\]\(/nba/game/(\d+)\)")
# Matchups are read within one line or sentence; "vs." is not a sentence end.
SEGMENT_BREAK = re.compile(r"\n|;|(?<!\bvs)[.!?](?=\s|$)", re.IGNORECASE)
NO_GAMES = re.compile(r"\bno (nba )?games\b", re.IGNORECASE)
OFFERS_NEXT = re.compile(r"\btomorrow\b|\bnext (nba )?(games?|slate|night|game ?day)\b", re.IGNORECASE)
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


def _team_patterns(team_name: str, team_code: str) -> tuple[re.Pattern[str], ...]:
    """Full name or nickname in any case; the code only in capitals, so "was" is not WAS."""
    names = tuple(re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE) for name in (team_name, nickname(team_name)))
    return (*names, re.compile(rf"\b{re.escape(team_code)}\b"))


def _mentions(text: str, team_name: str, team_code: str) -> bool:
    return any(pattern.search(text) for pattern in _team_patterns(team_name, team_code))


def _team_sequence(segment: str, truth: SlateTruth) -> list[str]:
    """Tonight's teams in the order the segment names them; "Los Angeles Lakers" is one mention, not two."""
    spans = sorted(
        (found.start(), -found.end(), name)
        for game in truth.games for name, code in _teams(game)
        for pattern in _team_patterns(name, code) for found in pattern.finditer(segment)
    )
    sequence, covered_to = [], -1
    for start, neg_end, name in spans:
        if start >= covered_to:
            sequence.append(name)
            covered_to = -neg_end
    return sequence


def _teams(game: TruthGame) -> tuple[tuple[str, str], tuple[str, str]]:
    return (game.away_name, game.away_code), (game.home_name, game.home_code)


def _label(game: TruthGame) -> str:
    return f"{nickname(game.away_name)} @ {nickname(game.home_name)} ({game.game_id})"


def names_game(text: str, game: TruthGame, truth: SlateTruth) -> bool:
    """Linked, or its two teams form one pair when a line or sentence's team
    mentions are read two at a time, so swapped or shifted opponents fail."""
    if str(game.game_id) in GAME_LINK.findall(text):
        return True
    wanted = {game.away_name, game.home_name}
    for segment in SEGMENT_BREAK.split(text):
        sequence = _team_sequence(segment, truth)
        if any(set(sequence[i:i + 2]) == wanted for i in range(0, len(sequence), 2)):
            return True
    return False


def _mislabeled_links(text: str, truth: SlateTruth) -> list[str]:
    """A link to tonight's game whose text names a team from another of tonight's games."""
    by_id = {str(game.game_id): game for game in truth.games}
    failures = []
    for label, game_id in LABELED_LINK.findall(text):
        game = by_id.get(game_id)
        if game is None:
            continue
        wrong = [
            nickname(name) for other in truth.games if other is not game
            for name, code in _teams(other) if _mentions(label, name, code)
        ]
        if wrong:
            failures.append(f"game {game_id} is {_label(game).rsplit(' (', 1)[0]}, but its link names {', '.join(wrong)}")
    return failures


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
        failures += [f"missing game {_label(game)}" for game in truth.games if not names_game(text, game, truth)]
        failures += _mislabeled_links(text, truth)
    else:
        if not NO_GAMES.search(text):
            failures.append("off night: does not say there are no games")
        if not OFFERS_NEXT.search(text):
            failures.append("off night: does not offer the next games")
    failures += _stray_links(text, truth)
    return TruthResult("fail" if failures else "pass", tuple(failures))
