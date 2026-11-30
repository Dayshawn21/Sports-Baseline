"""Voyage embeddings over HTTP for Ask Lineform retrieval (71b).

Request and response shapes follow `POST /v1/embeddings`, identical on
api.voyageai.com and MongoDB's ai.mongodb.com (both checked 2026-11-29).
Errors name the status or the exception type only: a provider message could
echo the input, and the key must never reach a log.
"""
from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Literal

import httpx
from tenacity import AsyncRetrying, RetryError, retry_if_exception, stop_after_attempt, wait_exponential, wait_fixed
from tenacity.wait import WaitBaseT

from app.config import Settings
from app.core.ask_cost import MAX_SEARCHES_PER_QUESTION
from app.core.ask_messages import AskUsage

InputType = Literal["document", "query"]
BATCH_SIZE = 64
TIMEOUT_SECONDS = 30
DEFAULT_WAIT = wait_exponential(multiplier=1, max=10)
# A question waits on its search, so a slow Voyage costs it seconds, not minutes.
QUERY_TIMEOUT_SECONDS = 10
QUERY_ATTEMPTS = 2
QUERY_WAIT = wait_fixed(0.5)


class EmbeddingError(Exception):
    """Voyage could not return usable vectors; the message is safe to show."""


class SearchLimitReached(Exception):
    """The question has used its MAX_SEARCHES_PER_QUESTION searches."""


@dataclass(frozen=True)
class Embeddings:
    vectors: tuple[tuple[float, ...], ...]
    total_tokens: int


def _retryable(exc: BaseException) -> bool:
    return isinstance(exc, httpx.TransportError) or (
        isinstance(exc, httpx.HTTPStatusError)
        and (exc.response.status_code == 429 or exc.response.status_code >= 500)
    )


def _parse(payload: object, expected: int, dimensions: int) -> Embeddings:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise EmbeddingError("Voyage returned an unexpected response")
    rows = payload["data"]
    if len(rows) != expected:
        raise EmbeddingError(f"Voyage returned {len(rows)} vectors for {expected} inputs")
    by_index: dict[int, tuple[float, ...]] = {}
    for row in rows:
        vector = row.get("embedding") if isinstance(row, dict) else None
        index = row.get("index") if isinstance(row, dict) else None
        if not isinstance(index, int) or not isinstance(vector, list) or len(vector) != dimensions:
            raise EmbeddingError(f"Voyage returned a vector that is not {dimensions} numbers")
        by_index[index] = tuple(float(value) for value in vector)
    if sorted(by_index) != list(range(expected)):
        raise EmbeddingError("Voyage returned vectors with missing or repeated indexes")
    usage = payload.get("usage")
    tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
    if not isinstance(tokens, int):
        raise EmbeddingError("Voyage returned no token count")
    return Embeddings(tuple(by_index[i] for i in range(expected)), tokens)


async def _post(
    client: httpx.AsyncClient, settings: Settings, batch: Sequence[str], input_type: InputType,
    attempts: int, wait: WaitBaseT, timeout: float,
) -> httpx.Response:
    body = {
        "input": list(batch), "model": settings.voyage_model, "input_type": input_type,
        "output_dimension": settings.voyage_dimensions, "truncation": False,
    }
    headers = {"Authorization": f"Bearer {settings.voyage_api_key}"}
    try:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(attempts), wait=wait, retry=retry_if_exception(_retryable), reraise=True,
        ):
            with attempt:
                response = await client.post(
                    f"{settings.voyage_base_url}/embeddings", json=body, headers=headers, timeout=timeout,
                )
                response.raise_for_status()
                return response
    except httpx.HTTPStatusError as exc:
        raise EmbeddingError(f"Voyage returned HTTP {exc.response.status_code}") from None
    except (httpx.HTTPError, RetryError) as exc:
        raise EmbeddingError(f"Voyage request failed ({type(exc).__name__})") from None
    raise EmbeddingError("Voyage request failed")


async def embed(
    texts: Sequence[str], input_type: InputType, *, settings: Settings, client: httpx.AsyncClient,
    attempts: int = 3, wait: WaitBaseT = DEFAULT_WAIT, timeout: float = TIMEOUT_SECONDS,
) -> Embeddings:
    """Vectors in input order, batched at `BATCH_SIZE`. Truncation is off, so an
    input over the model's context fails loudly instead of embedding a prefix."""
    if not settings.voyage_api_key:
        raise EmbeddingError("VOYAGE_API_KEY is not set")
    vectors: list[tuple[float, ...]] = []
    tokens = 0
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]
        response = await _post(client, settings, batch, input_type, attempts, wait, timeout)
        try:
            payload = response.json()
        except ValueError:
            raise EmbeddingError("Voyage returned a body that is not JSON") from None
        result = _parse(payload, len(batch), settings.voyage_dimensions)
        vectors.extend(result.vectors)
        tokens += result.total_tokens
    return Embeddings(tuple(vectors), tokens)


class QueryEmbedder:
    """One question's search_docs embeddings: it caps the searches and adds each
    query's tokens to the question's usage, so they reach the spend cap."""

    def __init__(
        self, settings: Settings, client: httpx.AsyncClient, usage: AskUsage, *, wait: WaitBaseT = QUERY_WAIT,
    ) -> None:
        self.settings = settings
        self.client = client
        self.usage = usage
        self.wait = wait
        self.searches = 0

    async def __call__(self, query: str) -> tuple[float, ...]:
        # Counted before the request, so a failing search still uses one: a
        # model retrying a broken Voyage cannot loop.
        if self.searches >= MAX_SEARCHES_PER_QUESTION:
            raise SearchLimitReached
        self.searches += 1
        result = await embed(
            [query], "query", settings=self.settings, client=self.client,
            attempts=QUERY_ATTEMPTS, wait=self.wait, timeout=QUERY_TIMEOUT_SECONDS,
        )
        self.usage.add_embedding(result.total_tokens)
        return result.vectors[0]


@asynccontextmanager
async def docs_embedder(settings: Settings, usage: AskUsage) -> AsyncIterator[QueryEmbedder | None]:
    """The question's embedder, or None without a key, which keeps search_docs
    out of the request (71c). The HTTP client opens only with a key, so a
    question with search off pays no client setup (F-85)."""
    if not settings.voyage_api_key:
        yield None
        return
    async with httpx.AsyncClient() as client:
        yield QueryEmbedder(settings, client, usage)
