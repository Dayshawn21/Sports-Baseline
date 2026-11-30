"""The retrieval eval cases (71a) load and point at chunks the ingest stores.

Expected pairs are checked against the real chunker's output, so a case passes
here only if 71b's `doc_chunks` table can hold the exact pair it names.
"""
import json
from pathlib import Path

import pytest

from app.core.ask_eval import EvalCase, parse_cases
from app.core.doc_chunks import CORPUS, chunk_markdown
from app.services.ask.tools import EXECUTORS

REPO = Path(__file__).resolve().parents[2]
CASES_PATH = REPO / "api" / "app" / "evals" / "ask_retrieval_questions.json"
SEARCH_TOOL = "search_docs"


def load() -> list[EvalCase]:
    raw = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    return parse_cases(raw, {*EXECUTORS, SEARCH_TOOL})


def test_the_case_file_loads_with_the_planned_mix():
    cases = load()
    searches = [case for case in cases if any(e.name == SEARCH_TOOL for e in case.expect_tools)]
    answerable = [case for case in searches if case.expect_sources]
    not_covered = [case for case in searches if not case.expect_sources]
    structured = [case for case in cases if SEARCH_TOOL in case.forbid_tools]
    assert (len(answerable), len(not_covered), len(structured)) == (10, 3, 3)
    assert len(cases) == 16


def test_structured_cases_expect_a_real_tool():
    for case in load():
        if SEARCH_TOOL in case.forbid_tools:
            assert case.expect_tools and all(e.name in EXECUTORS for e in case.expect_tools), case.id
            assert not case.expect_sources, case.id


@pytest.mark.parametrize("source", CORPUS)
def test_corpus_files_exist(source: str):
    assert (REPO / source).is_file()


def test_every_expected_source_is_a_stored_chunk_pair():
    stored = {
        (chunk.source, chunk.heading)
        for source in CORPUS
        for chunk in chunk_markdown(source, (REPO / source).read_text(encoding="utf-8"))
    }
    for case in load():
        for expected in case.expect_sources:
            assert (expected.source, expected.heading) in stored, f"{case.id}: no chunk {expected}"


def test_no_case_expects_a_section_of_the_generated_findings_ledger():
    """F-91: /complete resets blueprint/context/findings.md to a stub, which
    would delete any section a case expects."""
    for case in load():
        for expected in case.expect_sources:
            assert expected.source != "blueprint/context/findings.md", case.id
