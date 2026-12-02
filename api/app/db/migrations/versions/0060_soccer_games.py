"""Register soccer and give each soccer match its league (item 23b).

`competition` is the ESPN league slug (`eng.1`, `esp.1`, `ger.1`, `ita.1`,
`fra.1`). It belongs to the match, not the team, because promotion and
relegation move teams between leagues (23a).

Revision ID: 0060
Revises: 0059
"""
import sqlalchemy as sa
from alembic import op

revision: str = "0060"
down_revision: str = "0059"
branch_labels: None = None
depends_on: None = None

_CHECK = "ck_sport_games_soccer_competition"


def upgrade() -> None:
    op.execute("INSERT INTO sports (code, name) VALUES ('soccer', 'Soccer')")
    op.add_column("sport_games", sa.Column("competition", sa.Text(), nullable=True))
    op.create_check_constraint(_CHECK, "sport_games", "(sport = 'soccer') = (competition IS NOT NULL)")


def downgrade() -> None:
    # Soccer rows must block removal of their sport, never cascade away.
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM sport_games WHERE sport = 'soccer') THEN "
        "RAISE EXCEPTION 'soccer games exist; downgrade refused'; END IF; END $$"
    )
    op.drop_constraint(_CHECK, "sport_games", type_="check")
    op.drop_column("sport_games", "competition")
    op.execute("DELETE FROM sports WHERE code = 'soccer'")
