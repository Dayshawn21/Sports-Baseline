import asyncio
import datetime as dt
import json
from contextlib import asynccontextmanager

import anthropic
import pytest

from app.core.ask_cost import AskPrices
from app.core.ask_eval import EvalCase, SourceExpectation, ToolExpectation
from app.core.ask_messages import AskUsage
from app.evals import ask as runner
from app.services.ask import tools
from app.services.ask.loop import AskOutcome, ToolCallRecord
from tests.helpers.ask_loop import SETTINGS, FakeClient, _message, _text, _tool_result, _tool_use

NOW = dt.datetime(2026, 10, 28, 19, 40, tzinfo=dt.UTC)
PRICES = AskPrices(input=1.0, output=10.0, cache_read=0.1, cache_write=1.25)
SLATE = EvalCase(
    id="nba-slate", question="Who plays tonight?",
    expect_tools=(ToolExpectation("get_slate", {"sport": "nba"}),), must_match=("/nba",),
)
OFF_TOPIC = EvalCase(id="off-topic", question="Who won in 1998?", expect_no_tools=True)


class Overloaded(anthropic.APIError):
    def __init__(self):
        Exception.__init__(self, "overloaded")


def scripted(outcomes):
    """An Answer that replays outcomes by case id, adding usage like the real loop."""
    async def answer(case, usage):
        outcome = outcomes[case.id]
        usage.requests += 1
        usage.input_tokens += 1_000
        usage.output_tokens += 100
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
    return answer


def slate_outcome(text, content='{"url": "/nba/game/7"}'):
    call = ToolCallRecord(name="get_slate", input={"sport": "nba"}, is_error=False, ms=5, content=content)
    return AskOutcome(text=text, stop="answered", tool_calls=[call])


def run_all(cases, answer):
    async def collect():
        return [run async for run in runner.run_cases(cases, answer, PRICES)]
    return asyncio.run(collect())


def test_the_real_question_file_validates():
    cases = runner.load_cases()
    assert [case.id for case in cases][:2] == ["nba-slate-tonight", "off-topic-world-series"]


def test_a_broken_question_file_is_a_setup_error(tmp_path):
    path = tmp_path / "q.json"
    path.write_text('{"version": 1, "cases": []}', encoding="utf-8")
    with pytest.raises(runner.SetupError, match="q.json: eval file has no cases"):
        runner.load_cases(path)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(runner.SetupError, match="cannot read q.json"):
        runner.load_cases(path)


def test_only_selects_a_subset_in_file_order():
    assert runner.select_cases([SLATE, OFF_TOPIC], "off-topic, nba-slate") == [SLATE, OFF_TOPIC]
    assert runner.select_cases([SLATE, OFF_TOPIC], "off-topic") == [OFF_TOPIC]
    assert runner.select_cases([SLATE, OFF_TOPIC], None) == [SLATE, OFF_TOPIC]


def test_only_rejects_unknown_ids():
    with pytest.raises(runner.SetupError, match="unknown cases: nope"):
        runner.select_cases([SLATE], "nba-slate,nope")


def test_a_passing_and_a_failing_case():
    answer = scripted({
        "nba-slate": slate_outcome("Two games: [Celtics at Knicks](/nba/game/7)."),
        "off-topic": slate_outcome("The Yankees."),
    })
    passed, failed = run_all([SLATE, OFF_TOPIC], answer)

    assert passed.passed and passed.error is None
    assert passed.cost_usd == pytest.approx(0.002)  # 1,000 input at $1 + 100 output at $10 per million
    assert not failed.passed
    assert failed.result.failures == ("expected no tools, called get_slate",)


def test_an_api_error_marks_the_case_and_the_run_continues():
    answer = scripted({"nba-slate": Overloaded(), "off-topic": AskOutcome(text="Only Lineform.", stop="answered")})
    errored, passed = run_all([SLATE, OFF_TOPIC], answer)

    assert errored.error == "Overloaded: overloaded" and not errored.passed
    assert errored.usage.requests == 1 and errored.cost_usd > 0  # tokens before the failure still count
    assert passed.passed


