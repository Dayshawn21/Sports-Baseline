"""Which ELO ratings a tennis forecast reads, decided per match.

- ATP and WTA: ours, from stored results (docs/tennis-own-elo-plan.md).
- Men's Challenger: TennisMyLife's daily ratings, when both rest on 10 or more matches
  (docs/challenger-elo-plan.md).
- Other Challenger matches, women's 125 included: none when there is a market price, else
  TennisAbstract's list until it is too old to show a win chance from.

Both ratings always come from one source: the scales differ, so a gap is never filled
from another.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from app.ml.elo_history import EloIndex
from app.repositories.matches import Match
from app.repositories.players import PlayerElo
from app.repositories.tennis_elo import TennisEloSnapshot
from app.services.tennis.ensemble import (
    CHALLENGER_ELO_VERSION, CHALLENGER_FALLBACK_VERSION, ELO_MIN_PRIOR_MATCHES, OWN_ELO_VERSION, uses_own_elo,
)

OWN_ELO_SOURCE = "Lineform; computed from match results"
CHALLENGER_ELO_SOURCE = "TennisMyLife; computed daily from match results"
LISTED_ELO_SOURCE = "TennisAbstract; latest available ratings"
NO_ELO_SOURCE = "None; no current rating for both players"
# The oldest list the Challenger check compared against (decision D3).
MAX_LISTED_AGE_DAYS = 62


@dataclass(frozen=True)
class ServedElo:
    ratings: Mapping[int, PlayerElo]
    version: str
    min_matches: int | None = None
    """Matches behind the thinner rating, when the source counts them; else our stored results decide."""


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


def snapshot_rating(snapshot: TennisEloSnapshot) -> PlayerElo:
    r = snapshot.rating
    return PlayerElo(snapshot.player_id, snapshot.as_of_date, r.overall, r.hard, r.clay, r.grass)


def _mens_challenger(
    match: Match, rated: Mapping[int, TennisEloSnapshot], tours: tuple[str | None, str | None],
) -> ServedElo | None:
    first, second = rated.get(match.p1_id), rated.get(match.p2_id)
    if first is None or second is None or "WTA" in (first.provider_namespace, second.provider_namespace, *tours):
        return None
    matches = min(first.rating.overall_matches, second.rating.overall_matches)
    if matches < ELO_MIN_PRIOR_MATCHES:
        return None
    return ServedElo({s.player_id: snapshot_rating(s) for s in (first, second)}, CHALLENGER_ELO_VERSION, matches)


def _listed_too_old(match: Match, listed: Mapping[int, PlayerElo]) -> bool:
    on = match.match_date or date.today()
    return any((on - listed[pid].as_of_date).days > MAX_LISTED_AGE_DAYS
               for pid in (match.p1_id, match.p2_id) if pid in listed)


def served_ratings(
    match: Match, index: EloIndex, listed: Mapping[int, PlayerElo], rated: Mapping[int, TennisEloSnapshot],
    tours: tuple[str | None, str | None], *, priced: bool,
) -> ServedElo:
    """`listed` is TennisAbstract's, `rated` TennisMyLife's, `tours` the two players' own labels."""
    if uses_own_elo(match.tour):
        return ServedElo(own_ratings(match, index), OWN_ELO_VERSION)
    if (challenger := _mens_challenger(match, rated, tours)) is not None:
        return challenger
    return ServedElo({} if priced or _listed_too_old(match, listed) else listed, CHALLENGER_FALLBACK_VERSION)
