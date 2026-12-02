"""Allow `pinnodds` as a `sport_game_odds` provider, for soccer's Pinnacle prices (item 23c).

Revision ID: 0061
Revises: 0060
"""
from alembic import op

revision: str = "0061"
down_revision: str = "0060"
branch_labels: None = None
depends_on: None = None

_TABLE = "sport_game_odds"
_PROVIDER_CHECK = "ck_sport_game_odds_provider"


def upgrade() -> None:
    op.drop_constraint(_PROVIDER_CHECK, _TABLE, type_="check")
    op.create_check_constraint(
        _PROVIDER_CHECK, _TABLE, "provider IN ('the_odds_api_us', 'the_odds_api_eu', 'odds_api_io', 'pinnodds')",
    )


def downgrade() -> None:
    # The narrower check would fail on stored pinnodds rows; refuse rather than delete them.
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM sport_game_odds WHERE provider = 'pinnodds') THEN "
        "RAISE EXCEPTION 'pinnodds rows exist; downgrade refused'; END IF; END $$"
    )
    op.drop_constraint(_PROVIDER_CHECK, _TABLE, type_="check")
    op.create_check_constraint(
        _PROVIDER_CHECK, _TABLE, "provider IN ('the_odds_api_us', 'the_odds_api_eu', 'odds_api_io')",
    )
