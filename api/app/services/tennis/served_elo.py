"""Which ELO rating a tennis forecast reads: ours for ATP and WTA, TennisAbstract's otherwise.

Decided once by app/core/tennis_own_elo_check.py; Challenger failed it (docs/tennis-own-elo-plan.md).
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date

from app.ml.elo_history import EloIndex
from app.repositories.matches import Match
from app.repositories.players import PlayerElo
from app.services.tennis.ensemble import uses_own_elo

OWN_ELO_SOURCE = "Lineform; computed from match results"
LISTED_ELO_SOURCE = "TennisAbstract; latest available ratings"


def own_rating(index: EloIndex, player_id: int, before: date) -> PlayerElo | None:
    """Our rating from results before a day, dated by the last of them."""
    overall, rated_on = index.rating(player_id, before), index.rated_on(player_id, before)
    if overall is None or rated_on is None:
        return None
    hard, clay, grass = (index.surface_rating(player_id, s, before) for s in ("hard", "clay", "grass"))
    return PlayerElo(player_id, rated_on, overall, hard, clay, grass)


def own_ratings(match: Match, index: EloIndex) -> dict[int, PlayerElo]:
    before = match.match_date or date.today()
    found = {pid: own_rating(index, pid, before) for pid in (match.p1_id, match.p2_id)}
    return {pid: rating for pid, rating in found.items() if rating is not None}


def served_ratings(match: Match, index: EloIndex, listed: Mapping[int, PlayerElo]) -> Mapping[int, PlayerElo]:
    """Both ratings come from one source: the scales differ, so a gap is never filled from the other."""
    return own_ratings(match, index) if uses_own_elo(match.tour) else listed