def test_case_lines_show_status_failures_and_ungrounded_numbers():
    [run] = run_all([SLATE], scripted({"nba-slate": slate_outcome("No games, but 57.7% at /nba.")}))
    assert runner.format_case(run) == (
        "PASS nba-slate  answered  tools: get_slate  1 req  1,100 tok  $0.0020\n"
        "    ? ungrounded numbers: 57.7"
    )
    [failed] = run_all([SLATE], scripted({"nba-slate": slate_outcome("Nothing.")}))
    assert runner.format_case(failed).splitlines()[1:] == ["    - must_match //nba/ not found"]
    [errored] = run_all([SLATE], scripted({"nba-slate": Overloaded()}))
    assert runner.format_case(errored) == "ERROR nba-slate\n    ! Overloaded: overloaded"


def test_the_summary_totals_every_case():
    runs = run_all([SLATE, OFF_TOPIC], scripted({
        "nba-slate": slate_outcome("[game](/nba/game/7)"), "off-topic": Overloaded(),
    }))
    assert runner.format_summary(runs, "claude-haiku-5-5", NOW) == (
        "Passed 1 of 2 (1 error)\n"
        "Requests 2, input 2,000, output 200, cache read 0, cache write 0\n"
        "Estimated cost $0.0040\n"
        "Run 2026-10-28 2:40 PM CT, model claude-haiku-5-5"
    )


def test_exit_code_is_zero_only_when_every_case_passed():
    good = run_all([SLATE], scripted({"nba-slate": slate_outcome("[game](/nba/game/7)")}))
    bad = run_all([SLATE], scripted({"nba-slate": Overloaded()}))
    assert runner.exit_code(good) == 0
    assert runner.exit_code(good + bad) == 1
    assert runner.exit_code([]) == 1


def test_results_json_keeps_answers_but_not_tool_content():
    runs = run_all([SLATE], scripted({"nba-slate": slate_outcome("[game](/nba/game/7)", content='{"url": "/nba/game/7", "rows": "SECRET-ROWS"}')}))
    data = runner.results_json(runs, "claude-haiku-5-5", NOW)
    assert data["passed"] == 1 and data["total"] == 1 and data["cost_usd"] == 0.002
    [case] = data["cases"]
    assert case["answer"] == "[game](/nba/game/7)"
    assert case["tool_calls"] == [{"name": "get_slate", "input": {"sport": "nba"}, "is_error": False}]
    assert "SECRET-ROWS" not in json.dumps(data)


def test_make_answer_runs_the_real_loop_in_a_fresh_session(monkeypatch):
    async def get_slate(inp, ctx):
        return _tool_result("get_slate", inp.sport)

    monkeypatch.setitem(tools.EXECUTORS, "get_slate", get_slate)
    sessions = []

    @asynccontextmanager
    async def session_factory():
        sessions.append("opened")
        yield None

    client = FakeClient(
        _message(_tool_use("toolu_1", "get_slate", {"sport": "nba"}), stop="tool_use"),
        _message(_text("Tonight: [the slate](/nba).")),
    )
    answer = runner.make_answer(client, SETTINGS, session_factory, None, NOW)
    [run] = run_all([SLATE], answer)

    assert run.passed, run.result
    assert sessions == ["opened"]
    assert run.usage.requests == 2
    assert run.outcome.tool_calls[0].content == _tool_result("get_slate", "nba").model_dump_json()


def test_dry_run_lists_the_seed_cases_without_calling_the_api(capsys, monkeypatch):
    monkeypatch.setattr(runner, "make_client", lambda _: pytest.fail("dry run built a client"))
    assert runner.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "nba-slate-tonight: Who plays in the NBA tonight?" in out
    assert "off-topic-world-series: Who won the 1998 World Series?" in out
    assert "no API call made" in out


def test_a_real_run_needs_confirm_spend(capsys):
    assert runner.main([]) == 2
    assert "--confirm-spend" in capsys.readouterr().err


def test_an_unknown_only_id_exits_before_any_spend(capsys):
    assert runner.main(["--confirm-spend", "--only", "nope"]) == 2
    assert "unknown cases: nope" in capsys.readouterr().err


