"""Stored times for the tennis coverage report. SELECT only.

These queries never read who won, a score, or a stat or probability as a number to report:
such columns are only checked for null, or for a zero that means "no stats".
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tennis_coverage import BoxScoreRow, MatchInputTimes, MatchRow, PropLineRow

# The prop board's own rule for a line whose stored link is absent or points at another day.
_LINK_GAP_SECONDS = 12 * 3600


async def get_matches(db: AsyncSession, start: datetime, end: datetime, cutoff: datetime) -> list[MatchRow]:
    rows = await db.execute(
        text("""
            SELECT m.id AS match_id, m.start_utc, m.match_date, m.tour, m.status, m.created_at,
                   m.p1_id, m.p2_id, p1.name AS p1_name, p2.name AS p2_name,
                   p1.tour AS p1_tour, p2.tour AS p2_tour
            FROM matches m
            JOIN players p1 ON p1.id = m.p1_id
            JOIN players p2 ON p2.id = m.p2_id
            WHERE COALESCE(m.start_utc, m.match_date::timestamp AT TIME ZONE 'UTC') >= :start
              AND COALESCE(m.start_utc, m.match_date::timestamp AT TIME ZONE 'UTC') < :end
              AND m.created_at <= :cutoff
            ORDER BY m.id
        """),
        {"start": start, "end": end, "cutoff": cutoff},
    )
    return [MatchRow(**dict(r)) for r in rows.mappings().all()]


async def get_input_times(
    db: AsyncSession, match_ids: Sequence[int], cutoff: datetime,
) -> dict[int, MatchInputTimes]:
    """First insert times from `match_odds` and `predictions`, which are never updated."""
    rows = await db.execute(
        text("""
            WITH odds AS (
                SELECT match_id, MIN(fetched_at) AS odds_at,
                       MIN(fetched_at) FILTER (
                           WHERE market = 'moneyline' AND p1_odds IS NOT NULL AND p2_odds IS NOT NULL
                       ) AS two_sided_at
                FROM match_odds
                WHERE match_id = ANY(CAST(:ids AS bigint[])) AND fetched_at <= :cutoff
                GROUP BY match_id
            ), forecasts AS (
                SELECT match_id, MIN(generated_at) AS forecast_at,
                       -- Absent stats are stored as 0, and this value needs both players' stats.
                       MIN(generated_at) FILTER (
                           WHERE (feature_snapshot ->> 'd_matchup_srv_ret')::float <> 0
                       ) AS forecast_with_stats_at
                FROM predictions
                WHERE match_id = ANY(CAST(:ids AS bigint[])) AND generated_at <= :cutoff
                  AND p1_ensemble_prob IS NOT NULL
                GROUP BY match_id
            )
            SELECT match_id, odds_at, two_sided_at, forecast_at, forecast_with_stats_at
            FROM odds FULL JOIN forecasts USING (match_id)
        """),
        {"ids": list(match_ids), "cutoff": cutoff},
    )
    return {
        r["match_id"]: MatchInputTimes(
            r["odds_at"], r["two_sided_at"], r["forecast_at"], r["forecast_with_stats_at"])
        for r in rows.mappings().all()
    }


async def get_rolling_stats_times(db: AsyncSession, player_ids: Sequence[int]) -> dict[int, datetime]:
    """When each player's overall 52-week stats were last rewritten. An earlier write is not kept."""
    rows = await db.execute(
        text("""
            SELECT player_id, MIN(computed_at)
            FROM player_rolling_stats
            WHERE player_id = ANY(CAST(:ids AS bigint[])) AND stat_period = 'last_52w' AND surface IS NULL
              AND COALESCE(split_type, 'overall') = 'overall' AND COALESCE(split_value, 'all') = 'all'
            GROUP BY player_id
        """),
        {"ids": list(player_ids)},
    )
    return {player_id: computed_at for player_id, computed_at in rows.all()}


async def get_frozen_stats_times(
    db: AsyncSession, match_ids: Sequence[int], cutoff: datetime,
) -> dict[tuple[int, int], datetime]:
    """(match, player) to the first frozen prop projection that had the player's stats."""
    rows = await db.execute(
        text("""
            SELECT match_id, player_id, MIN(snapshot_at)
            FROM prop_projection_snapshots
            WHERE match_id = ANY(CAST(:ids AS bigint[])) AND matches_count > 0 AND snapshot_at <= :cutoff
            GROUP BY match_id, player_id
        """),
        {"ids": list(match_ids), "cutoff": cutoff},
    )
    return {(match_id, player_id): frozen_at for match_id, player_id, frozen_at in rows.all()}


