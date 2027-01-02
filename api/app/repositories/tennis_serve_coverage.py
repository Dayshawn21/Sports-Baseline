"""Stored box scores and a fingerprint of them for the serve-point coverage report. SELECT only."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tennis_serve_coverage import Fingerprint, ServeBoxRow
from app.core.tennismylife import ServePoints


async def get_serve_box_scores(
    db: AsyncSession, player_ids: Sequence[int], first_day: date, last_day: date,
) -> list[ServeBoxRow]:
    """Box scores the tennis coverage report counts, and every TennisMyLife row.

    The research lookup joins over all of those rows, so the report has to see them too.
    """
    rows = await db.execute(
        text("""
            SELECT id, player_id, source, match_date, opponent_name, fetched_at,
                   (aces IS NOT NULL OR double_faults IS NOT NULL) AS has_stats,
                   service_points, first_serves_in, first_serve_points_won, second_serve_points_won
            FROM player_match_stats
            WHERE player_id = ANY(CAST(:ids AS bigint[]))
              AND match_date BETWEEN :first_day AND :last_day
              AND (source = 'tennismylife' OR aces IS NOT NULL OR double_faults IS NOT NULL)
            ORDER BY id
        """),
        {"ids": list(player_ids), "first_day": first_day, "last_day": last_day},
    )
    return [
        ServeBoxRow(
            r["player_id"], r["source"], r["match_date"], r["opponent_name"], r["fetched_at"], r["id"],
            ServePoints(r["service_points"], r["first_serves_in"],
                        r["first_serve_points_won"], r["second_serve_points_won"])
            if r["service_points"] is not None else None,
            r["has_stats"],
        )
        for r in rows.mappings().all()
    ]


async def get_fingerprints(db: AsyncSession, first_day: date, last_day: date) -> list[Fingerprint]:
    """Row count and a hash of every stored value per source. `id` and `fetched_at` are left out."""
    rows = await db.execute(
        text("""
            SELECT source, COUNT(*) AS rows, COUNT(service_points) AS serve_rows,
                   md5(string_agg(md5(ROW(
                       player_id, source_match_key, match_date, surface, result, aces, double_faults, service_games,
                       break_points_faced, break_points_saved, break_chances_created, break_points_converted,
                       opponent_name, round, tournament, score,
                       service_points, first_serves_in, first_serve_points_won, second_serve_points_won
                   )::text), '' ORDER BY player_id, source_match_key)) AS digest
            FROM player_match_stats
            WHERE match_date BETWEEN :first_day AND :last_day
            GROUP BY source
            ORDER BY source
        """),
        {"first_day": first_day, "last_day": last_day},
    )
    return [Fingerprint(**dict(r)) for r in rows.mappings().all()]
