"""SQL for `doc_chunks`, the embedded retrieval corpus (71b)."""
from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ask_docs import DocHit
from app.core.doc_chunks import ChunkKey, HashedChunk, vector_literal


async def load_hashes(db: AsyncSession) -> dict[ChunkKey, str]:
    rows = (await db.execute(text(
        "SELECT source, heading, chunk_index, content_hash FROM doc_chunks"
    ))).all()
    return {(row.source, row.heading, row.chunk_index): row.content_hash for row in rows}


async def count_chunks(db: AsyncSession) -> int:
    return (await db.execute(text("SELECT count(*) FROM doc_chunks"))).scalar_one()


async def upsert_chunks(
    db: AsyncSession, chunks: Sequence[HashedChunk], vectors: Sequence[Sequence[float]],
) -> None:
    """`created_at` is reset on every write, so it records when the stored
    vector was made."""
    if len(chunks) != len(vectors):
        raise ValueError("one vector per chunk")
    if not chunks:
        return
    await db.execute(text("""
        INSERT INTO doc_chunks (source, heading, chunk_index, text, content_hash, embedding)
        VALUES (:source, :heading, :chunk_index, :text, :content_hash, CAST(:embedding AS vector))
        ON CONFLICT (source, heading, chunk_index) DO UPDATE SET
            text = EXCLUDED.text, content_hash = EXCLUDED.content_hash,
            embedding = EXCLUDED.embedding, created_at = now()
    """), [
        {
            "source": hashed.chunk.source, "heading": hashed.chunk.heading,
            "chunk_index": hashed.chunk.chunk_index, "text": hashed.chunk.text,
            "content_hash": hashed.content_hash, "embedding": vector_literal(vector),
        }
        for hashed, vector in zip(chunks, vectors)
    ])


async def delete_keys(db: AsyncSession, keys: Sequence[ChunkKey]) -> int:
    if not keys:
        return 0
    result = await db.execute(text("""
        DELETE FROM doc_chunks d
        USING unnest(CAST(:sources AS text[]), CAST(:headings AS text[]), CAST(:indexes AS integer[]))
            AS k(source, heading, chunk_index)
        WHERE d.source = k.source AND d.heading = k.heading AND d.chunk_index = k.chunk_index
    """), {
        "sources": [key[0] for key in keys],
        "headings": [key[1] for key in keys],
        "indexes": [key[2] for key in keys],
    })
    return result.rowcount


async def nearest_chunks(db: AsyncSession, vector: Sequence[float], limit: int = 4) -> list[DocHit]:
    """The `limit` chunks closest to `vector` by cosine distance (`<=>`)."""
    rows = (await db.execute(text("""
        SELECT source, heading, chunk_index, text, embedding <=> CAST(:query AS vector) AS distance
        FROM doc_chunks
        ORDER BY distance
        LIMIT :limit
    """), {"query": vector_literal(vector), "limit": limit})).all()
    return [DocHit(row.source, row.heading, row.chunk_index, row.text, float(row.distance)) for row in rows]
