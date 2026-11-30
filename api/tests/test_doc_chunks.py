import pytest

from app.core.doc_chunks import DocChunk, chunk_markdown, content_hash, embedding_input, plan_sync, vector_literal

SOURCE = "docs/glossary.md"


def pairs(markdown: str, max_chars: int = 3000) -> list[tuple[str, int, str]]:
    return [(c.heading, c.chunk_index, c.text) for c in chunk_markdown(SOURCE, markdown, max_chars)]


def test_splits_at_second_and_third_level_headings():
    text = "# Glossary\n\nIntro.\n\n## Edge\n\nEdge body.\n\n### Why\n\nWhy body.\n\n#### Deep\n\nStill why.\n"
    assert pairs(text) == [
        ("Glossary", 0, "Intro."),
        ("Edge", 0, "Edge body."),
        ("Why", 0, "Why body.\n\n#### Deep\n\nStill why."),
    ]


def test_preamble_without_a_title_is_headed_by_the_source():
    assert pairs("Loose text.\n\n## Edge\n\nBody.") == [(SOURCE, 0, "Loose text."), ("Edge", 0, "Body.")]


def test_a_title_after_the_first_section_is_body_text():
    assert pairs("## Edge\n\nBody.\n\n# Not a title\n\nMore.") == [("Edge", 0, "Body.\n\n# Not a title\n\nMore.")]


def test_headings_inside_fenced_code_do_not_split():
    text = "## Loop\n\n```python\n# tool_choice omitted\n## not a heading\n```\n\nAfter."
    [chunk] = chunk_markdown(SOURCE, text)
    assert chunk.heading == "Loop"
    assert "## not a heading" in chunk.text and chunk.text.endswith("After.")


def test_headings_keep_backticks_and_drop_trailing_space():
    text = "### Why `fetch` + POST and not `EventSource`   \n\nBody."
    assert pairs(text) == [("Why `fetch` + POST and not `EventSource`", 0, "Body.")]


def test_empty_sections_make_no_chunk():
    assert pairs("# Title\n\n## Empty\n\n   \n\n## Full\n\nBody.") == [("Full", 0, "Body.")]


def test_a_long_section_splits_at_blank_lines():
    text = "## Edge\n\n" + "\n\n".join(["a" * 40, "b" * 40, "c" * 40])
    assert pairs(text, max_chars=90) == [
        ("Edge", 0, "a" * 40 + "\n\n" + "b" * 40),
        ("Edge", 1, "c" * 40),
    ]


def test_a_paragraph_over_the_cap_splits_at_line_breaks_first():
    bullets = "\n".join(f"- item {n} " + "x" * 20 for n in range(4))
    assert [text for _, _, text in pairs("## Edge\n\n" + bullets, max_chars=60)] == [
        "- item 0 " + "x" * 20 + "\n- item 1 " + "x" * 20,
        "- item 2 " + "x" * 20 + "\n- item 3 " + "x" * 20,
    ]


def test_a_line_over_the_cap_splits_at_sentence_ends():
    line = " ".join(f"Sentence {n} ends here." for n in range(4))
    assert [text for _, _, text in pairs("## Edge\n\n" + line, max_chars=45)] == [
        "Sentence 0 ends here. Sentence 1 ends here.",
        "Sentence 2 ends here. Sentence 3 ends here.",
    ]


def test_one_sentence_over_the_cap_is_cut_at_the_cap():
    assert pairs("## Edge\n\n" + "x" * 25, max_chars=10) == [
        ("Edge", 0, "x" * 10), ("Edge", 1, "x" * 10), ("Edge", 2, "x" * 5),
    ]


def test_every_piece_respects_the_cap():
    text = "## Edge\n\n" + "\n\n".join("word " * n for n in range(1, 40))
    assert all(len(c.text) <= 120 for c in chunk_markdown(SOURCE, text, max_chars=120))


def test_a_repeated_heading_continues_its_count():
    assert pairs("## Notes\n\nOne.\n\n## Other\n\nX.\n\n## Notes\n\nTwo.") == [
        ("Notes", 0, "One."), ("Other", 0, "X."), ("Notes", 1, "Two."),
    ]


