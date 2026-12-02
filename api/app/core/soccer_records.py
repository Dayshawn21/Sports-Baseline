"""Each soccer team's W-D-L in one competition and season going into a date (23d).

Pure: no DB, no I/O.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class SoccerResult:
    season: int
    competition: str
    game_type: str
    game_date: dt.date
    status: str
    home_team: str
    away_team: str
    home_score: int | None
    away_score: int | None


@dataclass(frozen=True)
class SoccerRecord:
    wins: int = 0
    draws: int = 0
    losses: int = 0


def team_records(
    results: Iterable[SoccerResult], season: int, competition: str, before: dt.date,
) -> dict[str, SoccerRecord]:
    """W-D-L from final league matches dated before `before`, by the stored 90-minute score.

    Scoped to one competition because promotion moves a team between leagues within a season's
    data. A team missing from the result has played no such match: read it as 0-0-0.
    """
    tallies: dict[str, list[int]] = {}
    for result in results:
        if (result.season != season or result.competition != competition or result.game_type != "REG"
                or result.status != "final" or result.game_date >= before
                or result.home_score is None or result.away_score is None):
            continue
        home = tallies.setdefault(result.home_team, [0, 0, 0])
        away = tallies.setdefault(result.away_team, [0, 0, 0])
        if result.home_score > result.away_score:
            home[0] += 1
            away[2] += 1
        elif result.home_score < result.away_score:
            home[2] += 1
            away[0] += 1
        else:
            home[1] += 1
            away[1] += 1
    return {team: SoccerRecord(*tally) for team, tally in tallies.items()}