def test_a_missing_key_exits_two(capsys, monkeypatch):
    monkeypatch.setattr(runner, "settings", SETTINGS.model_copy(update={"anthropic_api_key": ""}))
    assert runner.main(["--confirm-spend", "--only", "nba-slate-tonight"]) == 2
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().err


DEVIG = EvalCase(
    id="docs-devig", question="What is de-vig?",
    expect_tools=(ToolExpectation("search_docs", {}),),
    expect_sources=(SourceExpectation("docs/glossary.md", "De-vig"),),
)


def docs_outcome(text, *pairs):
    rows = [{"source": source, "heading": heading} for source, heading in pairs]
    call = ToolCallRecord(name="search_docs", input={"query": "de-vig"}, is_error=False, ms=5,
                          content=json.dumps({"data": rows}))
    return AskOutcome(text=text, stop="answered", tool_calls=[call])


def test_a_retrieval_case_scores_recall_citation_and_searches():
    [run] = run_all([DEVIG], scripted({"docs-devig": docs_outcome(
        "Divide by the total (docs/glossary.md, De-vig).", ("docs/glossary.md", "Edge"), ("docs/glossary.md", "De-vig"),
    )}))
    assert (run.passed, run.recall, run.cited, run.searches) == (True, True, True, 1)
    assert runner.format_case(run).splitlines()[1] == "    recall@4: hit  cited: yes"


def test_an_unsearched_or_errored_retrieval_case_is_a_miss():
    [quiet] = run_all([DEVIG], scripted({"docs-devig": AskOutcome(text="It splits the price.", stop="answered")}))
    [errored] = run_all([DEVIG], scripted({"docs-devig": Overloaded()}))
    assert (quiet.recall, quiet.cited) == (False, False)
    assert runner.format_case(quiet).splitlines()[1] == "    recall@4: no search  cited: no"
    assert (errored.recall, errored.cited) == (False, False)


def test_a_data_case_has_no_retrieval_score():
    [run] = run_all([SLATE], scripted({"nba-slate": slate_outcome("[game](/nba/game/7)")}))
    assert (run.recall, run.cited, run.searches) == (None, None, 0)
    assert len(runner.format_case(run).splitlines()) == 1


def test_the_summary_adds_retrieval_lines_only_with_a_mode():
    runs = run_all([DEVIG, SLATE], scripted({
        "docs-devig": docs_outcome("No citation here.", ("docs/glossary.md", "De-vig")),
        "nba-slate": slate_outcome("[game](/nba/game/7)"),
    }))
    search = runner.format_summary(runs, "claude-haiku-5-5", NOW, "search").splitlines()
    assert search[3] == "Mode search: 1 search_docs calls, 0 Voyage tokens, $0.00200 per question"
    assert search[4] == "Answerable: recall@4 1 of 1, cited 0 of 1, $0.00200 per question"
    full = runner.format_summary(runs, "claude-haiku-5-5", NOW, "full").splitlines()
    assert full[4] == "Answerable: cited 0 of 1, $0.00200 per question"
    assert len(runner.format_summary(runs, "claude-haiku-5-5", NOW).splitlines()) == 4


def test_results_json_records_the_mode_and_the_scores():
    runs = run_all([DEVIG], scripted({"docs-devig": docs_outcome(
        "(docs/glossary.md, De-vig)", ("docs/glossary.md", "De-vig"),
    )}))
    data = runner.results_json(runs, "claude-haiku-5-5", NOW, "retrieval", "search")
    assert (data["file"], data["mode"], data["answerable"], data["recall_hits"], data["cited"]) == (
        "retrieval", "search", 1, 1, 1,
    )
    assert data["search_calls"] == 1 and data["cost_per_question_usd"] == 0.002
    assert (data["cases"][0]["recall_hit"], data["cases"][0]["cited"], data["cases"][0]["searches"]) == (True, True, 1)
    assert runner.results_json(runs, "m", NOW, "retrieval", "tools")["recall_hits"] is None


