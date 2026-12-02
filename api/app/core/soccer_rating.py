"""`soccer-rating-v1`: a dynamic Poisson attack and defense rating (23e).

The rule, seasons and grid are pinned in `soccer_rating_backtest.py`. Every
match on a date is predicted before that date's results update the ratings,
so same-day matches never see each other.

Pure: no DB, no I/O.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import groupby
from math import exp, lgamma

import numpy as np

from app.core.soccer_rating_backtest import (
    COMPETITIONS,
    MAX_GOALS,
    MIN_COMPETITION_MATCHES,
    SOCCER_RATING_FIRST_SEASON,
    STARTING_AWAY_GOALS,
    STARTING_HOME_GOALS,
    RatingParams,
)
from app.core.soccer_records import SoccerResult

_GOALS = np.arange(MAX_GOALS + 1)
_LOG_FACTORIALS = np.array([lgamma(g + 1) for g in range(MAX_GOALS + 1)])
_HOME_WINS = np.tril(np.ones((MAX_GOALS + 1, MAX_GOALS + 1), dtype=bool), -1)
_AWAY_WINS = _HOME_WINS.T


@dataclass(frozen=True)
class TeamRating:
    att: float
    dfn: float


@dataclass(frozen=True)
class RatedMatch:
    competition: str
    season: int
    game_date: dt.date
    home_team: str
    away_team: str
    probs: tuple[float, float, float]
    outcome: int
    season_day: int
    """Days since the competition's first match of the season, for the early-season context slice."""


@dataclass
class CompetitionGoals:
    home: int = 0
    away: int = 0
    matches: int = 0

    def add(self, home_goals: int, away_goals: int) -> None:
        self.home += home_goals
        self.away += away_goals
        self.matches += 1

    def means(self) -> tuple[float, float]:
        if self.matches < MIN_COMPETITION_MATCHES:
            return STARTING_HOME_GOALS, STARTING_AWAY_GOALS
        return self.home / self.matches, self.away / self.matches


def expected_goals(home: TeamRating, away: TeamRating, home_mean: float, away_mean: float) -> tuple[float, float]:
    return home_mean * exp(home.att - away.dfn), away_mean * exp(away.att - home.dfn)


def _poisson(lam: float) -> np.ndarray:
    return np.exp(_GOALS * np.log(lam) - lam - _LOG_FACTORIALS)


def three_way_probabilities(lambda_home: float, lambda_away: float, rho: float) -> tuple[float, float, float]:
    """Home, draw, away from a 0 to MAX_GOALS score grid with the Dixon-Coles low-score adjustment."""
    grid = np.outer(_poisson(lambda_home), _poisson(lambda_away))
    grid[0, 0] *= 1 - lambda_home * lambda_away * rho
    grid[0, 1] *= 1 + lambda_home * rho
    grid[1, 0] *= 1 + lambda_away * rho
    grid[1, 1] *= 1 - rho
    total = float(grid.sum())
    return (
        float(grid[_HOME_WINS].sum()) / total,
        float(np.trace(grid)) / total,
        float(grid[_AWAY_WINS].sum()) / total,
    )


def update(
    home: TeamRating, away: TeamRating, lambda_home: float, lambda_away: float,
    home_goals: int, away_goals: int, k: float,
) -> tuple[TeamRating, TeamRating]:
    """One step along the Poisson log-likelihood gradient in each log rate."""
    home_error, away_error = home_goals - lambda_home, away_goals - lambda_away
    return (
        TeamRating(home.att + k * home_error, home.dfn - k * away_error),
        TeamRating(away.att + k * away_error, away.dfn - k * home_error),
    )


def season_start(
    rating: TeamRating | None, *, played_last_season: bool, previous_season_known: bool, params: RatingParams,
) -> TeamRating:
    """Warm-up teams start level; returning teams keep `carry` of their rating; promoted teams start below level."""
    if not previous_season_known:
        return TeamRating(0.0, 0.0)
    if played_last_season and rating is not None:
        return TeamRating(rating.att * params.carry, rating.dfn * params.carry)
    return TeamRating(-params.promoted_offset, -params.promoted_offset)


def outcome_index(home_goals: int, away_goals: int) -> int:
    return 0 if home_goals > away_goals else 1 if home_goals == away_goals else 2


@dataclass
class _ReplayState:
    params: RatingParams
    ratings: dict[str, TeamRating] = field(default_factory=dict)
    goals: dict[str, CompetitionGoals] = field(default_factory=dict)
    entered: dict[tuple[str, int], set[str]] = field(default_factory=dict)
    openers: dict[tuple[str, int], dt.date] = field(default_factory=dict)

    def rating_for(self, team: str, competition: str, season: int) -> TeamRating:
        teams = self.entered.setdefault((competition, season), set())
        if team not in teams:
            teams.add(team)
            previous = self.entered.get((competition, season - 1))
            self.ratings[team] = season_start(
                self.ratings.get(team),
                played_last_season=previous is not None and team in previous,
                previous_season_known=previous is not None,
                params=self.params,
            )
        return self.ratings[team]


def _replayable(results: Iterable[SoccerResult]) -> list[tuple[SoccerResult, int, int]]:
    """Final league matches with both scores, oldest first, as (result, home goals, away goals)."""
    rows: list[tuple[SoccerResult, int, int]] = []
    for r in results:
        if r.season < SOCCER_RATING_FIRST_SEASON:
            raise ValueError(f"season {r.season} is before the history floor {SOCCER_RATING_FIRST_SEASON}")
        if r.status != "final" or r.game_type != "REG" or r.competition not in COMPETITIONS:
            continue
        if r.home_score is None or r.away_score is None:
            continue
        rows.append((r, r.home_score, r.away_score))
    return sorted(rows, key=lambda row: (row[0].game_date, row[0].competition, row[0].home_team))


def replay(results: Iterable[SoccerResult], params: RatingParams, scored_seasons: Sequence[int]) -> list[RatedMatch]:
    """Pre-match probabilities for every final league match in `scored_seasons`, oldest first."""
    state = _ReplayState(params)
    rated: list[RatedMatch] = []
    for _, day_rows in groupby(_replayable(results), key=lambda row: row[0].game_date):
        pending = []
        for r, home_goals, away_goals in day_rows:
            home = state.rating_for(r.home_team, r.competition, r.season)
            away = state.rating_for(r.away_team, r.competition, r.season)
            home_mean, away_mean = state.goals.setdefault(r.competition, CompetitionGoals()).means()
            lambdas = expected_goals(home, away, home_mean, away_mean)
            opener = state.openers.setdefault((r.competition, r.season), r.game_date)
            pending.append((r, lambdas, home_goals, away_goals))
            if r.season in scored_seasons:
                rated.append(RatedMatch(
                    r.competition, r.season, r.game_date, r.home_team, r.away_team,
                    three_way_probabilities(*lambdas, params.rho),
                    outcome_index(home_goals, away_goals),
                    (r.game_date - opener).days,
                ))
        for r, (lambda_home, lambda_away), home_goals, away_goals in pending:
            state.ratings[r.home_team], state.ratings[r.away_team] = update(
                state.ratings[r.home_team], state.ratings[r.away_team],
                lambda_home, lambda_away, home_goals, away_goals, params.k,
            )
            state.goals[r.competition].add(home_goals, away_goals)
    return rated
