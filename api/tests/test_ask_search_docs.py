import asyncio
import datetime as dt

import pytest
from pydantic import ValidationError

from app.core.ask_docs import NOTHING_CLOSE, DocHit
from app.schemas.ask import SearchDocsInput, tool_definitions
from app.services.ask import tools
from app.services.ask.embeddings import EmbeddingError, SearchLimitReached
from app.services.ask.loop import SYSTEM, SYSTEM_WITH_SEARCH, run_ask
from app.services.ask.prompt import DOCS_SECTION, SYSTEM_PROMPT, system_prompt
from tests.helpers.ask_loop import SETTINGS, FakeClient, _message, _text

NOW = dt.datetime(2026, 11, 29, 18, 0, tzinfo=dt.UTC)
VECTOR = (0.1,) * 1024


def ctx(docs=None) -> tools.ToolContext:
    return tools.ToolContext(db=None, registry=None, now=NOW, production=True, docs=docs)


def search(context: tools.ToolContext, query: str = "what does de-vig mean"):
    return asyncio.run(tools.run_tool("search_docs", {"query": query}, context))


def embedder_raising(error: Exception):
    async def embed(query: str) -> tuple[float, ...]:
        raise error
    return embed


async def embed_ok(query: str) -> tuple[float, ...]:
    return VECTOR


@pytest.fixture
def searched(monkeypatch: pytest.MonkeyPatch) -> list[tuple[float, ...]]:
    vectors: list[tuple[float, ...]] = []

    async def nearest(db, vector, limit=4):
        vectors.append(tuple(vector))
        return [DocHit("docs/glossary.md", "De-vig", 0, "Divide by the total.", 0.21),
                DocHit("docs/glossary.md", "Edge", 0, "Model minus market.", 0.4)]

    monkeypatch.setattr(tools.doc_chunks_repo, "nearest_chunks", nearest)
    return vectors


@pytest.mark.parametrize("query", ["ab", "x" * 201])
def test_the_query_must_be_3_to_200_characters(query: str):
    with pytest.raises(ValidationError):
        SearchDocsInput(query=query)
    assert SearchDocsInput(query="x" * 200).query == "x" * 200


def test_unknown_arguments_are_errors_the_model_sees():
    with pytest.raises(tools.ToolInputError, match="search_docs: limit: Extra inputs are not permitted"):
        asyncio.run(tools.run_tool("search_docs", {"query": "de-vig", "limit": 10}, ctx()))


def test_close_sections_come_back_with_source_and_heading(searched):
    result = search(ctx(embed_ok))
    assert searched == [VECTOR]
    assert (result.tool, result.sport, result.url, result.note) == ("search_docs", "docs", None, None)
    assert [(row["source"], row["heading"]) for row in result.data] == [
        ("docs/glossary.md", "De-vig"), ("docs/glossary.md", "Edge"),
    ]


def test_nothing_close_is_a_note(searched, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(tools, "MAX_DISTANCE", 0.1)
    result = search(ctx(embed_ok))
    assert (result.data, result.note) == ([], NOTHING_CLOSE)


@pytest.mark.parametrize(
    ("docs", "note"),
    [
        (None, tools.DOCS_UNAVAILABLE),
        (embedder_raising(EmbeddingError("Voyage returned HTTP 503")), tools.DOCS_FAILED),
        (embedder_raising(SearchLimitReached()), tools.DOCS_LIMIT),
    ],
)
def test_each_failure_is_a_note_and_never_reaches_the_database(searched, docs, note):
    result = search(ctx(docs))
    assert (result.data, result.note) == ([], note)
    assert searched == []


def test_without_search_the_tools_and_prompt_are_todays():
    assert tools.TOOLS == tool_definitions(search=False)
    assert "search_docs" not in [definition["name"] for definition in tools.TOOLS]
    assert system_prompt(False) == SYSTEM_PROMPT and SYSTEM[0]["text"] == SYSTEM_PROMPT


def test_with_search_only_the_tool_and_its_section_are_added():
    assert tools.TOOLS_WITH_SEARCH[:-1] == tools.TOOLS
    assert tools.TOOLS_WITH_SEARCH[-1]["name"] == "search_docs"
    assert SYSTEM_WITH_SEARCH[0]["text"] == SYSTEM_PROMPT + DOCS_SECTION
    for rule in ("never link them", "(docs/ask-lineform-study-guide.md, Per-visitor daily limit)",
                 "do not cover the question"):
        assert rule in DOCS_SECTION
    assert "2026" not in DOCS_SECTION and "{" not in DOCS_SECTION


@pytest.mark.parametrize(("docs", "tools_sent", "system_sent"), [
    (None, "TOOLS", "SYSTEM"),
    (embed_ok, "TOOLS_WITH_SEARCH", "SYSTEM_WITH_SEARCH"),
])
def test_the_loop_sends_the_variant_matching_the_context(docs, tools_sent, system_sent):
    client = FakeClient(_message(_text("ok")))
    asyncio.run(run_ask(client, "What is CLV?", ctx(docs), SETTINGS))
    [request] = client.messages.calls
    expected_system = SYSTEM if system_sent == "SYSTEM" else SYSTEM_WITH_SEARCH
    assert request["tools"] is getattr(tools, tools_sent)
    assert request["system"] is expected_system


def test_no_citation_example_is_an_eval_case_answer():
    """F-87: a prompt example that is a case's expected pair hands that case its citation."""
    import json
    from pathlib import Path

    from app.core.ask_docs import FULL_CONTEXT_INTRO

    path = Path(__file__).resolve().parents[1] / "app" / "evals" / "ask_retrieval_questions.json"
    cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    pairs = {(s["source"], s["heading"]) for case in cases for s in case.get("expect_sources", [])}
    assert pairs
    for source, heading in pairs:
        for prompt in (DOCS_SECTION, FULL_CONTEXT_INTRO):
            assert f"({source}, {heading})" not in prompt
