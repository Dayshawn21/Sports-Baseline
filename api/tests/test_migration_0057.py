import importlib.util
from io import StringIO
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.config import Settings


def _offline_sql(direction: str) -> str:
    path = Path(__file__).parents[1] / "app/db/migrations/versions/0057_doc_chunks.py"
    spec = importlib.util.spec_from_file_location("migration_0057", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert (migration.revision, migration.down_revision) == ("0057", "0056")
    buffer = StringIO()
    context = MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": buffer})
    with Operations.context(context):
        getattr(migration, direction)()
    return " ".join(buffer.getvalue().split())


def test_upgrade_adds_the_extension_the_table_and_a_cosine_index() -> None:
    sql = _offline_sql("upgrade")
    assert sql.startswith("CREATE EXTENSION IF NOT EXISTS vector;")
    assert "CREATE TABLE doc_chunks" in sql
    assert "embedding vector(1024) NOT NULL" in sql
    assert "CONSTRAINT uq_doc_chunks_key UNIQUE (source, heading, chunk_index)" in sql
    assert "USING hnsw (embedding vector_cosine_ops);" in sql
    assert "ALTER TABLE" not in sql and "DROP" not in sql


def test_downgrade_drops_only_the_table() -> None:
    assert _offline_sql("downgrade") == "DROP TABLE IF EXISTS doc_chunks;"


def test_the_column_width_matches_the_embedding_setting() -> None:
    settings = Settings(database_url="postgresql://localhost/ci", _env_file=None)
    assert f"vector({settings.voyage_dimensions})" in _offline_sql("upgrade")
