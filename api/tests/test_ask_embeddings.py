import asyncio
import json

import httpx
import pytest
from tenacity import wait_none

from app.config import Settings
from app.core.ask_messages import AskUsage
from app.services.ask.embeddings import (
    BATCH_SIZE,
    EmbeddingError,
    Embeddings,
    QueryEmbedder,
    SearchLimitReached,
    docs_embedder,
    embed,
)

KEY = "pa-test-key-not-real-123"
DIMS = 1024


def settings(**overrides: object) -> Settings:
    fields: dict[str, object] = {"database_url": "postgresql://localhost/ci", "voyage_api_key": KEY, **overrides}
    return Settings(_env_file=None, **fields)


def vector(seed: float) -> list[float]:
    return [seed] * DIMS


def ok(request: httpx.Request, *, order: str = "forward") -> httpx.Response:
    inputs = json.loads(request.content)["input"]
    rows = [{"object": "embedding", "embedding": vector(float(i)), "index": i} for i in range(len(inputs))]
    if order == "reverse":
        rows.reverse()
    return httpx.Response(200, json={"object": "list", "data": rows, "model": "voyage-4",
                                     "usage": {"total_tokens": 10 * len(inputs)}})


def run(handler, texts: list[str], cfg: Settings | None = None) -> Embeddings:
    async def go() -> Embeddings:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await embed(texts, "document", settings=cfg or settings(), client=client, wait=wait_none())
    return asyncio.run(go())


def fails(handler, texts: list[str] | None = None, cfg: Settings | None = None) -> str:
    with pytest.raises(EmbeddingError) as error:
        run(handler, texts or ["chunk text"], cfg=cfg or settings())
    message = str(error.value)
    assert KEY not in message and "chunk text" not in message
    return message


def test_sends_the_verified_request():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok(request)

    result = run(handler, ["a", "b"])
    [request] = seen
    assert request.method == "POST" and str(request.url) == "https://api.voyageai.com/v1/embeddings"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content) == {
        "input": ["a", "b"], "model": "voyage-4", "input_type": "document",
        "output_dimension": 1024, "truncation": False,
    }
    assert result.total_tokens == 20 and len(result.vectors) == 2 and len(result.vectors[0]) == DIMS


def test_batches_and_keeps_input_order():
    sizes: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sizes.append(len(json.loads(request.content)["input"]))
        return ok(request, order="reverse")

    texts = [f"t{i}" for i in range(BATCH_SIZE + 6)]
    result = run(handler, texts)
    assert sizes == [BATCH_SIZE, 6]
    assert [v[0] for v in result.vectors] == [float(i) for i in range(BATCH_SIZE)] + [float(i) for i in range(6)]
    assert result.total_tokens == 10 * len(texts)


def test_no_texts_makes_no_request():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    result = run(handler, [])
    assert result.vectors == () and result.total_tokens == 0


def test_retries_a_429_then_succeeds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, json={"detail": "slow down"}) if len(calls) == 1 else ok(request)

    result = run(handler, ["a"])
    assert len(calls) == 2 and len(result.vectors) == 1


def test_gives_up_after_three_5xx():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503, json={"detail": "chunk text unavailable"})

    assert fails(handler) == "Voyage returned HTTP 503"
    assert len(calls) == 3


def test_does_not_retry_a_401():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(401, json={"detail": f"bad key {KEY}"})

    assert fails(handler) == "Voyage returned HTTP 401"
    assert len(calls) == 1


def test_a_transport_error_names_only_its_type():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {KEY}", request=request)

    assert fails(handler) == "Voyage request failed (ConnectError)"


def test_rejects_a_wrong_length_vector():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"embedding": [0.1] * 512, "index": 0}],
                                         "usage": {"total_tokens": 3}})

    assert "not 1024 numbers" in fails(handler)


def test_rejects_a_count_mismatch():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [], "usage": {"total_tokens": 0}})

    assert fails(handler) == "Voyage returned 0 vectors for 1 inputs"


def test_rejects_repeated_indexes_and_a_missing_token_count():
    def repeated(request: httpx.Request) -> httpx.Response:
        rows = [{"embedding": vector(0), "index": 0}, {"embedding": vector(1), "index": 0}]
        return httpx.Response(200, json={"data": rows, "usage": {"total_tokens": 2}})

    def no_usage(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"embedding": vector(0), "index": 0}]})

    assert "missing or repeated" in fails(repeated, ["chunk text", "b"])
    assert fails(no_usage) == "Voyage returned no token count"


def test_a_missing_key_fails_before_any_request():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    assert fails(handler, cfg=settings(voyage_api_key="")) == "VOYAGE_API_KEY is not set"


def search(handler, queries: list[str], usage: AskUsage) -> list[tuple[float, ...] | Exception]:
    async def go() -> list[tuple[float, ...] | Exception]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            embedder = QueryEmbedder(settings(), client, usage, wait=wait_none())
            results: list[tuple[float, ...] | Exception] = []
            for query in queries:
                try:
                    results.append(await embedder(query))
                except (EmbeddingError, SearchLimitReached) as error:
                    results.append(error)
            return results
    return asyncio.run(go())


def test_a_query_embeds_as_a_query_with_a_short_timeout():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok(request)

    usage = AskUsage()
    [vector] = search(handler, ["what is de-vig?"], usage)
    body = json.loads(seen[0].content)
    assert (body["input"], body["input_type"]) == (["what is de-vig?"], "query")
    assert seen[0].extensions["timeout"]["read"] == 10
    assert isinstance(vector, tuple) and len(vector) == DIMS


def test_each_query_adds_its_tokens_to_the_question():
    usage = AskUsage()
    search(ok, ["one", "two"], usage)
    assert usage.embedding_tokens == 20 and usage.requests == 0


def test_a_fourth_search_is_refused_without_a_request():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return ok(request)

    results = search(handler, ["a", "b", "c", "d"], AskUsage())
    assert len(calls) == 3 and isinstance(results[3], SearchLimitReached)


def test_a_failed_search_is_retried_once_and_still_counts():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503)

    usage = AskUsage()
    results = search(handler, ["a", "b", "c", "d"], usage)
    assert [type(r) for r in results] == [EmbeddingError, EmbeddingError, EmbeddingError, SearchLimitReached]
    assert len(calls) == 6 and usage.embedding_tokens == 0


class CountingClient(httpx.AsyncClient):
    opened = 0
    closed = 0

    def __init__(self, *args: object, **kwargs: object) -> None:
        CountingClient.opened += 1
        super().__init__(*args, **kwargs)

    async def __aexit__(self, *exc: object) -> None:
        CountingClient.closed += 1
        await super().__aexit__(*exc)


def test_without_a_key_no_http_client_is_opened(monkeypatch):
    CountingClient.opened = CountingClient.closed = 0
    monkeypatch.setattr(httpx, "AsyncClient", CountingClient)

    async def run():
        async with docs_embedder(settings(voyage_api_key=""), AskUsage()) as embedder:
            return embedder

    assert asyncio.run(run()) is None
    assert CountingClient.opened == 0


def test_with_a_key_the_embedder_owns_one_client_closed_on_exit(monkeypatch):
    CountingClient.opened = CountingClient.closed = 0
    monkeypatch.setattr(httpx, "AsyncClient", CountingClient)

    async def run():
        async with docs_embedder(settings(), AskUsage()) as embedder:
            assert isinstance(embedder, QueryEmbedder)
            assert CountingClient.closed == 0

    asyncio.run(run())
    assert (CountingClient.opened, CountingClient.closed) == (1, 1)
