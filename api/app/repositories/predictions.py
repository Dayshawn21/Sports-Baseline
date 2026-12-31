from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.odds import implied_prob_from_american
from app.core.tennis_grading import is_completed_score
from app.repositories.matches import _BOOK_PRIORITY_SQL, not_a_repeat


async def insert_prediction(
    db: AsyncSession,
    match_id: int,
    model_version: str,
    p1_elo_prob: Optional[float],
    p1_ml_prob: Optional[float],
    p1_market_prob: Optional[float],
    p1_ensemble_prob: Optional[float],
    ensemble_weights: Optional[dict] = None,
    quality_flags: Optional[list[str]] = None,
    feature_snapshot: Optional[dict] = None,
) -> int:
    row = await db.execute(
        text("""
            INSERT INTO predictions
              (match_id, model_version, p1_elo_prob, p1_ml_prob, p1_market_prob,
               p1_ensemble_prob, ensemble_weights, quality_flags, feature_snapshot)
            VALUES
              (:mid, :mv, :elo, :ml, :mkt, :ens,
               CAST(:weights AS jsonb), :flags, CAST(:snap AS jsonb))
            RETURNING id
        """),
        {
            "mid": match_id, "mv": model_version,
            "elo": p1_elo_prob, "ml": p1_ml_prob, "mkt": p1_market_prob, "ens": p1_ensemble_prob,
            "weights": json.dumps(ensemble_weights) if ensemble_weights is not None else None,
            "flags": quality_flags,
            "snap": json.dumps(feature_snapshot) if feature_snapshot is not None else None,
        },
    )
    return row.scalar_one()


async def insert_prediction_shadow(db: AsyncSession, prediction_id: int, model_version: str, p1_prob: float) -> None:
    """A shadow beside a served prediction; never read by a serving path."""
    await db.execute(
        text("""
            INSERT INTO prediction_shadows (prediction_id, model_version, p1_prob)
            VALUES (:pid, :mv, :p)
        """),
        {"pid": prediction_id, "mv": model_version, "p": p1_prob},
    )


@dataclass(frozen=True)
class StoredPrediction:
    """A match's last prediction made before it started, with the moneyline it saw."""
    generated_at: datetime
    model_version: str
    p1_elo_prob: Optional[float]
    p1_ml_prob: Optional[float]
    p1_market_prob: Optional[float]
    p1_ensemble_prob: Optional[float]
    ensemble_weights: dict[str, float]
    quality_flags: list[str]
    p1_odds: Optional[int]
    p2_odds: Optional[int]


async def get_prestart_prediction(
    db: AsyncSession, match_id: int, start_utc: datetime
) -> Optional[StoredPrediction]:
    # The price is the one the prediction saw (as 26a pairs them), not the
    # close: an edge mixing a stored model number with a later price is neither.
    row = await db.execute(
        text("""
            SELECT p.generated_at, p.model_version,
                   p.p1_elo_prob, p.p1_ml_prob, p.p1_market_prob, p.p1_ensemble_prob,
                   p.ensemble_weights, p.quality_flags, op.p1_odds, op.p2_odds
            FROM (
                SELECT *
                FROM predictions
                WHERE match_id = :mid AND generated_at < :start
                ORDER BY generated_at DESC, id DESC
                LIMIT 1
            ) p
            LEFT JOIN LATERAL (
                SELECT p1_odds, p2_odds
                FROM match_odds
                WHERE match_id = :mid AND market = 'moneyline'
                  AND p1_odds IS NOT NULL AND p2_odds IS NOT NULL
                  AND fetched_at <= p.generated_at
                ORDER BY fetched_at DESC, """ + _BOOK_PRIORITY_SQL + """
                LIMIT 1
            ) op ON true
        """),
        {"mid": match_id, "start": start_utc},
    )
    r = row.fetchone()
    if r is None:
        return None
    return StoredPrediction(
        generated_at=r[0], model_version=r[1],
        p1_elo_prob=r[2], p1_ml_prob=r[3], p1_market_prob=r[4], p1_ensemble_prob=r[5],
        ensemble_weights=r[6] or {}, quality_flags=list(r[7] or []),
        p1_odds=r[8], p2_odds=r[9],
    )


