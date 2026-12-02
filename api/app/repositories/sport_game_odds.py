"""The one writer for `sport_game_odds`, shared by every sport and provider."""
from __future__ import annotations

import json
from collections.abc import Collection, Sequence

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_odds import GameMarket
from app.core.odds_providers import PROVIDERS


async def insert_snapshot(
    db: AsyncSession,
    sport: str,
    game_id: int,
    provider: str,
    book: str,
    market: GameMarket,
    *,
    game_types: Sequence[str],
    event_id: int | None = None,
    books: Collection[str] | None = None,
) -> int | None:
    """Append one snapshot, or return None when the game is no longer an unstarted scheduled game.

    The eligibility check runs inside the insert, so a game that starts between
    the fetch and the write never gets a price stamped as pre-game. A scheduled
    game with no stored start (an NFL kickoff not set yet) stays eligible.
    """
    if provider not in PROVIDERS:
        raise ValueError(f"unknown game-odds provider {provider!r}")
    if books is not None and book not in books:
        raise ValueError(f"{sport} odds book {book!r} is not one of {sorted(books)}")
    raw = market.raw_market if event_id is None else {**market.raw_market, "event_id": event_id}
    row = await db.execute(text("""
        INSERT INTO sport_game_odds (
            sport, game_id, provider, book, market, line, first_side, second_side,
            first_odds, second_odds, first_market_prob, second_market_prob,
            draw_odds, draw_market_prob, raw_json, fetched_at
        )
        SELECT :sport, g.id, :provider, :book, :market, :line, :first_side, :second_side,
               :first_odds, :second_odds, :first_market_prob, :second_market_prob,
               :draw_odds, :draw_market_prob,
               CAST(:raw_json AS jsonb), statement_timestamp()
        FROM sport_games g
        WHERE g.id = :game_id AND g.sport = :sport
          AND g.game_type = ANY(:game_types) AND g.status = 'scheduled'
          AND (g.start_utc IS NULL OR g.start_utc > statement_timestamp())
        RETURNING id
    """), {
        "sport": sport, "game_id": game_id, "provider": provider, "book": book,
        "game_types": list(game_types), "market": market.market, "line": market.line,
        "first_side": market.first_side, "second_side": market.second_side,
        "first_odds": market.first_odds, "second_odds": market.second_odds,
        "first_market_prob": market.first_market_prob, "second_market_prob": market.second_market_prob,
        "draw_odds": market.draw_odds, "draw_market_prob": market.draw_market_prob,
        "raw_json": json.dumps(raw, allow_nan=False),
    })
    return row.scalar_one_or_none()
