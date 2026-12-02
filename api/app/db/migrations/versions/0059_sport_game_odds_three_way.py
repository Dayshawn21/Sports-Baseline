"""Let `sport_game_odds` store a three-way (home, draw, away) moneyline (item 22).

Two nullable draw columns, filled exactly for `moneyline_3way`, so every
existing two-way row and reader is unchanged. No sport writes the market yet;
soccer (item 23) is its first writer.

Revision ID: 0059
Revises: 0058
"""
import sqlalchemy as sa
from alembic import op

revision: str = "0059"
down_revision: str = "0058"
branch_labels: None = None
depends_on: None = None

_TABLE = "sport_game_odds"
_MARKET_CHECK = "ck_sport_game_odds_market"
_DRAW_CHECK = "ck_sport_game_odds_draw_fields"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("draw_odds", sa.Integer(), nullable=True))
    op.add_column(_TABLE, sa.Column("draw_market_prob", sa.Float(), nullable=True))
    op.drop_constraint(_MARKET_CHECK, _TABLE, type_="check")
    op.create_check_constraint(_MARKET_CHECK, _TABLE, "market IN ('moneyline', 'spread', 'total', 'moneyline_3way')")
    op.create_check_constraint(
        _DRAW_CHECK, _TABLE,
        "(market = 'moneyline_3way') = (draw_odds IS NOT NULL) "
        "AND (draw_odds IS NULL) = (draw_market_prob IS NULL) "
        "AND (market <> 'moneyline_3way' OR line IS NULL)",
    )


def downgrade() -> None:
    # The two-way-only check would fail on three-way rows; refuse rather than delete them.
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM sport_game_odds WHERE market = 'moneyline_3way') THEN "
        "RAISE EXCEPTION 'moneyline_3way rows exist; downgrade refused'; END IF; END $$"
    )
    op.drop_constraint(_DRAW_CHECK, _TABLE, type_="check")
    op.drop_constraint(_MARKET_CHECK, _TABLE, type_="check")
    op.create_check_constraint(_MARKET_CHECK, _TABLE, "market IN ('moneyline', 'spread', 'total')")
    op.drop_column(_TABLE, "draw_market_prob")
    op.drop_column(_TABLE, "draw_odds")