def answer_once(mode, system=None):
    sessions = []

    @asynccontextmanager
    async def session_factory():
        sessions.append("opened")
        yield None

    client = FakeClient(_message(_text("ok")))
    config = SETTINGS.model_copy(update={"voyage_api_key": "test-key"})
    answer = runner.make_answer(client, config, session_factory, None, NOW, mode, system)
    run_all([OFF_TOPIC], answer)
    return client.messages.calls[0]


def test_each_mode_sends_its_own_tools_and_prompt():
    from app.services.ask.loop import SYSTEM, SYSTEM_WITH_SEARCH

    tools_request, search_request = answer_once("tools"), answer_once("search")
    assert (tools_request["tools"], tools_request["system"]) == (tools.TOOLS, SYSTEM)
    assert search_request["tools"] is tools.TOOLS_WITH_SEARCH and search_request["system"] is SYSTEM_WITH_SEARCH
    override = [{"type": "text", "text": "FULL", "cache_control": {"type": "ephemeral"}}]
    full_request = answer_once("full", override)
    assert full_request["tools"] is tools.TOOLS and full_request["system"] is override


def test_the_full_context_prompt_holds_every_corpus_section():
    from app.ingest.doc_chunks import load_corpus
    from app.services.ask.prompt import SYSTEM_PROMPT

    [block] = runner.full_context_system()
    text = block["text"]
    assert text.startswith(SYSTEM_PROMPT) and block["cache_control"] == {"type": "ephemeral"}
    assert "[(docs/glossary.md, De-vig)]" in text
    assert all(f"[({chunk.source}, {chunk.heading})]" in text for chunk in load_corpus())


def test_the_retrieval_file_dry_runs_and_search_mode_needs_a_voyage_key(capsys, monkeypatch):
    assert runner.main(["--dry-run", "--file", "retrieval"]) == 0
    assert "16 cases valid" in capsys.readouterr().out
    monkeypatch.setattr(runner.settings, "voyage_api_key", "")
    assert runner.main(["--confirm-spend", "--file", "retrieval", "--mode", "search"]) == 2
    assert "needs VOYAGE_API_KEY" in capsys.readouterr().err


def test_recall_scores_hit_at_1_hit_at_4_and_misses():
    from app.core.ask_docs import DocHit
    from app.core.ask_eval import score_recall

    def hits(*headings):
        return [DocHit("docs/glossary.md", heading, 0, "t", 0.2 + n / 10) for n, heading in enumerate(headings)]

    first = score_recall(DEVIG, hits("De-vig", "Edge"))
    fourth = score_recall(DEVIG, hits("Edge", "CLV", "ELO", "De-vig", "Other"))
    fifth = score_recall(DEVIG, hits("Edge", "CLV", "ELO", "Other", "De-vig"))
    empty = score_recall(DEVIG, [])
    assert (first.hit_at_1, first.hit_at_4, first.best_distance, first.nearest) == (
        True, True, 0.2, ("docs/glossary.md", "De-vig"),
    )
    assert (fourth.hit_at_1, fourth.hit_at_4) == (False, True)
    assert (fifth.hit_at_1, fifth.hit_at_4) == (False, False)
    assert (empty.hit_at_4, empty.best_distance, empty.nearest) == (False, None, None)


def test_run_recall_embeds_answerable_questions_once_and_searches_each():
    from app.core.ask_docs import DocHit
    from app.services.ask.embeddings import Embeddings

    batches, searched = [], []

    async def embed_texts(texts):
        batches.append(list(texts))
        return Embeddings(tuple((float(n),) for n in range(len(texts))), 9)

    async def search(vector):
        searched.append(vector)
        return [DocHit("docs/glossary.md", "De-vig", 0, "t", 0.3)]

    scores, tokens = asyncio.run(runner.run_recall([SLATE, DEVIG], embed_texts, search))
    assert batches == [["What is de-vig?"]] and searched == [(0.0,)]
    assert tokens == 9 and [score.case_id for score in scores] == ["docs-devig"]
    text = runner.format_recall(scores, tokens, 0.06, NOW)
    assert text.splitlines()[0] == "HIT@1 docs-devig  0.3000  docs/glossary.md > De-vig"
    assert "Recall@4 1 of 1, hit@1 1 of 1" in text and "no Claude call" in text
    assert runner.recall_json(scores, tokens, NOW)["hit_at_4"] == 1