@dataclass(frozen=True)
class GradedPrediction:
    """One settled match, its last pre-start prediction, and the market around it.

    Load-bearing: 26c scores historical rows through the same shape and 26d fits
    on it. Every probability is for p1.
    """
    match_id: int
    tour: str
    start_utc: datetime
    generated_at: datetime
    model_version: str
    p1_won: bool
    completed_score: bool
    elo_prob: Optional[float]
    ml_prob: Optional[float]
    market_prob: Optional[float]
    ensemble_prob: Optional[float]
    market_book: Optional[str]
    closing_market_prob: Optional[float]
    served_market_prob: Optional[float]
    """What the forecast itself read; None when it had no price, even if `market_prob` finds one."""


def _devig(p1_odds: Optional[int], p2_odds: Optional[int]) -> Optional[float]:
    if not p1_odds or not p2_odds:
        return None
    return implied_prob_from_american(p1_odds, p2_odds)[0]


def build_graded_prediction(row: dict) -> GradedPrediction:
    return GradedPrediction(
        match_id=row["match_id"],
        tour=row["tour"],
        start_utc=row["start_utc"],
        generated_at=row["generated_at"],
        model_version=row["model_version"],
        p1_won=bool(row["p1_won"]),
        completed_score=is_completed_score(row["score"], row["best_of"] or 3),
        elo_prob=row["elo_prob"],
        ml_prob=row["ml_prob"],
        market_prob=_devig(row["open_p1_odds"], row["open_p2_odds"]),
        ensemble_prob=row["ensemble_prob"],
        market_book=row["market_book"],
        closing_market_prob=_devig(row["close_p1_odds"], row["close_p2_odds"]),
        served_market_prob=row["served_market_prob"],
    )


# Bet365 was stored as betonline.ag until 2026-09-25; a price that changed name
# between the prediction and the start is still the same book.
_SAME_BOOK_KEY = "CASE WHEN LOWER({col}) IN ('betonline.ag', 'betonline') THEN 'bet365' ELSE LOWER({col}) END"


async def get_graded_predictions(db: AsyncSession) -> list[GradedPrediction]:
    """Every settled match with a prediction made before it started.

    The market price at prediction time is re-read from match_odds rather than
    taken from predictions.p1_market_prob: that stored value came from whichever
    book won an arbitrary same-run tie, and a closing price from another book
    would then record a book switch as a market move. Both prices here come from
    one book. The stored value says only whether the forecast had a price.
    """
    rows = await db.execute(
        text("""
            SELECT
                m.id AS match_id, m.tour, m.start_utc, m.score, m.best_of,
                (m.winner_id = m.p1_id) AS p1_won,
                p.generated_at, p.model_version,
                p.p1_elo_prob AS elo_prob, p.p1_ml_prob AS ml_prob, p.p1_ensemble_prob AS ensemble_prob,
                p.p1_market_prob AS served_market_prob,
                op.book AS market_book, op.p1_odds AS open_p1_odds, op.p2_odds AS open_p2_odds,
                cl.p1_odds AS close_p1_odds, cl.p2_odds AS close_p2_odds
            FROM matches m
            JOIN LATERAL (
                SELECT generated_at, model_version, p1_elo_prob, p1_ml_prob, p1_ensemble_prob, p1_market_prob
                FROM predictions
                WHERE match_id = m.id AND generated_at < m.start_utc
                ORDER BY generated_at DESC, id DESC
                LIMIT 1
            ) p ON true
            LEFT JOIN LATERAL (
                SELECT book, p1_odds, p2_odds
                FROM match_odds
                WHERE match_id = m.id AND market = 'moneyline'
                  AND p1_odds IS NOT NULL AND p2_odds IS NOT NULL
                  AND fetched_at <= p.generated_at
                ORDER BY fetched_at DESC, """ + _BOOK_PRIORITY_SQL + """
                LIMIT 1
            ) op ON true
            LEFT JOIN LATERAL (
                SELECT p1_odds, p2_odds
                FROM match_odds
                WHERE match_id = m.id AND market = 'moneyline'
                  AND p1_odds IS NOT NULL AND p2_odds IS NOT NULL
                  AND fetched_at <= m.start_utc
                  AND """ + _SAME_BOOK_KEY.format(col="book") + " = " + _SAME_BOOK_KEY.format(col="op.book") + """
                ORDER BY fetched_at DESC
                LIMIT 1
            ) cl ON true
            WHERE m.status = 'completed' AND m.winner_id IS NOT NULL AND m.start_utc IS NOT NULL
            ORDER BY m.start_utc
        """)
    )
    return [build_graded_prediction(dict(r)) for r in rows.mappings().all()]


