from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.box_score_join import (
    WINDOW_AFTER,
    WINDOW_BEFORE,
    BoxScoreCandidate,
    JoinResult,
    join_box_score,
    winner_first,
    _facts,
)
from app.core.tennismylife import ServePoints, StoredServePoints


@dataclass(frozen=True)
class PlayerMatchStat:
    player_id: int
    source_match_key: str
    match_date: date
    surface: Optional[str]
    result: Optional[str]
    aces: Optional[int]
    double_faults: Optional[int]
    service_games: Optional[int]
    break_points_faced: Optional[int]
    break_points_saved: Optional[int]
    break_chances_created: Optional[int]
    break_points_converted: Optional[int]
    opponent_name: Optional[str] = None
    round: Optional[str] = None
    tournament: Optional[str] = None
    score: Optional[str] = None
    serve: ServePoints | None = None


async def upsert_player_match_stats(
    db: AsyncSession, stats: list[PlayerMatchStat], *, source: str = "tennisabstract",
) -> None:
    """Store player-oriented raw match statistics without duplicating a source row."""
    if not stats:
        return
    await db.execute(
        text(
            """
            INSERT INTO player_match_stats (
                player_id, source, source_match_key, match_date, surface, result,
                aces, double_faults, service_games, break_points_faced,
                break_points_saved, break_chances_created, break_points_converted,
                opponent_name, round, tournament, score,
                service_points, first_serves_in, first_serve_points_won, second_serve_points_won,
                fetched_at
            ) VALUES (
                :player_id, :source, :source_match_key, :match_date, :surface, :result,
                :aces, :double_faults, :service_games, :break_points_faced,
                :break_points_saved, :break_chances_created, :break_points_converted,
                :opponent_name, :round, :tournament, :score,
                :service_points, :first_serves_in, :first_serve_points_won, :second_serve_points_won,
                now()
            )
            ON CONFLICT ON CONSTRAINT uq_player_match_stats_source DO UPDATE SET
                -- One row now lives through placeholder, score-only and full stats, and
                -- TennisAbstract never retracts what it published: a blank never erases.
                match_date = EXCLUDED.match_date,
                surface = COALESCE(EXCLUDED.surface, player_match_stats.surface),
                result = COALESCE(EXCLUDED.result, player_match_stats.result),
                aces = COALESCE(EXCLUDED.aces, player_match_stats.aces),
                double_faults = COALESCE(EXCLUDED.double_faults, player_match_stats.double_faults),
                service_games = COALESCE(EXCLUDED.service_games, player_match_stats.service_games),
                break_points_faced = COALESCE(EXCLUDED.break_points_faced, player_match_stats.break_points_faced),
                break_points_saved = COALESCE(EXCLUDED.break_points_saved, player_match_stats.break_points_saved),
                break_chances_created = COALESCE(EXCLUDED.break_chances_created, player_match_stats.break_chances_created),
                break_points_converted = COALESCE(EXCLUDED.break_points_converted, player_match_stats.break_points_converted),
                opponent_name = EXCLUDED.opponent_name,
                round = EXCLUDED.round,
                tournament = EXCLUDED.tournament,
                score = COALESCE(EXCLUDED.score, player_match_stats.score),
                service_points = COALESCE(EXCLUDED.service_points, player_match_stats.service_points),
                first_serves_in = COALESCE(EXCLUDED.first_serves_in, player_match_stats.first_serves_in),
                first_serve_points_won = COALESCE(
                    EXCLUDED.first_serve_points_won, player_match_stats.first_serve_points_won),
                second_serve_points_won = COALESCE(
                    EXCLUDED.second_serve_points_won, player_match_stats.second_serve_points_won),
                fetched_at = now()
            """
        ),
        [
            {
                "player_id": stat.player_id,
                "source": source,
                "source_match_key": stat.source_match_key,
                "match_date": stat.match_date,
                "surface": stat.surface,
                "result": stat.result,
                "aces": stat.aces,
                "double_faults": stat.double_faults,
                "service_games": stat.service_games,
                "break_points_faced": stat.break_points_faced,
                "break_points_saved": stat.break_points_saved,
                "break_chances_created": stat.break_chances_created,
                "break_points_converted": stat.break_points_converted,
                "opponent_name": stat.opponent_name,
                "round": stat.round,
                "tournament": stat.tournament,
                "score": stat.score,
                "service_points": stat.serve.service_points if stat.serve else None,
                "first_serves_in": stat.serve.first_serves_in if stat.serve else None,
                "first_serve_points_won": stat.serve.first_serve_points_won if stat.serve else None,
                "second_serve_points_won": stat.serve.second_serve_points_won if stat.serve else None,
            }
            for stat in stats
        ],
    )


@dataclass(frozen=True)
class BoxScoreContext:
    """What join_box_score needs for one player in one settled match."""

    match_date: date
    result: str
    opponent_name: str
    match_score_winner_first: str | None
    candidates: list[BoxScoreCandidate] = field(default_factory=list)

    def join(self) -> JoinResult:
        return join_box_score(
            self.match_date, self.result, self.opponent_name, self.match_score_winner_first, self.candidates,
        )


