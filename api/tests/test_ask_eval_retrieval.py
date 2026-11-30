import json

from app.core.ask_eval import EvalCase, SourceExpectation, ToolCallView, cites, first_search_pairs, recall_hit

GUIDE = "docs/ask-lineform-study-guide.md"
CASE = EvalCase(
    id="docs-why-not-eventsource", question="q",
    expect_sources=(SourceExpectation(GUIDE, "Why `fetch` + POST and not `EventSource`"),),
)
NO_SOURCES = EvalCase(id="data-nfl", question="q")


def search(*pairs: tuple[str, str], is_error: bool = False) -> ToolCallView:
    rows = [{"source": source, "heading": heading, "text": "t", "url": None, "signal": "none"} for source, heading in pairs]
    content = "search_docs: query: too short" if is_error else json.dumps({"tool": "search_docs", "data": rows})
    return ToolCallView("search_docs", {"query": "x"}, is_error, content)


def slate() -> ToolCallView:
    return ToolCallView("get_slate", {"sport": "nba"}, False, json.dumps({"data": [{"source": GUIDE, "heading": "x"}]}))


EXPECTED = (GUIDE, "Why `fetch` + POST and not `EventSource`")
OTHER = (GUIDE, "5. Streaming")


def test_the_first_search_rows_are_its_pairs():
    assert first_search_pairs((slate(), search(OTHER, EXPECTED), search(OTHER))) == (OTHER, EXPECTED)


def test_no_search_gives_none_and_an_empty_search_gives_no_pairs():
    assert first_search_pairs((slate(),)) is None
    assert first_search_pairs((search(),)) == ()


def test_a_corrected_input_error_is_skipped():
    assert first_search_pairs((search(is_error=True), search(EXPECTED))) == (EXPECTED,)


def test_recall_hits_when_an_expected_pair_is_in_the_first_search():
    assert recall_hit(CASE, (search(OTHER, EXPECTED),)) is True


def test_a_later_search_does_not_count():
    assert recall_hit(CASE, (search(OTHER), search(EXPECTED))) is False


def test_no_search_is_a_miss_and_a_case_without_sources_has_no_recall():
    assert recall_hit(CASE, (slate(),)) is False
    assert recall_hit(NO_SOURCES, (search(EXPECTED),)) is None


def test_a_heading_with_the_same_words_in_another_file_is_a_miss():
    assert recall_hit(CASE, (search(("docs/glossary.md", EXPECTED[1])),)) is False


def test_citation_needs_source_and_heading_ignoring_backticks_and_case():
    text = "It cannot POST (DOCS/ask-lineform-study-guide.md, Why fetch + POST and not EventSource)."
    assert cites(CASE, text) is True
    assert cites(CASE, "It cannot POST (Why `fetch` + POST and not `EventSource`).") is False
    assert cites(CASE, f"See {GUIDE}.") is False
    assert cites(NO_SOURCES, "anything") is None
