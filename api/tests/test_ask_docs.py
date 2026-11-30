from app.core.ask_docs import DOCS_EMPTY, NOTHING_CLOSE, DocHit, docs_result


def hit(heading: str, distance: float) -> DocHit:
    return DocHit("docs/glossary.md", heading, 0, f"{heading} body.", distance)


def test_close_hits_become_rows_nearest_first_with_no_link():
    rows, note = docs_result([hit("CLV", 0.41234), hit("De-vig", 0.20001)], max_distance=0.5)
    assert note is None
    assert rows == [
        {"source": "docs/glossary.md", "heading": "De-vig", "text": "De-vig body.",
         "distance": 0.2, "url": None, "signal": "none"},
        {"source": "docs/glossary.md", "heading": "CLV", "text": "CLV body.",
         "distance": 0.412, "url": None, "signal": "none"},
    ]


def test_farther_hits_ride_along_when_the_nearest_is_close():
    rows, note = docs_result([hit("Edge", 0.3), hit("ELO", 0.9)], max_distance=0.5)
    assert note is None and [row["heading"] for row in rows] == ["Edge", "ELO"]


def test_nothing_within_the_threshold_returns_no_rows_and_a_note():
    rows, note = docs_result([hit("Edge", 0.61), hit("CLV", 0.7)], max_distance=0.6)
    assert (rows, note) == ([], NOTHING_CLOSE)


def test_the_threshold_itself_counts_as_close():
    rows, _ = docs_result([hit("Edge", 0.6)], max_distance=0.6)
    assert len(rows) == 1


def test_an_empty_table_says_the_docs_are_not_loaded():
    assert docs_result([], max_distance=0.6) == ([], DOCS_EMPTY)


def test_the_full_context_prompt_labels_each_section_for_citation():
    from app.core.ask_docs import FULL_CONTEXT_INTRO, full_context_prompt
    from app.core.doc_chunks import DocChunk

    chunks = [DocChunk("docs/glossary.md", "Edge", 0, "Model minus market."),
              DocChunk("docs/glossary.md", "CLV", 0, "Closing line value.")]
    assert full_context_prompt("BASE", chunks) == (
        "BASE" + FULL_CONTEXT_INTRO
        + "\n[(docs/glossary.md, Edge)]\nModel minus market.\n"
        + "\n[(docs/glossary.md, CLV)]\nClosing line value.\n"
    )
    assert "(source, heading)" in FULL_CONTEXT_INTRO and "never link them" in FULL_CONTEXT_INTRO