async def get_match_ids_with_model_prefix(db: AsyncSession, prefix: str) -> set[int]:
    """Matches with any prediction, pre-start or not, whose model_version starts with prefix."""
    rows = await db.execute(
        text("SELECT DISTINCT match_id FROM predictions WHERE model_version LIKE :pattern"),
        {"pattern": prefix.replace("%", r"\%").replace("_", r"\_") + "%"},
    )
    return {r[0] for r in rows.fetchall()}


@dataclass(frozen=True)
class ShadowCheckRow:
    """A match's last pre-start served prediction and its shadow, with no result field.

    The 66a forward check counts these before any outcome is read.
    """
    match_id: int
    tour: str
    start_utc: datetime
    status: str
    served_version: str
    ensemble_prob: Optional[float]
    market_prob: Optional[float]
    shadow_prob: Optional[float]


@dataclass(frozen=True)
class MatchResult:
    p1_won: Optional[bool]
    completed_score: bool


async def get_first_shadow_at(db: AsyncSession, version_suffix: str) -> Optional[datetime]:
    row = await db.execute(
        text("SELECT min(created_at) FROM prediction_shadows WHERE right(model_version, :n) = :suffix"),
        {"n": len(version_suffix), "suffix": version_suffix},
    )
    return row.scalar_one()


async def get_shadow_check_rows(db: AsyncSession, since: datetime, version_suffix: str) -> list[ShadowCheckRow]:
    """Counts only: selects no winner, score or closing price."""
    rows = await db.execute(
        text("""
            SELECT m.id, m.tour, m.start_utc, m.status,
                   p.model_version, p.p1_ensemble_prob, p.p1_market_prob, s.p1_prob
            FROM matches m
            JOIN LATERAL (
                SELECT id, model_version, p1_ensemble_prob, p1_market_prob
                FROM predictions
                WHERE match_id = m.id AND generated_at < m.start_utc
                ORDER BY generated_at DESC, id DESC
                LIMIT 1
            ) p ON true
            LEFT JOIN prediction_shadows s
              ON s.prediction_id = p.id AND s.model_version = p.model_version || :suffix
            WHERE m.start_utc >= :since
            ORDER BY m.start_utc, m.id
        """),
        {"since": since, "suffix": version_suffix},
    )
    return [ShadowCheckRow(*r) for r in rows.fetchall()]


@dataclass(frozen=True)
class ServedCheckRow(ShadowCheckRow):
    """A match for the WTA market-only check. It needs no shadow: both forecasts are stored."""
    repeat: bool = False
    """Another copy of a match already stored, so it must not count twice."""


async def get_served_check_rows(db: AsyncSession, tour: str, since: datetime) -> list[ServedCheckRow]:
    """Counts only: returns no winner, score or closing price."""
    rows = await db.execute(
        text(f"""
            SELECT m.id, m.tour, m.start_utc, m.status,
                   p.model_version, p.p1_ensemble_prob, p.p1_market_prob, NULL,
                   NOT ({not_a_repeat("m")})
            FROM matches m
            JOIN LATERAL (
                SELECT model_version, p1_ensemble_prob, p1_market_prob
                FROM predictions
                WHERE match_id = m.id AND generated_at < m.start_utc
                ORDER BY generated_at DESC, id DESC
                LIMIT 1
            ) p ON true
            WHERE m.tour = :tour AND m.start_utc >= :since
            ORDER BY m.start_utc, m.id
        """),
        {"tour": tour, "since": since},
    )
    return [ServedCheckRow(*r) for r in rows.fetchall()]


