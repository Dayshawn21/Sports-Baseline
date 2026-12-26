"""Choose one copy of a tennis match that two feeds both stored (75).

The feeds can date one match a day apart, so the later copy would find the match's own
result in its history. Start times tell a copy from a next-day rematch: true copies
start within 12 hours of each other, and real rematches at least 24 apart. Pure, no I/O.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

MAX_START_GAP = timedelta(hours=12)


@dataclass(frozen=True)
class StoredMatch:
    match_id: int
    start_utc: datetime | None
    p1_id: int
    p2_id: int
    finished: bool
    """The stored score is a completed match, which the weaker feed often lacks."""


def _copy_groups(matches: Iterable[StoredMatch]) -> list[list[StoredMatch]]:
    """Each match's stored copies, best first: a finished score, then the lowest id."""
    alone: list[list[StoredMatch]] = []
    timed: list[tuple[datetime, StoredMatch]] = []
    for match in matches:
        # Without a start time a row cannot be called a repeat.
        if match.start_utc is None:
            alone.append([match])
        else:
            timed.append((match.start_utc, match))

    by_pair: dict[frozenset[int], list[tuple[datetime, list[StoredMatch]]]] = {}
    for start, match in sorted(timed, key=lambda item: item[0]):
        groups = by_pair.setdefault(frozenset((match.p1_id, match.p2_id)), [])
        if groups and start - groups[-1][0] <= MAX_START_GAP:
            groups[-1][1].append(match)
        else:
            groups.append((start, [match]))
    repeated = [group for groups in by_pair.values() for _, group in groups]
    return [sorted(group, key=lambda m: (not m.finished, m.match_id)) for group in alone + repeated]


def best_copy_ids(matches: Iterable[StoredMatch]) -> set[int]:
    return {group[0].match_id for group in _copy_groups(matches)}


def dropped_copies(matches: Iterable[StoredMatch]) -> dict[int, list[int]]:
    """Kept id to its dropped copies' ids, for matches stored more than once."""
    return {g[0].match_id: [m.match_id for m in g[1:]] for g in _copy_groups(matches) if len(g) > 1}


def rank_or_copy(rank: int | None, player_id: int, copies: Iterable[Mapping[int, int | None]]) -> int | None:
    """The stored rank, else this player's rank in a dropped copy (player id to rank)."""
    return rank or next((copy[player_id] for copy in copies if copy.get(player_id)), None)
