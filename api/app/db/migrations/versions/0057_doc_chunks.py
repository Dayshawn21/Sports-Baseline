"""Ask Lineform retrieval: pgvector and the `doc_chunks` table (71b).

One row per heading chunk of the retrieval corpus, embedded with Voyage
`voyage-4` at 1,024 dimensions. `(source, heading, chunk_index)` is the key the
ingest syncs on and the pair the retrieval evals name.

The HNSW cosine index is not needed for speed today: at about 70 rows an exact
scan takes well under a millisecond, and the planner will likely ignore the
index. It is kept so the table can grow without a second migration. HNSW is
approximate, so at scale its recall should be checked against an exact scan.

The downgrade drops the table and leaves the `vector` extension, which is
harmless unused and may be shared by later tables.

Revision ID: 0057
Revises: 0056
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0057"
down_revision: Union[str, Sequence[str], None] = "0056"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("""
        CREATE TABLE doc_chunks (
            id bigserial PRIMARY KEY,
            source text NOT NULL,
            heading text NOT NULL,
            chunk_index integer NOT NULL CHECK (chunk_index >= 0),
            text text NOT NULL,
            content_hash text NOT NULL,
            embedding vector(1024) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_doc_chunks_key UNIQUE (source, heading, chunk_index)
        )
    """)
    op.execute("CREATE INDEX idx_doc_chunks_embedding ON doc_chunks USING hnsw (embedding vector_cosine_ops)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS doc_chunks")
