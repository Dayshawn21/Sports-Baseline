"""Shape `search_docs` hits into tool rows (71c).

Doc chunks have no Lineform page, so a row's `url` is null and the model cites
its source and heading as plain text. `source` and `heading` are passed through
exactly as stored, since 71d's recall@4 compares them with the eval cases.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.core.ask_results import Row
from app.core.doc_chunks import DocChunk

# Calibrated 2026-11-29 (71c step 6) on 20 probes written for it, none an eval
# case: on-topic nearest distances 0.336-0.520, off-topic 0.628-0.786. 0.57 is
# about the middle of the gap; recorded in the 71c spec with every distance.
# Rechecked on 60 probes with terse ones (fix/ask-docs-threshold): terse on- and
# off-topic overlap and no margin rule separates them, so it stays, and
# search_docs asks the model for full-sentence queries instead.
MAX_DISTANCE = 0.57

NOTHING_CLOSE = "Nothing in Lineform's docs is close to this question; say the docs do not cover it."
DOCS_EMPTY = "Lineform's docs are not loaded, so they could not be searched."


@dataclass(frozen=True)
class DocHit:
    source: str
    heading: str
    chunk_index: int
    text: str
    distance: float


def docs_result(hits: Sequence[DocHit], max_distance: float) -> tuple[list[Row], str | None]:
    """All hits when the closest is within `max_distance` (cosine distance,
    0 = same direction), otherwise none and a note the model passes on."""
    if not hits:
        return [], DOCS_EMPTY
    if min(hit.distance for hit in hits) > max_distance:
        return [], NOTHING_CLOSE
    rows: list[Row] = [
        {
            "source": hit.source, "heading": hit.heading, "text": hit.text,
            "distance": round(hit.distance, 3), "url": None, "signal": "none",
        }
        for hit in sorted(hits, key=lambda hit: hit.distance)
    ]
    return rows, None


# Mirrors the search_docs prompt section, so the comparison changes only how
# the docs arrive, not what the model is told to do with them.
FULL_CONTEXT_INTRO = """
Lineform's docs (complete)
- Below is every section of Lineform's written docs: what betting terms mean and how Lineform uses them, how Ask \
Lineform works, and Lineform's audit findings. Use them when the user asks how Lineform or its model works or what \
a term means. Never use them for slates, lines, players or track records; the tools hold live data.
- Answer only from these sections. Name each section you use as plain text, as (source, heading), for example \
(docs/ask-lineform-study-guide.md, Per-visitor daily limit). Doc sections have no url, so never link them.
- If no section covers the question, say Lineform's docs do not cover it.
"""


def full_context_prompt(base: str, chunks: Sequence[DocChunk]) -> str:
    """The system prompt with every chunk inlined, each labelled the way
    search_docs rows are cited, for the evals' full-context comparison."""
    sections = "".join(f"\n[({chunk.source}, {chunk.heading})]\n{chunk.text}\n" for chunk in chunks)
    return base + FULL_CONTEXT_INTRO + sections