def group_candidate_rows(rows: list[dict]) -> dict[tuple[int, int], BoxScoreContext]:
    """One context per (player, match); a pair with no box score in the window keeps an empty list."""
    grouped: dict[tuple[int, int], BoxScoreContext] = {}
    for row in rows:
        key = (row["player_id"], row["match_id"])
        if key not in grouped:
            grouped[key] = BoxScoreContext(
                match_date=row["match_date"],
                result=row["result"],
                opponent_name=row["opponent_name"],
                match_score_winner_first=winner_first(row["match_score"], row["p1_won"]),
            )
        if row["stats_id"] is not None:
            grouped[key].candidates.append(BoxScoreCandidate(
                stats_id=row["stats_id"],
                match_date=row["stats_date"],
                result=row["stats_result"],
                opponent_name=row["stats_opponent_name"],
                score=row["stats_score"],
                aces=row["aces"],
                double_faults=row["double_faults"],
                break_points_converted=row["break_points_converted"],
                break_chances_created=row["break_chances_created"],
                break_points_faced=row.get("break_points_faced"),
                break_points_saved=row.get("break_points_saved"),
                source=row["source"],
            ))
    return grouped


async def get_box_score_candidates(
    db: AsyncSession, pairs: list[tuple[int, int]],
    *, sources: tuple[str, ...] = ("tennisabstract",),
) -> dict[tuple[int, int], BoxScoreContext]:
    """Every box score a settled (player, match) pair could belong to, with the match's own facts.

    The window is wide on purpose; join_box_score narrows it by opponent and score.
    Readers must explicitly opt in to sources beyond TennisAbstract.
    """
    if not pairs:
        return {}
    rows = await db.execute(
        text("""
            WITH pairs AS (
                SELECT * FROM unnest(CAST(:player_ids AS bigint[]), CAST(:match_ids AS bigint[]))
                    AS t(player_id, match_id)
            )
            SELECT
                pr.player_id, pr.match_id, m.match_date, m.score AS match_score,
                (m.winner_id = m.p1_id) AS p1_won,
                CASE WHEN m.winner_id = pr.player_id THEN 'W' ELSE 'L' END AS result,
                opp.name AS opponent_name,
                s.id AS stats_id, s.source, s.match_date AS stats_date, s.result AS stats_result,
                s.opponent_name AS stats_opponent_name, s.score AS stats_score,
                s.aces, s.double_faults, s.break_points_converted, s.break_chances_created,
                s.break_points_faced, s.break_points_saved
            FROM pairs pr
            JOIN matches m ON m.id = pr.match_id AND m.winner_id IS NOT NULL
            JOIN players opp ON opp.id = CASE WHEN m.p1_id = pr.player_id THEN m.p2_id ELSE m.p1_id END
            LEFT JOIN player_match_stats s
              ON s.player_id = pr.player_id
             AND s.source = ANY(:sources)
             AND s.match_date BETWEEN m.match_date - CAST(:days_before AS int)
                                  AND m.match_date + CAST(:days_after AS int)
            ORDER BY pr.player_id, pr.match_id, s.id
        """),
        {
            "player_ids": [player_id for player_id, _ in pairs],
            "match_ids": [match_id for _, match_id in pairs],
            "sources": list(sources),
            "days_before": WINDOW_BEFORE.days,
            "days_after": WINDOW_AFTER.days,
        },
    )
    return group_candidate_rows([dict(r) for r in rows.mappings().all()])


async def get_serve_points(
    db: AsyncSession, pairs: list[tuple[int, int]],
) -> dict[tuple[int, int], StoredServePoints]:
    """TennisMyLife serve points per settled (player, match), for research only.

    Kept apart from the shared join, which prefers the TennisAbstract row and would hide them.
    A pair without a proven box score, or whose box score has no serve points, is left out.
    So is one whose stored copies disagree: nothing says which copy is right.
    """
    contexts = await get_box_score_candidates(db, pairs, sources=("tennismylife",))
    joined = {pair: copies for pair, context in contexts.items() if (copies := _joined_copies(context))}
    if not joined:
        return {}
    rows = await db.execute(
        text("""
            SELECT id, source, service_points, first_serves_in, first_serve_points_won, second_serve_points_won
            FROM player_match_stats
            WHERE id = ANY(CAST(:ids AS bigint[])) AND service_points IS NOT NULL
        """),
        {"ids": sorted({stats_id for copies in joined.values() for stats_id in copies})},
    )
    stored = {
        r["id"]: (r["source"], ServePoints(
            r["service_points"], r["first_serves_in"], r["first_serve_points_won"], r["second_serve_points_won"],
        ))
        for r in rows.mappings().all()
    }
    found: dict[tuple[int, int], StoredServePoints] = {}
    for pair, copies in joined.items():
        with_serve = [stats_id for stats_id in copies if stats_id in stored]
        if len({stored[stats_id][1] for stats_id in with_serve}) == 1:
            source, points = stored[with_serve[0]]
            found[pair] = StoredServePoints(with_serve[0], points, source, tuple(with_serve))
    return found


def _joined_copies(context: BoxScoreContext) -> list[int]:
    """The joined row first, then the rows the shared join treats as the same box score.

    One match can sit under two source keys, and the two can spell the opponent differently.
    """
    joined = context.join().candidate
    if joined is None:
        return []
    copies = [
        c.stats_id for c in context.candidates
        if c.stats_id != joined.stats_id and _facts(c) == _facts(joined)
        and replace(context, candidates=[c]).join().candidate is not None
    ]
    return [joined.stats_id, *sorted(copies)]
