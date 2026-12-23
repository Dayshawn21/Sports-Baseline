"""SQL shared by the NFL side models' graders, Rec Targets and receptions volume (F-51).

Stricter than `frozen_props`: weeks 1 to 18, RB/WR/TE only, and a frozen row
covers a prop only when its player, game and market match too. Every filter is
a required argument, so a new model must name its market and identity.
"""
from __future__ import annotations


def _eligible_cte(market_filter: str, odds_type_filter: str) -> str:
    return f"""
    eligible AS (
        SELECT l.id, l.provider, l.provider_prop_id, l.player_id, l.game_id,
               l.market, l.segment, l.odds_type, l.line, l.fetched_at, g.season, g.week, g.start_utc
        FROM sport_prop_lines l
        JOIN sport_games g ON g.sport = 'nfl' AND g.id = l.game_id
        JOIN sport_players pl ON pl.sport = 'nfl' AND pl.id = l.player_id
        WHERE l.sport = 'nfl' AND {market_filter}
          AND l.segment = 'full_game' AND {odds_type_filter}
          AND l.provider_prop_id IS NOT NULL AND pl.position IN ('RB', 'WR', 'TE')
          AND g.season = :season AND g.week BETWEEN 1 AND 18
          AND g.game_type = 'REG' AND g.status = 'completed'
          AND l.fetched_at < g.start_utc
    )
"""


def _frozen_filter(identity_filter: str) -> str:
    return f"p.sport = 'nfl' AND {identity_filter} AND p.generated_at < l.start_utc"


def side_model_frozen_sql(
    *, market_filter: str, odds_type_filter: str, identity_filter: str, prediction_columns: str, stat_column: str,
) -> str:
    """Each prop's last eligible line with a pre-kickoff row of this model, beside the stat that settles it."""
    return f"""
    WITH {_eligible_cte(market_filter, odds_type_filter)}, frozen AS (
        SELECT DISTINCT ON (l.provider, l.provider_prop_id)
               l.*, {prediction_columns}
        FROM eligible l
        JOIN sport_prop_predictions p ON p.sport = 'nfl' AND p.prop_line_id = l.id
        WHERE {_frozen_filter(identity_filter)}
        ORDER BY l.provider, l.provider_prop_id, l.fetched_at DESC, l.id DESC,
                 p.generated_at DESC, p.id DESC
    )
    SELECT frozen.*, s.{stat_column}, s.player_id IS NOT NULL AS player_has_stats,
           sc.offense_snaps,
           EXISTS (SELECT 1 FROM nfl_player_weekly_stats gs WHERE gs.game_id = frozen.game_id) AS game_has_stats
    FROM frozen
    LEFT JOIN nfl_player_weekly_stats s ON s.player_id = frozen.player_id AND s.game_id = frozen.game_id
    LEFT JOIN nfl_player_snap_counts sc ON sc.player_id = frozen.player_id AND sc.game_id = frozen.game_id
    ORDER BY frozen.week, frozen.id
"""


def side_model_coverage_sql(*, market_filter: str, odds_type_filter: str, identity_filter: str) -> str:
    """Per week: eligible props, and how many have a pre-kickoff row of this model."""
    return f"""
    WITH {_eligible_cte(market_filter, odds_type_filter)}, latest AS (
        SELECT DISTINCT ON (l.provider, l.provider_prop_id) l.*
        FROM eligible l
        ORDER BY l.provider, l.provider_prop_id, l.fetched_at DESC, l.id DESC
    )
    SELECT latest.week, COUNT(*) AS lines,
           COUNT(*) FILTER (WHERE EXISTS (
               SELECT 1 FROM eligible l
               JOIN sport_prop_predictions p ON p.sport = 'nfl' AND p.prop_line_id = l.id
               WHERE l.provider = latest.provider AND l.provider_prop_id = latest.provider_prop_id
                 AND l.player_id = latest.player_id AND l.game_id = latest.game_id AND l.market = latest.market
                 AND {_frozen_filter(identity_filter)}
           )) AS frozen
    FROM latest
    GROUP BY latest.week ORDER BY latest.week
"""