async def get_finished_flags(db: AsyncSession, match_ids: list[int]) -> dict[int, bool]:
    """Whether each match with a winner was played to the end. The score and winner stay here."""
    rows = await db.execute(
        text("SELECT id, score, best_of FROM matches WHERE id = ANY(:ids) AND winner_id IS NOT NULL"),
        {"ids": match_ids},
    )
    return {r[0]: is_completed_score(r[1], r[2] or 3) for r in rows.fetchall()}


async def get_closing_market_probs(db: AsyncSession, match_ids: list[int]) -> dict[int, float]:
    """The last pre-start price, from the book quoted at the last forecast, as grading pairs them.

    Reads only the given matches and no result.
    """
    rows = await db.execute(
        text("""
            SELECT m.id, cl.p1_odds, cl.p2_odds
            FROM matches m
            JOIN LATERAL (
                SELECT generated_at
                FROM predictions
                WHERE match_id = m.id AND generated_at < m.start_utc
                ORDER BY generated_at DESC, id DESC
                LIMIT 1
            ) p ON true
            JOIN LATERAL (
                SELECT book
                FROM match_odds
                WHERE match_id = m.id AND market = 'moneyline'
                  AND p1_odds IS NOT NULL AND p2_odds IS NOT NULL
                  AND fetched_at <= p.generated_at
                ORDER BY fetched_at DESC, """ + _BOOK_PRIORITY_SQL + """
                LIMIT 1
            ) op ON true
            JOIN LATERAL (
                SELECT p1_odds, p2_odds
                FROM match_odds
                WHERE match_id = m.id AND market = 'moneyline'
                  AND p1_odds IS NOT NULL AND p2_odds IS NOT NULL
                  AND fetched_at <= m.start_utc
                  AND """ + _SAME_BOOK_KEY.format(col="book") + " = " + _SAME_BOOK_KEY.format(col="op.book") + """
                ORDER BY fetched_at DESC
                LIMIT 1
            ) cl ON true
            WHERE m.id = ANY(:ids)
        """),
        {"ids": match_ids},
    )
    probs = {r[0]: _devig(r[1], r[2]) for r in rows.fetchall()}
    return {match_id: p for match_id, p in probs.items() if p is not None}


@dataclass(frozen=True)
class OwnEloCheckRow:
    """A finished match and its last pre-start prediction, with no result field."""
    match_id: int
    tour: str
    match_date: date
    surface: Optional[str]
    p1_id: int
    p2_id: int
    start_utc: datetime
    generated_at: datetime
    market_prob: Optional[float]
    stored_elo_prob: Optional[float]


async def get_own_elo_check_rows(db: AsyncSession, first: date, last: date) -> list[OwnEloCheckRow]:
    """Selects no winner or score, so counting the own ELO check's sample reads no outcome."""
    rows = await db.execute(
        text(f"""
            SELECT m.id, m.tour, m.match_date, m.surface, m.p1_id, m.p2_id, m.start_utc,
                   p.generated_at, p.p1_market_prob, p.p1_elo_prob
            FROM matches m
            JOIN LATERAL (
                SELECT generated_at, p1_market_prob, p1_elo_prob
                FROM predictions
                WHERE match_id = m.id AND generated_at < m.start_utc
                ORDER BY generated_at DESC, id DESC
                LIMIT 1
            ) p ON true
            WHERE m.status = 'completed' AND m.winner_id IS NOT NULL
              AND m.match_date BETWEEN :first AND :last AND {not_a_repeat("m")}
            ORDER BY m.start_utc, m.id
        """),
        {"first": first, "last": last},
    )
    return [OwnEloCheckRow(*r) for r in rows.fetchall()]


async def get_match_results(db: AsyncSession, match_ids: list[int]) -> dict[int, MatchResult]:
    """Results for a one-time score mode only, read after its sample is fixed."""
    rows = await db.execute(
        text("""
            SELECT id, score, best_of, winner_id, p1_id
            FROM matches
            WHERE id = ANY(:ids)
        """),
        {"ids": match_ids},
    )
    return {
        r[0]: MatchResult(
            p1_won=None if r[3] is None else r[3] == r[4],
            completed_score=is_completed_score(r[1], r[2] or 3),
        )
        for r in rows.fetchall()
    }
