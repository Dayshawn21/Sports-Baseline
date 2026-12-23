"""SQL shared by the readers that grade frozen prop predictions (F-51).

Every filter is a required argument, so a new reader must say which markets and
models it reads. The NFL side models grade by a stricter rule and have their own
SQL in `nfl_side_model_ranking`.
"""
from __future__ import annotations

from typing import Literal

FrozenSport = Literal["nba", "nhl", "nfl"]


def _and(condition: str | None) -> str:
    return f"AND {condition}" if condition else ""


def latest_frozen_cte(
    *, sport: FrozenSport, season_filter: str, line_filter: str, prediction_filter: str | None,
) -> str:
    """`frozen`: each prop's last line on a completed `REG` game with a prediction frozen before the start.

    `prediction_filter` is None when every stored model counts. It applies before
    the newest row is picked, so an excluded model cannot displace another's row.
    """
    return f"""
        frozen AS (
            SELECT DISTINCT ON (l.provider, l.provider_prop_id)
                   l.id, l.game_id, l.player_id, l.market, l.segment, l.odds_type, l.line, l.fetched_at,
                   g.season, g.week, g.game_date,
                   p.projection, p.p_over, p.p_under, p.model_version, p.over_probability_version
            FROM sport_prop_predictions p
            JOIN sport_prop_lines l ON l.sport = '{sport}' AND l.id = p.prop_line_id
            JOIN sport_games g ON g.sport = '{sport}' AND g.id = l.game_id
            WHERE p.sport = '{sport}' AND {season_filter} AND g.game_type = 'REG' AND g.week IS NOT NULL
              AND g.status = 'completed' AND l.player_id IS NOT NULL AND l.provider_prop_id IS NOT NULL
              AND l.fetched_at < g.start_utc AND p.generated_at < g.start_utc
              AND {line_filter} {_and(prediction_filter)}
            ORDER BY l.provider, l.provider_prop_id, l.fetched_at DESC, l.id DESC, p.generated_at DESC, p.id DESC
        )
    """


def frozen_coverage_sql(*, sport: FrozenSport, line_filter: str, frozen_filter: str | None) -> str:
    """Per week: gradeable props, and how many have a pre-start frozen row on any line of the same provider prop.

    `frozen_filter` narrows which frozen rows (`fl`, `p`) may cover a `latest` prop.
    """
    return f"""
        WITH latest AS (
            SELECT DISTINCT ON (l.provider, l.provider_prop_id) l.provider, l.provider_prop_id, l.market, g.week
            FROM sport_prop_lines l
            JOIN sport_games g ON g.sport = '{sport}' AND g.id = l.game_id
            WHERE l.sport = '{sport}' AND g.season = :season AND g.game_type = 'REG' AND g.week IS NOT NULL
              AND g.status = 'completed' AND l.player_id IS NOT NULL AND l.provider_prop_id IS NOT NULL
              AND l.fetched_at < g.start_utc AND {line_filter}
            ORDER BY l.provider, l.provider_prop_id, l.fetched_at DESC, l.id DESC
        )
        SELECT latest.week, COUNT(*),
               COUNT(*) FILTER (WHERE EXISTS (
                   SELECT 1 FROM sport_prop_lines fl
                   JOIN sport_prop_predictions p ON p.sport = '{sport}' AND p.prop_line_id = fl.id
                   JOIN sport_games fg ON fg.sport = '{sport}' AND fg.id = fl.game_id
                   WHERE fl.sport = '{sport}' AND fl.provider = latest.provider
                     AND fl.provider_prop_id = latest.provider_prop_id
                     AND fl.fetched_at < fg.start_utc AND p.generated_at < fg.start_utc
                     {_and(frozen_filter)}
               ))
        FROM latest
        GROUP BY latest.week ORDER BY latest.week
    """