async def get_prop_lines(
    db: AsyncSession, match_ids: Sequence[int], player_ids: Sequence[int], start: datetime, end: datetime,
    cutoff: datetime,
) -> list[PropLineRow]:
    """Each distinct PrizePicks line of these matches once per start PrizePicks gave it, with its
    earliest stored times.

    `start` and `end` bound the matches' own starts, so an unlinked line elsewhere is never read.
    """
    rows = await db.execute(
        text("""
            WITH linked AS (
                SELECT p.player_id, p.stat_type, p.odds_type, p.line, p.start_time, p.fetched_at,
                       CASE WHEN own.id IS NOT NULL AND own.status <> 'cancelled' AND (
                                     p.start_time IS NULL OR own.start_utc IS NULL
                                     OR ABS(EXTRACT(EPOCH FROM (own.start_utc - p.start_time))) <= :gap)
                            THEN own.id ELSE nearest.id END AS match_id
                FROM props p
                LEFT JOIN matches own ON own.id = p.match_id AND p.player_id IN (own.p1_id, own.p2_id)
                                     AND own.created_at <= :cutoff
                LEFT JOIN LATERAL (
                    SELECT mm.id FROM matches mm
                    WHERE p.player_id IN (mm.p1_id, mm.p2_id) AND mm.status <> 'cancelled'
                      AND mm.created_at <= :cutoff
                      AND mm.match_date BETWEEN (p.start_time AT TIME ZONE 'UTC')::date - 1
                                            AND (p.start_time AT TIME ZONE 'UTC')::date + 1
                      AND ABS(EXTRACT(EPOCH FROM (mm.start_utc - p.start_time))) <= :gap
                    ORDER BY ABS(EXTRACT(EPOCH FROM (mm.start_utc - p.start_time))), mm.id
                    LIMIT 1
                ) nearest ON TRUE
                WHERE p.source = 'prizepicks' AND p.player_id = ANY(CAST(:player_ids AS bigint[]))
                  AND (p.match_id = ANY(CAST(:match_ids AS bigint[]))
                       OR p.start_time BETWEEN CAST(:start AS timestamptz) - :gap * interval '1 second'
                                           AND CAST(:end AS timestamptz) + :gap * interval '1 second')
            ), sightings AS (
                SELECT match_id, player_id, stat_type, odds_type, line, start_time,
                       fetched_at, NULL::timestamptz AS frozen_at
                FROM linked WHERE match_id = ANY(CAST(:match_ids AS bigint[]))
                UNION ALL
                SELECT s.match_id, s.player_id, s.stat_type, s.odds_type, s.line, s.start_time, NULL, s.snapshot_at
                FROM prop_projection_snapshots s
                JOIN matches m ON m.id = s.match_id AND s.player_id IN (m.p1_id, m.p2_id)
                WHERE s.match_id = ANY(CAST(:match_ids AS bigint[])) AND s.snapshot_at <= :cutoff
            )
            SELECT match_id, player_id, stat_type, LOWER(COALESCE(NULLIF(odds_type, ''), 'standard')) AS payout,
                   line, start_time AS source_start, MIN(fetched_at) AS fetched_at, MIN(frozen_at) AS frozen_at
            FROM sightings
            GROUP BY 1, 2, 3, 4, 5, 6
            ORDER BY 1, 2, 3, 4, 5, 6
        """),
        {"match_ids": list(match_ids), "player_ids": list(player_ids), "start": start, "end": end,
         "cutoff": cutoff, "gap": _LINK_GAP_SECONDS},
    )
    return [PropLineRow(**{**r, "line": float(r["line"])}) for r in rows.mappings().all()]


async def get_box_scores(
    db: AsyncSession, player_ids: Sequence[int], first_day: date, last_day: date,
) -> list[BoxScoreRow]:
    """Box scores that carry stats. A score-only or placeholder row does not count."""
    rows = await db.execute(
        text("""
            SELECT player_id, source, match_date, opponent_name, fetched_at
            FROM player_match_stats
            WHERE player_id = ANY(CAST(:ids AS bigint[]))
              AND match_date BETWEEN :first_day AND :last_day
              AND (aces IS NOT NULL OR double_faults IS NOT NULL)
            ORDER BY id
        """),
        {"ids": list(player_ids), "first_day": first_day, "last_day": last_day},
    )
    return [BoxScoreRow(**dict(r)) for r in rows.mappings().all()]
