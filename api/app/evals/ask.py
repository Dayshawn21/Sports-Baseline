"""Run the Ask Lineform evals (47e): every question in ask_questions.json through
the real tool loop, against the local database and the real Anthropic API, then
check each answer and print a pass rate and the estimated cost. Every real run
is a paid request, so it needs --confirm-spend. Never part of Verify or CI.

    python -m app.evals.ask --dry-run
    python -m app.evals.ask --confirm-spend
    python -m app.evals.ask --confirm-spend --only nba-slate-tonight --out
    python -m app.evals.ask --file retrieval --mode search --confirm-spend --out
    python -m app.evals.ask --file retrieval --recall --confirm-spend --out

Modes (71d): `tools` sends today's six tools; `search` adds search_docs (needs
VOYAGE_API_KEY); `full` sends the six tools with every doc in the system prompt.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import anthropic
import httpx
from anthropic import AsyncAnthropic
from anthropic.types import TextBlockParam
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, settings
from app.core.ask_cost import AskPrices, estimate_cost_usd
from app.core.ask_docs import DocHit, full_context_prompt
from app.core.ask_eval import (
    SEARCH_TOOL,
    CaseResult,
    EvalCase,
    EvalFileError,
    OutcomeView,
    RecallScore,
    ToolCallView,
    check_case,
    cites,
    parse_cases,
    recall_hit,
    score_recall,
)
from app.core.ask_ground_truth import SlateTruth, TruthGame, TruthResult, check_tonight, eastern_date, is_fresh
from app.core.ask_messages import CENTRAL, AskUsage
from app.core.production_settings import is_production
from app.ml.registry import ModelRegistry
from app.repositories import data_freshness as freshness_repo
from app.repositories import nba as nba_repo
from app.services.ask.client import AskNotConfigured, ask_prices, make_client
from app.services.ask.embeddings import EmbeddingError, Embeddings, QueryEmbedder, embed
from app.services.ask.loop import AskOutcome, run_ask
from app.services.ask.prompt import SYSTEM_PROMPT
from app.services.ask.tools import EXECUTORS, ToolContext

QUESTIONS_PATH = Path(__file__).with_name("ask_questions.json")
RETRIEVAL_PATH = Path(__file__).with_name("ask_retrieval_questions.json")
QUESTION_FILES = {"questions": QUESTIONS_PATH, "retrieval": RETRIEVAL_PATH}
Mode = Literal["tools", "search", "full"]
MODES: tuple[Mode, ...] = ("tools", "search", "full")
API_DIR = Path(__file__).resolve().parents[2]
RESULTS_DIR = API_DIR / "data" / "ask-evals"
MODELS_DIR = API_DIR / "models"

Answer = Callable[[EvalCase, AskUsage], Awaitable[AskOutcome]]
EmbedTexts = Callable[[Sequence[str]], Awaitable[Embeddings]]
Search = Callable[[Sequence[float]], Awaitable[list[DocHit]]]
SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]
TruthLoader = Callable[[EvalCase], Awaitable[SlateTruth]]


class SetupError(Exception):
    """A problem found before any question is asked; the CLI exits 2."""


@dataclass
class CaseRun:
    case: EvalCase
    usage: AskUsage
    cost_usd: float
    outcome: AskOutcome | None = None
    result: CaseResult | None = None
    error: str | None = None
    truth: TruthResult | None = None
    truth_note: str | None = None

    @property
    def stale(self) -> bool:
        return self.truth is not None and self.truth.status == "stale"

    @property
    def passed(self) -> bool:
        truth_ok = self.truth is None or self.truth.status == "pass"
        return self.result is not None and self.result.passed and truth_ok

    @property
    def searches(self) -> int:
        return sum(call.name == SEARCH_TOOL for call in self.outcome.tool_calls) if self.outcome else 0

    @property
    def recall(self) -> bool | None:
        """In-loop recall@4; None without expected sources. An errored case is a miss."""
        if not self.case.expect_sources:
            return None
        return recall_hit(self.case, outcome_view(self.outcome).tool_calls) if self.outcome else False

    @property
    def cited(self) -> bool | None:
        if not self.case.expect_sources:
            return None
        return bool(cites(self.case, self.outcome.text)) if self.outcome else False


def load_cases(path: Path = QUESTIONS_PATH) -> list[EvalCase]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SetupError(f"cannot read {path.name}: {error}") from error
    try:
        return parse_cases(raw, EXECUTORS.keys())
    except EvalFileError as error:
        raise SetupError(f"{path.name}: {error}") from error


def select_cases(cases: Sequence[EvalCase], only: str | None) -> list[EvalCase]:
    if not only:
        return list(cases)
    wanted = [part.strip() for part in only.split(",") if part.strip()]
    known = {case.id for case in cases}
    unknown = [case_id for case_id in wanted if case_id not in known]
    if unknown:
        raise SetupError(f"--only names unknown cases: {', '.join(unknown)}")
    return [case for case in cases if case.id in wanted]


def outcome_view(outcome: AskOutcome) -> OutcomeView:
    return OutcomeView(
        text=outcome.text,
        stop=outcome.stop,
        tool_calls=tuple(ToolCallView(c.name, c.input, c.is_error, c.content) for c in outcome.tool_calls),
    )


def full_context_system(base: str = SYSTEM_PROMPT) -> list[TextBlockParam]:
    from app.ingest.doc_chunks import load_corpus

    return [{"type": "text", "text": full_context_prompt(base, load_corpus()), "cache_control": {"type": "ephemeral"}}]


def make_answer(
    client: AsyncAnthropic, config: Settings, sessions: SessionFactory,
    registry: ModelRegistry | None, now: dt.datetime, mode: Mode = "tools",
    system: list[TextBlockParam] | None = None,
) -> Answer:
    """Each case gets its own database session, so one case's failed
    transaction never leaks into the next. In `search` mode each case gets its
    own QueryEmbedder, so the three-search cap is per question, as in the app."""
    async def answer(case: EvalCase, usage: AskUsage) -> AskOutcome:
        async with sessions() as db, httpx.AsyncClient() as http:
            docs = QueryEmbedder(config, http, usage) if mode == "search" else None
            ctx = ToolContext(db, registry, now, is_production(config.api_env), docs=docs)
            return await run_ask(client, case.question, ctx, config, usage=usage, system_override=system)
    return answer


async def nba_tonight_truth(db: AsyncSession, now: dt.datetime) -> SlateTruth:
    """Today's games from their own query, never through the slate tool, which
    skips ahead to the next date with games on an off night."""
    date = eastern_date(now)
    rows = await nba_repo.get_games_on(db, date)
    (written,) = await freshness_repo.newest_writes(db, ["nba games"])
    games = tuple(
        TruthGame(int(str(row["game_id"])), str(row["away_team"]), str(row["home_team"]),
                  str(row["away_team_name"]), str(row["home_team_name"]))
        for row in rows
    )
    return SlateTruth(date, games, written.newest)


def _stale_note(truth: SlateTruth) -> str:
    refreshed = truth.refreshed_at.astimezone(CENTRAL).strftime("%Y-%m-%d %H:%M CT") if truth.refreshed_at else "never"
    return f"stale data: NBA games last refreshed {refreshed}; run the NBA ingest, then rerun. No API call made."


async def run_case(
    case: EvalCase, answer: Answer, prices: AskPrices,
    truth: TruthLoader | None = None, now: dt.datetime | None = None,
) -> CaseRun:
    """A ground-truth case loads its truth first, so stale data stops it before the paid call."""
    usage = AskUsage()
    if case.ground_truth and (truth is None or now is None):
        error = f"{case.ground_truth} ground truth needs a truth loader and a run time; nothing was checked"
        return CaseRun(case, usage, 0.0, error=error)
    slate = await truth(case) if truth is not None and case.ground_truth else None
    if slate is not None and now is not None and not is_fresh(slate.refreshed_at, now):
        return CaseRun(case, usage, 0.0, truth=TruthResult("stale"), truth_note=_stale_note(slate))
    try:
        outcome = await answer(case, usage)
    except anthropic.APIError as error:
        # Usage is shared with the loop, so tokens spent before the failure still count.
        return CaseRun(case, usage, estimate_cost_usd(usage, prices), error=f"{type(error).__name__}: {error}")
    judged = check_tonight(outcome.text, slate, now) if slate is not None and now is not None else None
    return CaseRun(
        case, usage, estimate_cost_usd(usage, prices),
        outcome=outcome, result=check_case(case, outcome_view(outcome)), truth=judged,
    )


async def run_cases(
    cases: Sequence[EvalCase], answer: Answer, prices: AskPrices,
    truth: TruthLoader | None = None, now: dt.datetime | None = None,
) -> AsyncIterator[CaseRun]:
    for case in cases:
        yield await run_case(case, answer, prices, truth, now)


def total_tokens(usage: AskUsage) -> int:
    return (usage.input_tokens + usage.output_tokens
            + usage.cache_read_input_tokens + usage.cache_creation_input_tokens)


def format_case(run: CaseRun) -> str:
    if run.error is not None:
        return f"ERROR {run.case.id}\n    ! {run.error}"
    if run.stale:
        return f"STALE {run.case.id}\n    ! {run.truth_note}"
    assert run.outcome is not None and run.result is not None
    tools = ", ".join(call.name for call in run.outcome.tool_calls) or "none"
    lines = [
        f"{'PASS' if run.passed else 'FAIL'} {run.case.id}  {run.outcome.stop}  tools: {tools}  "
        f"{run.usage.requests} req  {total_tokens(run.usage):,} tok  ${run.cost_usd:.4f}"
    ]
    if run.case.expect_sources:
        found = ("hit" if run.recall else "miss") if run.searches else "no search"
        lines.append(f"    recall@4: {found}  cited: {'yes' if run.cited else 'no'}")
    lines += [f"    - {failure}" for failure in run.result.failures]
    if run.truth is not None:
        lines += [f"    - ground truth: {failure}" for failure in run.truth.failures]
    if run.result.ungrounded_numbers:
        lines.append(f"    ? ungrounded numbers: {', '.join(run.result.ungrounded_numbers)}")
    return "\n".join(lines)


def run_stamp(now: dt.datetime) -> str:
    local = now.astimezone(CENTRAL)
    return f"{local:%Y-%m-%d} {local.hour % 12 or 12}:{local.minute:02d} {'AM' if local.hour < 12 else 'PM'} CT"


def total_usage(runs: Sequence[CaseRun]) -> AskUsage:
    usage = AskUsage()
    for run in runs:
        usage.requests += run.usage.requests
        usage.input_tokens += run.usage.input_tokens
        usage.output_tokens += run.usage.output_tokens
        usage.cache_read_input_tokens += run.usage.cache_read_input_tokens
        usage.cache_creation_input_tokens += run.usage.cache_creation_input_tokens
        usage.embedding_tokens += run.usage.embedding_tokens
    return usage


@dataclass(frozen=True)
class RetrievalScore:
    answerable: int
    recall_hits: int
    cited: int
    searches: int
    cost_per_question: float
    cost_per_answerable: float | None


def retrieval_score(runs: Sequence[CaseRun]) -> RetrievalScore:
    answerable = [run for run in runs if run.case.expect_sources]
    total = sum(run.cost_usd for run in runs)
    return RetrievalScore(
        answerable=len(answerable),
        recall_hits=sum(bool(run.recall) for run in answerable),
        cited=sum(bool(run.cited) for run in answerable),
        searches=sum(run.searches for run in runs),
        cost_per_question=total / len(runs) if runs else 0.0,
        cost_per_answerable=sum(run.cost_usd for run in answerable) / len(answerable) if answerable else None,
    )


def format_summary(runs: Sequence[CaseRun], model: str, now: dt.datetime, mode: Mode | None = None) -> str:
    """`mode` adds the retrieval lines; without it the summary reads as it did before 71d."""
    usage = total_usage(runs)
    passed = sum(run.passed for run in runs)
    errors = sum(run.error is not None for run in runs)
    stale = sum(run.stale for run in runs)
    notes = [f"{errors} error{'s' if errors != 1 else ''}"] if errors else []
    notes += [f"{stale} stale, no verdict"] if stale else []
    lines = [
        f"Passed {passed} of {len(runs)}" + (f" ({', '.join(notes)})" if notes else ""),
        f"Requests {usage.requests}, input {usage.input_tokens:,}, output {usage.output_tokens:,}, "
        f"cache read {usage.cache_read_input_tokens:,}, cache write {usage.cache_creation_input_tokens:,}",
        f"Estimated cost ${sum(run.cost_usd for run in runs):.4f}",
    ]
    if mode is not None:
        score = retrieval_score(runs)
        lines.append(f"Mode {mode}: {score.searches} search_docs calls, {usage.embedding_tokens:,} Voyage tokens, "
                     f"${score.cost_per_question:.5f} per question")
        if score.answerable:
            recall = f"recall@4 {score.recall_hits} of {score.answerable}, " if mode == "search" else ""
            lines.append(f"Answerable: {recall}cited {score.cited} of {score.answerable}, "
                         f"${score.cost_per_answerable:.5f} per question")
    lines.append(f"Run {run_stamp(now)}, model {model}")
    return "\n".join(lines)


def results_json(
    runs: Sequence[CaseRun], model: str, now: dt.datetime, file: str = "questions", mode: Mode = "tools",
) -> dict[str, object]:
    score = retrieval_score(runs)
    return {
        "run_at": now.isoformat(),
        "model": model,
        "file": file,
        "mode": mode,
        "passed": sum(run.passed for run in runs),
        "total": len(runs),
        "stale": sum(run.stale for run in runs),
        "cost_usd": round(sum(run.cost_usd for run in runs), 6),
        "cost_per_question_usd": round(score.cost_per_question, 6),
        "embedding_tokens": total_usage(runs).embedding_tokens,
        "search_calls": score.searches,
        "answerable": score.answerable,
        "recall_hits": score.recall_hits if mode == "search" else None,
        "cited": score.cited,
        "cost_per_answerable_usd": round(score.cost_per_answerable, 6) if score.cost_per_answerable is not None else None,
        "cases": [
            {
                "id": run.case.id,
                "question": run.case.question,
                "passed": run.passed,
                "error": run.error,
                "stop": run.outcome.stop if run.outcome else None,
                "answer": run.outcome.text if run.outcome else None,
                "tool_calls": [
                    {"name": c.name, "input": c.input, "is_error": c.is_error}
                    for c in (run.outcome.tool_calls if run.outcome else [])
                ],
                "failures": list(run.result.failures) if run.result else [],
                "ground_truth": run.truth.status if run.truth else None,
                "ground_truth_failures": list(run.truth.failures) if run.truth else [],
                "ungrounded_numbers": list(run.result.ungrounded_numbers) if run.result else [],
                "requests": run.usage.requests,
                "tokens": total_tokens(run.usage),
                "embedding_tokens": run.usage.embedding_tokens,
                "cost_usd": round(run.cost_usd, 6),
                "searches": run.searches,
                "recall_hit": run.recall,
                "cited": run.cited,
            }
            for run in runs
        ],
    }


async def run_recall(
    cases: Sequence[EvalCase], embed_texts: EmbedTexts, search: Search,
) -> tuple[list[RecallScore], int]:
    """Retrieval alone (71d): each answerable case's question, embedded as a
    query in one request and searched directly. Returns the scores and tokens."""
    answerable = [case for case in cases if case.expect_sources]
    result = await embed_texts([case.question for case in answerable])
    scores = [score_recall(case, await search(vector)) for case, vector in zip(answerable, result.vectors)]
    return scores, result.total_tokens


def format_recall(scores: Sequence[RecallScore], tokens: int, price_per_mtok: float, now: dt.datetime) -> str:
    lines = []
    for score in scores:
        mark = "HIT@1" if score.hit_at_1 else "HIT@4" if score.hit_at_4 else "MISS "
        nearest = f"{score.nearest[0]} > {score.nearest[1]}" if score.nearest else "nothing stored"
        distance = f"{score.best_distance:.4f}" if score.best_distance is not None else "-"
        lines.append(f"{mark} {score.case_id}  {distance}  {nearest}")
    lines += [
        "",
        f"Recall@4 {sum(s.hit_at_4 for s in scores)} of {len(scores)}, "
        f"hit@1 {sum(s.hit_at_1 for s in scores)} of {len(scores)}",
        f"Voyage {tokens:,} tokens, about ${tokens * price_per_mtok / 1_000_000:.6f}; no Claude call",
        f"Run {run_stamp(now)}",
    ]
    return "\n".join(lines)


def recall_json(scores: Sequence[RecallScore], tokens: int, now: dt.datetime) -> dict[str, object]:
    return {
        "run_at": now.isoformat(),
        "mode": "recall",
        "total": len(scores),
        "hit_at_4": sum(score.hit_at_4 for score in scores),
        "hit_at_1": sum(score.hit_at_1 for score in scores),
        "embedding_tokens": tokens,
        "cases": [
            {
                "id": score.case_id, "hit_at_1": score.hit_at_1, "hit_at_4": score.hit_at_4,
                "best_distance": score.best_distance, "nearest": list(score.nearest) if score.nearest else None,
            }
            for score in scores
        ],
    }


async def _recall(cases: list[EvalCase], out: bool) -> int:
    from sqlalchemy import text

    from app.db.pool import SessionLocal, engine
    from app.repositories.doc_chunks import nearest_chunks

    now = dt.datetime.now(dt.UTC)
    try:
        async with httpx.AsyncClient() as http, SessionLocal() as db:
            await db.execute(text("SET TRANSACTION READ ONLY"))

            async def embed_texts(texts: Sequence[str]) -> Embeddings:
                return await embed(texts, "query", settings=settings, client=http)

            async def search(vector: Sequence[float]) -> list[DocHit]:
                return await nearest_chunks(db, vector)

            scores, tokens = await run_recall(cases, embed_texts, search)
            await db.rollback()
    except EmbeddingError as error:
        print(f"Voyage failed: {error}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()
    print(format_recall(scores, tokens, settings.voyage_price_per_mtok, now))
    if out:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        path = RESULTS_DIR / f"{now.astimezone(CENTRAL):%Y%m%d-%H%M%S}-retrieval-recall.json"
        path.write_text(json.dumps(recall_json(scores, tokens, now), indent=2), encoding="utf-8")
        print(f"Results: {path}")
    return 0


def exit_code(runs: Sequence[CaseRun]) -> int:
    return 0 if runs and all(run.passed for run in runs) else 1


def write_results(runs: Sequence[CaseRun], model: str, now: dt.datetime, file: str, mode: Mode) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{now.astimezone(CENTRAL):%Y%m%d-%H%M%S}-{file}-{mode}.json"
    path.write_text(json.dumps(results_json(runs, model, now, file, mode), indent=2), encoding="utf-8")
    return path


async def _run(cases: list[EvalCase], out: bool, file: str, mode: Mode) -> int:
    # Imported here so --dry-run and the tests never build a database engine.
    from app.db.pool import SessionLocal, engine

    try:
        client = make_client(settings)
    except AskNotConfigured as error:
        print(f"{error}: add it to api/app/.env", file=sys.stderr)
        return 2
    now = dt.datetime.now(dt.UTC)
    system = full_context_system() if mode == "full" else None
    answer = make_answer(client, settings, SessionLocal, ModelRegistry(MODELS_DIR), now, mode, system)
    async def load_truth(case: EvalCase) -> SlateTruth:
        async with SessionLocal() as db:
            await freshness_repo.set_read_only(db)
            return await nba_tonight_truth(db, now)

    runs: list[CaseRun] = []
    try:
        async for run in run_cases(cases, answer, ask_prices(settings), load_truth, now):
            runs.append(run)
            print(format_case(run), flush=True)
    finally:
        await client.close()
        await engine.dispose()
    print()
    print(format_summary(runs, settings.ask_model, now, mode))
    if out:
        print(f"Results: {write_results(runs, settings.ask_model, now, file, mode)}")
    return exit_code(runs)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="validate the questions; no API call")
    parser.add_argument("--confirm-spend", action="store_true", help="required for a real, paid run")
    parser.add_argument("--only", help="comma-separated case ids to run")
    parser.add_argument("--out", action="store_true", help="also write results JSON to api/data/ask-evals/")
    parser.add_argument("--file", choices=list(QUESTION_FILES), default="questions", help="which case file to run")
    parser.add_argument("--mode", choices=list(MODES), default="tools", help="tools, search or full (see above)")
    parser.add_argument("--recall", action="store_true",
                        help="score retrieval alone for cases with expected sources: Voyage only, no Claude")
    args = parser.parse_args(argv)
    try:
        cases = select_cases(load_cases(QUESTION_FILES[args.file]), args.only)
    except SetupError as error:
        print(error, file=sys.stderr)
        return 2
    if args.dry_run:
        for case in cases:
            print(f"{case.id}: {case.question}")
        print(f"\n{len(cases)} case{'s' if len(cases) != 1 else ''} valid; no API call made")
        return 0
    if args.recall and not any(case.expect_sources for case in cases):
        print("--recall needs cases with expected sources: use --file retrieval", file=sys.stderr)
        return 2
    if not args.confirm_spend:
        if args.recall:
            answerable = sum(bool(case.expect_sources) for case in cases)
            print(f"--recall embeds {answerable} questions with Voyage (paid): pass --confirm-spend", file=sys.stderr)
        else:
            print(f"{len(cases)} cases would each make paid API requests: pass --confirm-spend", file=sys.stderr)
        return 2
    if args.recall:
        if not settings.voyage_api_key:
            print("--recall needs VOYAGE_API_KEY: add it to api/app/.env", file=sys.stderr)
            return 2
        return asyncio.run(_recall(cases, args.out))
    if args.mode == "search" and not settings.voyage_api_key:
        print("--mode search needs VOYAGE_API_KEY: add it to api/app/.env", file=sys.stderr)
        return 2
    return asyncio.run(_run(cases, args.out, args.file, args.mode))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(main())