def test_crlf_reads_like_lf():
    lf = "# T\n\nIntro.\n\n## Edge\n\nOne.\n\nTwo.\n"
    assert chunk_markdown(SOURCE, lf.replace("\n", "\r\n")) == chunk_markdown(SOURCE, lf)


def test_embedding_input_leads_with_source_and_heading():
    chunk = DocChunk(SOURCE, "De-vig", 0, "Body.")
    assert embedding_input(chunk) == "docs/glossary.md > De-vig\n\nBody."


def test_content_hash_changes_with_model_dimensions_or_text():
    base = content_hash("voyage-4", 1024, "text")
    assert base == content_hash("voyage-4", 1024, "text")
    assert len({base, content_hash("voyage-4-lite", 1024, "text"),
                content_hash("voyage-4", 512, "text"), content_hash("voyage-4", 1024, "text!")}) == 4


MODEL, DIMS = "voyage-4", 1024


def chunk(heading: str, text: str, index: int = 0, source: str = SOURCE) -> DocChunk:
    return DocChunk(source, heading, index, text)


def stored(*chunks: DocChunk) -> dict[tuple[str, str, int], str]:
    return {c.key: content_hash(MODEL, DIMS, embedding_input(c)) for c in chunks}


def test_a_first_run_embeds_everything():
    desired = [chunk("Edge", "a"), chunk("CLV", "b")]
    plan = plan_sync({}, desired, MODEL, DIMS)
    assert [h.chunk for h in plan.to_embed] == desired
    assert (plan.unchanged, plan.stale) == (0, ())
    assert plan.to_embed[0].content_hash == content_hash(MODEL, DIMS, embedding_input(desired[0]))


def test_a_rerun_embeds_nothing():
    desired = [chunk("Edge", "a"), chunk("CLV", "b")]
    plan = plan_sync(stored(*desired), desired, MODEL, DIMS)
    assert (plan.to_embed, plan.unchanged, plan.stale) == ((), 2, ())


def test_a_changed_section_is_the_only_one_embedded():
    old = [chunk("Edge", "a"), chunk("CLV", "b")]
    plan = plan_sync(stored(*old), [chunk("Edge", "a"), chunk("CLV", "b, revised")], MODEL, DIMS)
    assert [h.chunk.text for h in plan.to_embed] == ["b, revised"]
    assert plan.unchanged == 1


def test_a_model_change_re_embeds_everything():
    desired = [chunk("Edge", "a")]
    plan = plan_sync(stored(*desired), desired, "voyage-4-lite", DIMS)
    assert len(plan.to_embed) == 1 and plan.unchanged == 0


def test_removed_sections_and_shorter_splits_are_stale():
    old = [chunk("Edge", "a"), chunk("Edge", "a2", 1), chunk("Gone", "c")]
    plan = plan_sync(stored(*old), [chunk("Edge", "a")], MODEL, DIMS)
    assert plan.stale == ((SOURCE, "Edge", 1), (SOURCE, "Gone", 0))
    assert plan.to_embed == ()


def test_a_file_no_longer_in_the_corpus_is_stale():
    old = [chunk("Edge", "a"), chunk("Intro", "x", source="docs/old.md")]
    plan = plan_sync(stored(*old), [chunk("Edge", "a")], MODEL, DIMS)
    assert plan.stale == (("docs/old.md", "Intro", 0),)


def test_rejects_repeated_desired_keys():
    with pytest.raises(ValueError, match="repeat"):
        plan_sync({}, [chunk("Edge", "a"), chunk("Edge", "b")], MODEL, DIMS)


def test_vector_literal_is_pgvector_text_form():
    assert vector_literal([0.5, -1, 1e-07]) == "[0.5,-1.0,1e-07]"
    assert vector_literal([]) == "[]"


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_vector_literal_rejects_non_finite_values(bad: float):
    with pytest.raises(ValueError, match="NaN or infinite"):
        vector_literal([0.1, bad])
