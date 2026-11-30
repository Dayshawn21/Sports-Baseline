"""Embed the Ask Lineform retrieval corpus into `doc_chunks` (71b).

Run by hand after a corpus file changes. Only new or changed chunks are sent to
Voyage, and chunks the corpus no longer produces are deleted, so a rerun with
no edits embeds nothing. `--dry-run` reads the table and prints the plan
without calling Voyage. A missing corpus file stops the run: treating it as
removed would delete its stored chunks.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.doc_chunks import CORPUS, ChunkKey, DocChunk, HashedChunk, chunk_markdown, embedding_input, plan_sync
from app.services.ask.embeddings import EmbeddingError, Embeddings, embed

REPO_ROOT = Path(__file__).resolve().parents[3]

Embedder = Callable[[Sequence[str]], Awaitable[Embeddings]]


class ChunkStore(Protocol):
    async def load_hashes(self) -> dict[ChunkKey, str]: ...

    async def write(
        self, chunks: Sequence[HashedChunk], vectors: Sequence[Sequence[float]], stale: Sequence[ChunkKey],
    ) -> int: ...


@dataclass(frozen=True)
class IngestSummary:
    chunks: int
    unchanged: int
    embedded: int
    deleted: int
    tokens: int
    cost_usd: float
    dry_run: bool

    def __str__(self) -> str:
        if self.dry_run:
            return (f"doc_chunks dry run: {self.chunks} chunks, {self.unchanged} unchanged, "
                    f"{self.embedded} to embed, {self.deleted} to delete; no Voyage call made")
        return (f"doc_chunks: {self.chunks} chunks, {self.unchanged} unchanged, {self.embedded} embedded, "
                f"{self.deleted} deleted; {self.tokens} tokens, about ${self.cost_usd:.6f}")


def load_corpus(root: Path = REPO_ROOT) -> list[DocChunk]:
    chunks: list[DocChunk] = []
    for source in CORPUS:
        path = root / source
        if not path.is_file():
            raise FileNotFoundError(f"corpus file {source} is missing; nothing was changed")
        chunks.extend(chunk_markdown(source, path.read_text(encoding="utf-8")))
    return chunks


async def sync(
    chunks: Sequence[DocChunk], store: ChunkStore, embedder: Embedder, settings: Settings, *, dry_run: bool,
) -> IngestSummary:
    plan = plan_sync(await store.load_hashes(), chunks, settings.voyage_model, settings.voyage_dimensions)
    if dry_run:
        return IngestSummary(len(chunks), plan.unchanged, len(plan.to_embed), len(plan.stale), 0, 0.0, True)
    result = Embeddings((), 0)
    if plan.to_embed:
        result = await embedder([embedding_input(hashed.chunk) for hashed in plan.to_embed])
    deleted = await store.write(plan.to_embed, result.vectors, plan.stale)
    cost = result.total_tokens * settings.voyage_price_per_mtok / 1_000_000
    return IngestSummary(len(chunks), plan.unchanged, len(plan.to_embed), deleted, result.total_tokens, cost, False)


class SqlChunkStore:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def load_hashes(self) -> dict[ChunkKey, str]:
        from app.repositories import doc_chunks as repo

        hashes = await repo.load_hashes(self.db)
        # End the read so no transaction stays open across the Voyage call; Neon
        # drops a session left idle in a transaction.
        await self.db.rollback()
        return hashes

    async def write(
        self, chunks: Sequence[HashedChunk], vectors: Sequence[Sequence[float]], stale: Sequence[ChunkKey],
    ) -> int:
        from app.repositories import doc_chunks as repo

        try:
            await repo.upsert_chunks(self.db, chunks, vectors)
            deleted = await repo.delete_keys(self.db, stale)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return deleted


async def run(settings: Settings, dry_run: bool) -> IngestSummary:
    from app.db.pool import SessionLocal

    if not dry_run and not settings.voyage_api_key:
        raise EmbeddingError("VOYAGE_API_KEY is not set")
    chunks = load_corpus()
    async with httpx.AsyncClient() as client, SessionLocal() as db:
        async def embedder(texts: Sequence[str]) -> Embeddings:
            return await embed(texts, "document", settings=settings, client=client)

        return await sync(chunks, SqlChunkStore(db), embedder, settings, dry_run=dry_run)


async def _main() -> None:
    from app.config import settings

    parser = argparse.ArgumentParser(description="Embed the Ask Lineform retrieval corpus into doc_chunks")
    parser.add_argument("--dry-run", action="store_true", help="print the plan without calling Voyage or writing")
    args = parser.parse_args()
    try:
        print(await run(settings, args.dry_run))
    except (EmbeddingError, FileNotFoundError, SQLAlchemyError, ValueError) as exc:
        print(f"doc_chunks ingest failed ({type(exc).__name__}: {exc})", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
