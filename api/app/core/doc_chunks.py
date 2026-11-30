"""Split the Ask Lineform retrieval corpus into heading chunks (71b).

A chunk's `(source, heading)` pair is the same pair an eval case names in
`expect_sources`, so the heading is kept exactly as written, backticks and all.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

CORPUS = (
    "blueprint/context/findings.md",
    "docs/audit-evidence.md",
    "docs/ask-lineform-study-guide.md",
    "docs/glossary.md",
)
MAX_CHARS = 3000

HEADING = re.compile(r"^(#{1,3}) (.+?)\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


ChunkKey = tuple[str, str, int]


@dataclass(frozen=True)
class DocChunk:
    source: str
    heading: str
    chunk_index: int
    text: str

    @property
    def key(self) -> ChunkKey:
        return (self.source, self.heading, self.chunk_index)


@dataclass(frozen=True)
class HashedChunk:
    chunk: DocChunk
    content_hash: str


@dataclass(frozen=True)
class SyncPlan:
    to_embed: tuple[HashedChunk, ...]
    unchanged: int
    stale: tuple[ChunkKey, ...]


def _sections(source: str, markdown: str) -> list[tuple[str, str]]:
    """`(heading, body)` per `##`/`###` section. Text before the first one is
    headed by the `#` title, or by the source path when the file has none; a
    `#` line after that is body text. Lines inside fenced code never split."""
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    sections: list[tuple[str, list[str]]] = [(source, [])]
    in_fence = False
    for line in lines:
        if FENCE.match(line):
            in_fence = not in_fence
        match = None if in_fence else HEADING.match(line)
        if match and len(match.group(1)) >= 2:
            sections.append((match.group(2), []))
        elif match and len(sections) == 1 and sections[0][0] == source:
            sections[0] = (match.group(2), sections[0][1])
        else:
            sections[-1][1].append(line)
    return [(heading, "\n".join(body).strip()) for heading, body in sections]


def _pack(parts: list[str], separator: str, max_chars: int) -> list[str]:
    """Join consecutive parts while the result fits; every part already fits."""
    pieces: list[str] = []
    current = ""
    for part in parts:
        candidate = f"{current}{separator}{part}" if current else part
        if len(candidate) <= max_chars:
            current = candidate
        else:
            pieces.append(current)
            current = part
    if current:
        pieces.append(current)
    return pieces


def _cut(text: str, max_chars: int) -> list[str]:
    return [text[start:start + max_chars] for start in range(0, len(text), max_chars)]


def _fit_line(line: str, max_chars: int) -> list[str]:
    """A long line (a ledger entry's one-line Resolution) by sentences, cut at
    the cap only when one sentence is over it."""
    if len(line) <= max_chars:
        return [line]
    sentences = [part for sentence in SENTENCE_END.split(line) for part in _cut(sentence, max_chars)]
    return _pack(sentences, " ", max_chars)


def _fit(paragraph: str, max_chars: int) -> list[str]:
    """A paragraph as parts that fit: whole, else by lines, since a bullet list
    has no blank lines."""
    if len(paragraph) <= max_chars:
        return [paragraph]
    lines = [part for line in paragraph.split("\n") for part in _fit_line(line, max_chars)]
    return _pack(lines, "\n", max_chars)


def _pieces(text: str, max_chars: int) -> list[str]:
    """Pack paragraphs into pieces of at most `max_chars`, never splitting a
    paragraph that fits on its own."""
    pieces: list[str] = []
    current = ""
    for paragraph in PARAGRAPH_BREAK.split(text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            pieces.append(current)
        *whole, current = _fit(paragraph, max_chars)
        pieces.extend(whole)
    if current:
        pieces.append(current)
    return pieces


def chunk_markdown(source: str, markdown: str, max_chars: int = MAX_CHARS) -> list[DocChunk]:
    """Chunks in file order. `chunk_index` counts per `(source, heading)`, so a
    repeated heading continues the count instead of colliding."""
    chunks: list[DocChunk] = []
    counts: dict[str, int] = {}
    for heading, body in _sections(source, markdown):
        for piece in _pieces(body, max_chars):
            index = counts.get(heading, 0)
            counts[heading] = index + 1
            chunks.append(DocChunk(source, heading, index, piece))
    return chunks


def embedding_input(chunk: DocChunk) -> str:
    """The text sent to the embedder: the file and heading lead, so a section
    whose body never repeats its topic still embeds near questions about it."""
    return f"{chunk.source} > {chunk.heading}\n\n{chunk.text}"


def content_hash(model: str, dimensions: int, text: str) -> str:
    """Changes when the model, the vector size or the embedded text does, so any
    of them re-embeds the chunk."""
    return hashlib.sha256(f"{model}\n{dimensions}\n{text}".encode("utf-8")).hexdigest()


def plan_sync(
    existing: Mapping[ChunkKey, str], desired: Sequence[DocChunk], model: str, dimensions: int,
) -> SyncPlan:
    """What an ingest must do: embed new or changed chunks, keep the rest, and
    delete stored keys the corpus no longer produces (a removed file included)."""
    keys = [chunk.key for chunk in desired]
    if len(set(keys)) != len(keys):
        raise ValueError("desired chunks repeat a (source, heading, chunk_index) key")
    hashed = [HashedChunk(c, content_hash(model, dimensions, embedding_input(c))) for c in desired]
    to_embed = tuple(h for h in hashed if existing.get(h.chunk.key) != h.content_hash)
    wanted = set(keys)
    stale = tuple(sorted(key for key in existing if key not in wanted))
    return SyncPlan(to_embed=to_embed, unchanged=len(hashed) - len(to_embed), stale=stale)


def vector_literal(vector: Sequence[float]) -> str:
    """pgvector's text form, `[0.1,0.2]`, cast to `vector` in SQL so the app
    needs no pgvector driver package. `repr` keeps every float digit."""
    if not all(math.isfinite(value) for value in vector):
        raise ValueError("vector holds a NaN or infinite value")
    return "[" + ",".join(repr(float(value)) for value in vector) + "]"
