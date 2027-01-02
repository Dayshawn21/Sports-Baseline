"""Keep the serve points TennisMyLife publishes, so an ace total can be split into opportunity and rate.

NULL means not recorded, never zero. TennisAbstract rows leave all four empty.

Revision ID: 0063
Revises: 0062
"""
import sqlalchemy as sa
from alembic import op

revision: str = "0063"
down_revision: str = "0062"
branch_labels: None = None
depends_on: None = None

_TABLE = "player_match_stats"
_COLUMNS = ("service_points", "first_serves_in", "first_serve_points_won", "second_serve_points_won")


def upgrade() -> None:
    for column in _COLUMNS:
        op.add_column(_TABLE, sa.Column(column, sa.SmallInteger, nullable=True))


def downgrade() -> None:
    for column in reversed(_COLUMNS):
        op.drop_column(_TABLE, column)
