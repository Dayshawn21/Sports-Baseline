import asyncio
from collections.abc import Sequence
from pathlib import Path

import pytest

from app.config import Settings
from app.core.doc_chunks import CORPUS, ChunkKey, DocChunk, HashedChunk
from app.ingest import doc_chunks as ingest
from app.ingest.doc_chunks import IngestSummary, load_corpus, sync
from app.services.ask.embeddings import EmbeddingError, Embeddings

SETTINGS = Settings(database_url="postgresql://localhost/ci", _env_file=None, voyage_api_key="test")


class FakeStore:
    def __init__(self) -> None:
        self.rows: dict[ChunkKey, str] = {}
        self.writes = 0

    async def load_hashes(self) -> dict[ChunkKey, str]:
        return dict(self.rows)

    async def write(
        self, chunks: Sequence[HashedChunk], vectors: Sequence[Sequence[float]], stale: Sequence[ChunkKey],
    ) -> int:
        assert len(chunks) == len(vectors)
        self.writes += 1
        self.rows.update({hashed.chunk.key: hashed.content_hash for hashed in chunks})
        for key in stale:
            del self.rows[key]
        return len(stale)


class FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def __call__(self, texts: Sequence[str]) -> Embeddings:
        self.calls.append(list(texts))
        return Embeddings(tuple((0.1,) * 1024 for _ in texts), 7 * len(texts))


def run(chunks: list[DocChunk], store: FakeStore, embedder: FakeEmbedder, dry_run: bool = False) -> IngestSummary:
    return asyncio.run(sync(chunks, store, embedder, SETTINGS, dry_run=dry_run))


def corpus(**texts: str) -> list[DocChunk]:
    return [DocChunk("docs/glossary.md", heading, 0, body) for heading, body in texts.items()]


def test_a_first_run_embeds_and_stores_every_chunk():
    store, embedder = FakeStore(), FakeEmbedder()
    summary = run(corpus(Edge="a", CLV="b"), store, embedder)
    assert (summary.chunks, summary.embedded, summary.unchanged, summary.deleted) == (2, 2, 0, 0)
    assert summary.tokens == 14 and summary.cost_usd == pytest.approx(14 * 0.06 / 1_000_000)
    assert embedder.calls == [["docs/glossary.md > Edge\n\na", "docs/glossary.md > CLV\n\nb"]]
    assert len(store.rows) == 2


def test_a_rerun_embeds_nothing_and_calls_voyage_zero_times():
    store, embedder = FakeStore(), FakeEmbedder()
    run(corpus(Edge="a", CLV="b"), store, embedder)
    summary = run(corpus(Edge="a", CLV="b"), store, embedder)
    assert (summary.embedded, summary.unchanged, summary.deleted, summary.tokens) == (0, 2, 0, 0)
    assert len(embedder.calls) == 1


def test_a_changed_section_is_the_only_one_sent():
    store, embedder = FakeStore(), FakeEmbedder()
    run(corpus(Edge="a", CLV="b"), store, embedder)
    summary = run(corpus(Edge="a", CLV="b, revised"), store, embedder)
    assert summary.embedded == 1 and embedder.calls[-1] == ["docs/glossary.md > CLV\n\nb, revised"]


def test_a_deleted_section_is_removed():
    store, embedder = FakeStore(), FakeEmbedder()
    run(corpus(Edge="a", CLV="b"), store, embedder)
    summary = run(corpus(Edge="a"), store, embedder)
    assert summary.deleted == 1 and list(store.rows) == [("docs/glossary.md", "Edge", 0)]


def test_a_dry_run_never_embeds_or_writes():
    store, embedder = FakeStore(), FakeEmbedder()
    summary = run(corpus(Edge="a", CLV="b"), store, embedder, dry_run=True)
    assert (summary.embedded, summary.dry_run, summary.tokens) == (2, True, 0)
    assert embedder.calls == [] and store.writes == 0
    assert "no Voyage call made" in str(summary)


def test_load_corpus_reads_every_corpus_file():
    sources = {chunk.source for chunk in load_corpus()}
    assert sources == set(CORPUS)


def test_a_missing_corpus_file_stops_before_anything_is_deleted(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "glossary.md").write_text("## Edge\n\nBody.", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="blueprint/context/findings.md is missing"):
        load_corpus(tmp_path)


def test_a_real_run_without_a_key_fails_before_reading_anything(monkeypatch: pytest.MonkeyPatch):
    def no_read(*args: object) -> list[DocChunk]:
        raise AssertionError("corpus read before the key check")

    monkeypatch.setattr(ingest, "load_corpus", no_read)
    no_key = Settings(database_url="postgresql://localhost/ci", _env_file=None, voyage_api_key="")
    with pytest.raises(EmbeddingError, match="VOYAGE_API_KEY is not set"):
        asyncio.run(ingest.run(no_key, dry_run=False))
