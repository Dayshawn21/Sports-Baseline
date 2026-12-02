import importlib.util
from io import StringIO
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations


def _offline_sql(direction: str) -> str:
    path = Path(__file__).parents[1] / "app/db/migrations/versions/0059_sport_game_odds_three_way.py"
    spec = importlib.util.spec_from_file_location("migration_0059", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert (migration.revision, migration.down_revision) == ("0059", "0058")
    buffer = StringIO()
    context = MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": buffer})
    with Operations.context(context):
        getattr(migration, direction)()
    return buffer.getvalue()


def test_upgrade_adds_nullable_draw_columns_and_admits_the_three_way_moneyline() -> None:
    sql = _offline_sql("upgrade")
    assert "ADD COLUMN draw_odds INTEGER" in sql
    assert "ADD COLUMN draw_market_prob FLOAT" in sql
    assert "INTEGER NOT NULL" not in sql and "FLOAT NOT NULL" not in sql
    assert "DROP CONSTRAINT ck_sport_game_odds_market" in sql
    assert "CHECK (market IN ('moneyline', 'spread', 'total', 'moneyline_3way'))" in sql
    assert ("CHECK ((market = 'moneyline_3way') = (draw_odds IS NOT NULL) "
            "AND (draw_odds IS NULL) = (draw_market_prob IS NULL) "
            "AND (market <> 'moneyline_3way' OR line IS NULL))") in sql
    assert "UPDATE" not in sql and "DELETE" not in sql


def test_downgrade_refuses_three_way_rows_before_dropping_anything() -> None:
    sql = _offline_sql("downgrade")
    refuse = sql.index("RAISE EXCEPTION")
    assert refuse < sql.index("DROP CONSTRAINT ck_sport_game_odds_draw_fields")
    assert refuse < sql.index("DROP COLUMN draw_odds")
    assert "CHECK (market IN ('moneyline', 'spread', 'total'))" in sql
    assert "DELETE" not in sql