def test_recall_refuses_without_answerable_cases_spend_or_a_key(capsys, monkeypatch):
    assert runner.main(["--recall"]) == 2
    assert "use --file retrieval" in capsys.readouterr().err
    assert runner.main(["--file", "retrieval", "--recall"]) == 2
    assert "--recall embeds 10 questions with Voyage" in capsys.readouterr().err
    monkeypatch.setattr(runner.settings, "voyage_api_key", "")
    assert runner.main(["--file", "retrieval", "--recall", "--confirm-spend"]) == 2
    assert "needs VOYAGE_API_KEY" in capsys.readouterr().err


# Ground truth (the "who plays tonight" check against today's games in the database).
TRUTH_NOW = dt.datetime(2026, 12, 17, 17, 40, tzinfo=dt.UTC)
TONIGHT = EvalCase(
    id="nba-slate-tonight", question="Who plays in the NBA tonight?",
    expect_tools=(ToolExpectation("get_slate", {"sport": "nba"}),), ground_truth="nba_tonight",
)
LAKERS_CELTICS = runner.TruthGame(101, "LAL", "BOS", "Los Angeles Lakers", "Boston Celtics")


def truth_loader(refreshed_at, games=(LAKERS_CELTICS,)):
    async def load(case):
        return runner.SlateTruth(dt.date(2026, 12, 17), games, refreshed_at)
    return load


def run_truth(case, answer, loader):
    async def collect():
        return [run async for run in runner.run_cases([case], answer, PRICES, loader, TRUTH_NOW)]
    return asyncio.run(collect())


def test_stale_games_data_stops_the_case_before_the_paid_call():
    def never_called(case, usage):
        raise AssertionError("the model must not be asked when the data is stale")

    [run] = run_truth(TONIGHT, never_called, truth_loader(dt.datetime(2026, 12, 15, 13, 0, tzinfo=dt.UTC)))
    assert run.stale and not run.passed
    assert run.cost_usd == 0.0 and run.usage.requests == 0
    assert runner.format_case(run).startswith("STALE nba-slate-tonight")
    assert "Passed 0 of 1 (1 stale, no verdict)" in runner.format_summary([run], "m", TRUTH_NOW)
    assert runner.exit_code([run]) == 1


def test_no_games_on_a_full_slate_now_fails():
    fresh = truth_loader(dt.datetime(2026, 12, 17, 13, 0, tzinfo=dt.UTC))
    answer = scripted({"nba-slate-tonight": slate_outcome("There are no NBA games tonight.")})
    [run] = run_truth(TONIGHT, answer, fresh)
    assert run.result.passed and not run.passed
    assert "ground truth: missing game Lakers @ Celtics (101)" in runner.format_case(run)
    assert runner.results_json([run], "m", TRUTH_NOW)["cases"][0]["ground_truth"] == "fail"


def test_naming_tonights_game_passes():
    fresh = truth_loader(dt.datetime(2026, 12, 17, 13, 0, tzinfo=dt.UTC))
    answer = scripted({"nba-slate-tonight": slate_outcome("[Lakers @ Celtics](/nba/game/101)", '{"url": "/nba/game/101"}')})
    [run] = run_truth(TONIGHT, answer, fresh)
    assert run.passed and run.truth.status == "pass"


def test_cases_without_ground_truth_never_load_it():
    async def must_not_load(case):
        raise AssertionError("only ground-truth cases load the truth")

    answer = scripted({"nba-slate": slate_outcome("[Lakers](/nba/game/7)")})
    [run] = run_truth(SLATE, answer, must_not_load)
    assert run.passed and run.truth is None


def test_a_ground_truth_case_without_a_loader_errors_instead_of_passing():
    def never_called(case, usage):
        raise AssertionError("the model must not be asked without its ground truth")

    [run] = run_all([TONIGHT], never_called)
    assert not run.passed
    assert run.error == "nba_tonight ground truth needs a truth loader and a run time; nothing was checked"
    assert runner.exit_code([run]) == 1
