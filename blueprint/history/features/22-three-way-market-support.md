# Feature: Three-way market support

**From build-plan:** feature 22
**Build attempt:** 1
**Status:** verified - all steps done; independent re-review passed at `16808ba6`; `0059` applied on Neon 2026-12-02; ready for `/complete`
**Branch:** `feature/three-way-market-support`
**Worktree:** `.claude/worktrees/22-three-way-market-support` (the main folder's
spec holds the unfinished tennis ELO v4 fix, so this item lives in its own
checkout)

## Goal

Make draws a first-class outcome in the three places the build plan names, so
item 23 (soccer) is an extension rather than a rewrite:

- **De-vigging:** remove the margin from a market with any number of outcomes,
  not just two.
- **The ensemble:** a sport-neutral, pure blend of a market probability vector
  and a model probability vector over the same outcomes (home / draw / away).
- **The schema:** `sport_game_odds` can store a three-way moneyline (home,
  draw, away) beside the existing two-way markets, through the one shared
  writer.

Nothing user-visible changes. No sport writes or reads a three-way row in this
item; tennis, NFL, NBA and NHL behave exactly as before.

## In scope

- `devig_n_way`, `overround_n_way` and `implied_probs_from_american` in
  `app/core/odds.py`; `devig_two_way` and `overround` keep their signatures
  and results and delegate to the n-way versions.
- A new pure module `app/core/outcome_blend.py` with a log-linear pool over
  n outcomes, whose two-outcome case equals the tennis 26d log-odds blend.
- Migration `0059`: two nullable columns on `sport_game_odds`
  (`draw_odds`, `draw_market_prob`), the market check widened to admit
  `moneyline_3way`, and a check that the draw columns are filled exactly for
  that market.
- `GameMarket` gains optional draw fields with validation; the shared writer
  `app/repositories/sport_game_odds.py` stores them.

## Out of scope

- Any soccer source, league, team, ingest, parser, model, coefficient fit,
  page or UI (item 23). Item 23 also chooses which provider's three-way
  market to parse; no parser in this item emits `moneyline_3way`.
- The tennis ensemble (`app/services/tennis/ensemble.py`), its `p1_*` /
  `p2_*` columns and the tennis `odds` table. Tennis has no draws; renaming
  its two-outcome columns would be a rewrite with no consumer.
- NHL's regulation (three-way) market and Bet365's Draw No Bet. 45a left them
  unstored; `nhl_odds._full_game` keeps rejecting draw-bearing markets.
- Alternative de-vig methods (power, Shin). See Notes.
- Kelly and EV changes: `kelly_fraction` and `expected_value` take one
  outcome's probability and price, which is already correct for a three-way
  market.
- Web types or components.

## Build loop

One step at a time, with one review packet after all steps (the default
`workflow.stepReview: feature`; there is no `blueprint/config.json`). Checkpoint
commits are off by default; `/complete` makes the feature commit. The
migration selects the independent-review gate (`when-sensitive`).
Steps 1 and 2 add `app/core/` logic, so their tests are written first and shown
failing before the code.

## Build steps

- [x] **Step 1 - N-way de-vig (test first).** In `app/core/odds.py`:
  - `devig_n_way(raw: Sequence[float]) -> tuple[float, ...]`: proportional
    normalization, the method `devig_two_way` already uses. Fewer than two
    outcomes raises `ValueError`; a non-positive total returns the uniform
    `1/n` vector (generalizing today's `0.5, 0.5` fallback).
  - `overround_n_way(raw: Sequence[float]) -> float`: `sum(raw) - 1`.
  - `implied_probs_from_american(odds: Sequence[int]) -> tuple[float, ...]`.
  - `devig_two_way`, `overround` and `implied_prob_from_american` delegate.

  *Done when:* new tests in `tests/test_odds.py` (a vigged three-way market
  sums to 1 and keeps its order; overround of a fair three-way market is 0;
  a typical 1X2 price set such as +150 / +230 / +190 de-vigs to the
  proportional values; one outcome raises; zero total gives thirds) fail
  first, then pass, and every existing `test_odds.py` test passes unchanged.

- [x] **Step 2 - Three-way blend (test first).** New `app/core/outcome_blend.py`:
  `log_linear_pool(market: Sequence[float], model: Sequence[float] | None,
  market_weight: float, model_weight: float) -> tuple[float, ...]`, computing
  `p_i proportional to market_i ** market_weight * model_i ** model_weight`,
  normalized. Inputs are floored at `1e-6` like `tennis_market_blend.logit`;
  `model=None` returns the market unchanged; mismatched lengths, fewer than
  two outcomes or a vector that does not sum to 1 within `1e-6` raise
  `ValueError`. No intercept and no clamp (item 23 fits weights and decides
  any clamp). Pure math, no I/O.

  *Done when:* `tests/test_outcome_blend.py` (written first, shown failing)
  passes: the result sums to 1; `model=None` and `model_weight=0` with
  `market_weight=1` return the market; for two outcomes the first entry equals
  `tennis_market_blend.market_anchored_prob` with the same coefficients for
  inputs inside its clamp; permuting outcomes permutes the result; a
  length mismatch raises.

- [x] **Step 3 - Schema and writer.**
  - Migration `api/app/db/migrations/versions/0059_sport_game_odds_three_way.py`
    (`down_revision` `0058`). Upgrade: add `draw_odds INTEGER NULL` and
    `draw_market_prob FLOAT NULL` (`sa.Float`, double precision in Postgres, like the other probability columns); replace `ck_sport_game_odds_market`
    with `market IN ('moneyline', 'spread', 'total', 'moneyline_3way')`; add
    `ck_sport_game_odds_draw_fields`:
    `(market = 'moneyline_3way') = (draw_odds IS NOT NULL)`, plus
    `(draw_odds IS NULL) = (draw_market_prob IS NULL)` (both draw columns or
    neither; F-96) and `market <> 'moneyline_3way' OR line IS NULL`. Existing rows satisfy
    both, so no data moves. Downgrade raises if any `moneyline_3way` row
    exists (the `0058` pattern), then restores the old check and drops the
    columns. The check's current value is `0020`'s, renamed by `0040` and
    never changed since.
  - `app/core/game_odds.py`: `GameMarket` gains `draw_odds: int | None = None`
    and `draw_market_prob: float | None = None` as trailing defaults, so every
    existing parser constructs it unchanged; `__post_init__` raises
    `ValueError` when the draw fields are set for any market but
    `moneyline_3way`, or missing (or `line` set) for it. `first_side` stays
    home and `second_side` away; the draw needs no side.
  - `app/repositories/sport_game_odds.py`: insert the two columns.

  *Done when:* `tests/test_migration_0059.py` checks the offline upgrade SQL
  (the widened market check, the draw-field check, no `UPDATE` or `DELETE`)
  and that downgrade raises before dropping anything; `tests/test_game_odds_core.py`
  covers the `GameMarket` validation; `tests/test_sport_game_odds_repository.py`
  shows a three-way market's draw values bound and a two-way market's bound as
  `None`; `tests/test_game_odds_characterization.py` and
  `tests/test_game_odds_runners.py` pass unchanged.

- [x] **Step 4 - Verify.** `npm --prefix web run verify && cd api && python -m pytest`.

  *Done when:* it passes.

- [x] **Step 4a - Repair F-96 (test first).** Tighten
  `ck_sport_game_odds_draw_fields` in `0059` so a two-way row cannot carry
  one draw column (Step 3 text above).
  *Done when:* `tests/test_migration_0059.py` asserts the new check string,
  fails against the old migration, then passes.

- [x] **Step 4b - Repair F-97 (test first).** `outcome_blend._check` rejects
  non-finite or negative entries.
  *Done when:* NaN, infinite and negative cases in
  `tests/test_outcome_blend.py` raise, failing first, then passing; Verify
  passes again.

- [x] **Step 5 - Apply migration 0059 on Neon (owner, separate yes).** One
  command at a time with an explicit `-c` config, per AGENTS.md. **This must
  happen before the branch reaches `master`**: the writer names the new
  columns on every insert, and the NFL, NBA and NHL odds workflows run from
  `master`, so pushing the code first would fail every game-odds write.

  *Done when:* Neon reports revision `0059`, `ck_sport_game_odds_market`
  admits `moneyline_3way`, and the `sport_game_odds` row count by sport and
  provider is unchanged before and after.

## Files / areas

| Path | Change |
|---|---|
| `api/app/core/odds.py` | n-way de-vig, overround, American conversion |
| `api/app/core/outcome_blend.py` | new: log-linear pool |
| `api/app/core/game_odds.py` | `GameMarket` draw fields and validation |
| `api/app/repositories/sport_game_odds.py` | writes the draw columns |
| `api/app/db/migrations/versions/0059_sport_game_odds_three_way.py` | new migration |
| `api/tests/test_odds.py` | n-way cases |
| `api/tests/test_outcome_blend.py` | new |
| `api/tests/test_game_odds_core.py`, `test_sport_game_odds_repository.py` | draw cases |
| `api/tests/test_migration_0059.py` | new |

Readers checked and unaffected: `app/repositories/nba.py`, `nfl.py`, `nhl.py`
and `services/nba|nhl/slate.py` filter by sport and partition or select by
`market`, so a soccer `moneyline_3way` row cannot reach them.

## Data / contracts

**`sport_game_odds` after `0059`**

| Column | Type | Rule |
|---|---|---|
| `market` | text | `moneyline`, `spread`, `total`, `moneyline_3way` |
| `first_side` / `second_side` | text | home / away for `moneyline_3way`; unchanged otherwise |
| `first_odds` / `second_odds` | integer (American) | home / away price |
| `first_market_prob` / `second_market_prob` | float | de-vigged home / away |
| `draw_odds` | integer, nullable | American draw price; set only for `moneyline_3way` |
| `draw_market_prob` | float, nullable | de-vigged draw; set only for `moneyline_3way` |
| `line` | numeric, nullable | always null for `moneyline_3way` |

For a `moneyline_3way` row the three de-vigged probabilities come from one
`devig_n_way` call and sum to 1. `moneyline_3way` means the 90-minute (regulation)
result with stoppage time, the standard 1X2; item 23 confirms its provider
settles it that way before storing a row. The stored name is internal and has
no rows yet, so it can still be renamed before item 23 writes one.

**`log_linear_pool`** returns a tuple in the input's outcome order. Callers own
the order; item 23 should use home, draw, away to match the columns.

## Testing

Pure-function tests for Steps 1 and 2 (test first), offline-SQL migration
tests in the `test_migration_0058.py` style, and mocked-session writer tests.
No test touches a database or a provider. The tennis ensemble's tests and the
game-odds characterization fixture must pass unchanged, which is the evidence
that nothing served moved.

**Baseline Verify on this worktree (2026-12-01, before any change):** web
verify (typecheck, tests, build) passed; API 6,841 passed. The worktree has no
`api/app/.env`, so the API half runs with CI's `DATABASE_URL=postgresql://localhost/ci`
and the main folder's venv (`C:\dev\SportAppV2\api\.venv`); without that
variable, collection fails on `Settings` (71 errors), which is setup, not code.

## Evidence

- Step 1: `tests/test_odds.py` failed first on the missing `devig_n_way`
  import, then 30 passed, the existing tests unchanged.
- Step 2: `tests/test_outcome_blend.py` failed first on the missing module,
  then 11 passed, including the two-outcome match with
  `market_anchored_prob` under the ATP coefficients.
- Step 3: the new `GameMarket`, writer and `0059` tests failed first (13),
  then the odds, blend, writer, migration, characterization, runner and
  provider suites passed (83). Offline upgrade SQL: two nullable columns, the
  market check widened to `moneyline_3way`, the draw-field check; no `UPDATE`
  or `DELETE`. Downgrade raises on any `moneyline_3way` row before dropping.
- Step 4 Verify (2026-12-01): web 131 files, 1,971 tests and build passed;
  API 6,869 passed (6,841 baseline plus 28 new), run with CI's dummy
  `DATABASE_URL` and the main folder's venv.
- Independent review at `daa80b01` passed with F-96 [P2] and F-97 [P3] open.
- Steps 4a and 4b: the new assertions failed first (old check string; NaN
  and negative vectors), then passed. Verify after the repairs: web 1,971
  tests and build passed; API 6,872 passed.

### Step 5 - Neon revision check (2026-12-02, read-only)

- Scratch `alembic.ini` with `script_location` set to this worktree's
  migrations, run from the main folder's `api/` (its `app/.env` holds the
  Neon URL; `env.py` imports `app` from the working folder).
- `alembic heads`: `0059 (head)`, one head.
- `alembic current` on Neon: `0058`. Pending: `0059` only. Not applied.

### Step 5 - migration applied (2026-12-02, owner-approved)

- Same scratch `alembic.ini` (worktree migrations, run from the main folder's
  `api/`). `heads`: `0059 (head)`; `current`: `0058`; owner said yes;
  `upgrade head`: `Running upgrade 0058 -> 0059`; `current`: `0059 (head)`.
- `sport_game_odds` rows by sport and provider, before and after (read-only
  query, identical): nba/the_odds_api_us 19,966; nfl/odds_api_io 14,637;
  nfl/the_odds_api_eu 1,806; nfl/the_odds_api_us 8,244; nhl/odds_api_io
  6,621 (51,274 total).
- After: `draw_odds` and `draw_market_prob` exist;
  `ck_sport_game_odds_market` admits `moneyline_3way`;
  `ck_sport_game_odds_draw_fields` matches the F-96 form.
- `master`'s writer does not name the draw columns, and they are nullable, so
  the crons still on `master` keep writing two-way rows that pass the new
  checks. Until this branch merges, alembic run from `master` alone cannot
  resolve Neon's `0059`.

## Notes for the AI

- **Must not break:** tennis `ENSEMBLE_VERSION` and served predictions, every
  NFL, NBA and NHL odds row and reader, the game-odds characterization fixture,
  `nhl_odds._full_game`'s draw rejection.
- **De-vig method.** Proportional normalization is kept because it is what
  every stored market uses today. Draws are where the favourite-longshot bias
  shows most, so item 23 may test power or Shin de-vigging in its own backtest;
  any change there is a new market-probability version, not an edit to this
  function.
- **Why `outcome_blend.py` and not a change to `ensemble.py`:** the tennis
  ensemble is tennis-shaped (tours, ELO gates, fitted groups) and has no draw.
  The pool is the n-outcome form of the 26d blend, so soccer can fit its own
  weights on it without touching tennis.
- Migration numbering: `0058` is the head on `master` and on Neon (after the
  tennis ELO v4 fix and Ask retrieval). If another branch claims `0059`
  first, renumber before applying.
- No em dashes in new content.
- Interview guide (if present on this machine): at `/complete`, update the
  passage on soccer and the two-outcome assumption to say draws are now
  supported in de-vigging, the blend and the odds schema, with soccer itself
  still not started.
- `project-overview.md` names Alembic `0058` as current; `/overview` picks up
  `0059` at its next regeneration.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":15211,"specSha256":"8dd1e07a037a5fc6d1c79f423266d9e37fde21bcb90722370dc982e13b6c6b33","branch":"refs/heads/feature/three-way-market-support","head":"12ca495d904374b93d259f43e84d4a9133667a06","baseRef":"refs/heads/master","baseCommit":"abf24d7b3b5b338f548a9b6c81527da674d013e0","sourceTree":"515691e6b0dd672b8593b9b7e922e544515097b8","landing":"local-merge","absentOptional":[]} -->

## Findings

### 22/F-85 [P3] closed - Every Ask question builds an httpx client even when search is off

**File:** api/app/services/ask/answer_stream.py:100
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `ask_frames` opens `httpx.AsyncClient()` for every question, then `docs_embedder` returns None when `VOYAGE_API_KEY` is unset, which is the live demo's state. Building a client creates a fresh SSL context (certificate bundle load) per question for nothing. The cost is small (milliseconds and short-lived memory on the 512 MB plan), not measured here.
**Suggested fix:** Open the client only when a Voyage key is configured (for example an `AsyncExitStack` or a `nullcontext` branch), or share one module-level client across questions. No current requirement is lost.
**Resolution:** `docs_embedder` (`api/app/services/ask/embeddings.py`) is now an async context manager that opens the `httpx.AsyncClient` only when `VOYAGE_API_KEY` is set and closes it on exit; with no key it yields None and builds nothing. `answer_stream.ask_frames`, `chat.py` and `preview.py` use it instead of opening their own client, and no longer import httpx. Tests written first and seen failing: `test_without_a_voyage_key_the_question_opens_no_http_client` (`tests/test_ask_route.py`, a client constructor that raises), plus `test_without_a_key_no_http_client_is_opened` and `test_with_a_key_the_embedder_owns_one_client_closed_on_exit` (`tests/test_ask_embeddings.py`). pytest 6,800 passed. The eval runner (`app/evals/ask.py`) still opens its own client, which is outside the question path. Awaiting re-review. Re-reviewed 2026-11-30 by an independent reviewer at `06057e52`: `git show 6a95fd56` and the current code match the Resolution. `docs_embedder` (`embeddings.py:152-161`) yields None before any client exists when the key is empty, and otherwise opens one `httpx.AsyncClient` in an `async with`, so it closes on normal exit, on error and on task cancellation (the Stop path). A grep of `api/app` finds no other `AsyncClient` on a question path: `answer_stream.py:99`, `chat.py:76` and `preview.py:58` go through `docs_embedder`, and none imports httpx; the only other Ask clients are the eval runner (`evals/ask.py:155`, `:368`), as stated. The three named tests exist, assert what is claimed (the route test patches `httpx.AsyncClient` to raise; the embedder tests count one open and one close), and pass. No new defect found. Verdict: holds, closed.

### 22/F-87 [P2] closed - The search prompt's citation example is the exact expected pair of an eval case

**File:** api/app/services/ask/prompt.py:56; api/app/core/ask_docs.py:61
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `DOCS_SECTION` (sent in `search` mode) and `FULL_CONTEXT_INTRO` (the `full` mode) both tell the model to cite "for example (docs/glossary.md, De-vig)". That is exactly the `expect_sources` pair of the retrieval case `docs-devig-meaning` (`api/app/evals/ask_retrieval_questions.json:8`), and `cites()` passes when the answer contains that path and heading. The cases were fixed in 71a before any retrieval code so the metrics would not be shaped by later choices, but the prompt written in 71c hands one case its citation. One of 10 answerable cases is 10 points of the published "cited" figures (README.md:116 and the study guide's eval section: 10 of 10 for full context and for the post-fix search rerun). The answer could cite the pair even with no search hit. Nothing in the README or spec discloses it.
**Suggested fix:** Change the example in both strings to a pair no retrieval case expects (or a placeholder such as "(docs/file.md, Heading)"), keeping the two strings mirrored, and either re-run the citation-bearing modes or note in the README and spec that `docs-devig-meaning`'s citation was primed by the prompt. Changing `DOCS_SECTION` changes the search-mode prompt (not the production six-tool prompt). Owner decision; it alters a measured prompt.
**Resolution:** Owner's choice 2026-11-30: disclose, do not change the measured prompt now. README (below the Retrieval table) and the study guide's eval section now say the citation example is one case's expected answer, so one cited result per docs run was primed; the interview guide says the same on disk. The prompt example itself is unchanged, so the finding stays open. Re-reviewed 2026-11-30 by /audit independent at `8cdb9ceb`: `DOCS_SECTION` (`prompt.py:56`) and `FULL_CONTEXT_INTRO` (`ask_docs.py:61`) still carry the example, so the status stays open by the owner's choice. The disclosure exists in both public write-ups (README.md:120-124, study guide :743-745) but overstates one row; recorded separately as F-89. Repair 2026-11-30 (owner's request): both citation examples, `DOCS_SECTION` (`api/app/services/ask/prompt.py:56`) and `FULL_CONTEXT_INTRO` (`api/app/core/ask_docs.py:61`), now read `(docs/ask-lineform-study-guide.md, Per-visitor daily limit)`, a section no retrieval case expects, and stay mirrored. `test_no_citation_example_is_an_eval_case_answer` (`api/tests/test_ask_search_docs.py`, written first and seen failing on the De-vig example) checks every expected pair against both prompts. The production six-tool prompt is unchanged (the section is sent only with a Voyage key). README and the study guide now say the published runs used the old example and have not been repeated; no paid rerun was made, so the cited figures stay as measured. Awaiting re-review. Re-reviewed 2026-11-30 by an independent reviewer at `06057e52`: `DOCS_SECTION` (`prompt.py:56`) and `FULL_CONTEXT_INTRO` (`ask_docs.py:60-61`) both now give `(docs/ask-lineform-study-guide.md, Per-visitor daily limit)`, mirrored, and neither contains De-vig. Checked all 10 `expect_sources` pairs in `ask_retrieval_questions.json` against both strings: no expected heading appears in either prompt at all (stricter than the test's exact-pair check), so `cites()`, which needs path and heading, cannot be satisfied by echoing the example; the example heading is a real study-guide section (`:644`) that no case expects and no case question asks about. `test_no_citation_example_is_an_eval_case_answer` passes, and the existing variant test pins the new example in `DOCS_SECTION`. README (`:121-127`) and the study guide (`:743-748`) say the published runs used the old example and were not repeated, which matches the record. The six-tool prompt is untouched (the section is appended only with search). No new defect found. Verdict: holds, closed.

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to merge while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### 22/F-92 [P3] closed - docs/commands.md gives the whole corpus two token sizes without naming the tokenizer

**File:** docs/commands.md:303; docs/commands.md:325; README.md:135
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** docs/commands.md:303 and README.md:135 size the inlined corpus at "about 39,000 tokens" (Claude tokens, measured from the full-mode run), while docs/commands.md:325 says "the whole corpus measured 26,314 tokens" (Voyage tokens from the first ingest, recorded in the spec, not in a results file). Both are real measurements, but neither names its tokenizer, so a reader cross-checking the public docs sees one corpus at two sizes 50% apart, the same kind of ambiguity F-90 repaired.
**Suggested fix:** Name the unit on each: "about 39,000 Claude input tokens" and "26,314 Voyage tokens". Docs only; no number changes.
**Resolution:** Each figure now names its unit: README.md:135 and docs/commands.md:303 say "about 39,000 Claude input tokens" (the full-context runs), and docs/commands.md:325-326 says the first full ingest measured "26,314 Voyage tokens", counted by Voyage's tokenizer, so it differs from the Claude figure. No number changed. Awaiting re-review. Re-reviewed 2026-11-30 by an independent reviewer at `06057e52`: `git show f56ce303` changes only the unit wording; 39,000 and 26,314 are unchanged. A `git grep` outside `blueprint/history` finds the corpus sizes only at README.md:147 ("about 39,000 Claude input tokens"; the Resolution's `:135` has since shifted with the F-87 and F-91 README edits), docs/commands.md:303 (same) and docs/commands.md:326 ("26,314 Voyage tokens", with the tokenizer note), each naming its unit; the study guide and glossary give no corpus token size. No new defect found. Verdict: holds, closed.

### 22/F-91 [P3] closed - Two retrieval cases and the corpus depend on audit-evidence sections of the findings ledger, which /complete resets

**File:** api/app/evals/ask_retrieval_questions.json:73; api/app/evals/ask_retrieval_questions.json:81; api/app/core/doc_chunks.py:14
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `CORPUS` includes `blueprint/context/findings.md`, and `docs-tennis-beat-market` and `docs-nfl-after-kickoff` expect its `## Tennis audit evidence, 2026-10-18` and `## NFL audit evidence, 2026-10-18` sections. The ledger is a generated workflow file: `.claude/skills/complete/SKILL.md` (Archive resolved findings) resets it to the canonical stub once no open, fixed or unverified entry remains, which deletes those evidence sections. When that happens `test_every_expected_source_is_a_stored_chunk_pair` (`api/tests/test_ask_retrieval_cases.py:47`) fails, both cases lose their answer, and the next ingest deletes those chunks. Every audit and /complete also edits this corpus file (the working tree's ledger already plans 8 re-embeds per `doc_chunks --dry-run`). Not reachable soon, since many open P2/P3 entries remain, but nothing records the coupling; docs/commands.md only says to re-ingest after a ledger edit.
**Suggested fix:** Either move the dated audit-evidence sections into a stable tracked doc (and point `CORPUS` and the two cases at it through a reported case change), or record the coupling in docs/commands.md and the /complete notes so a reset is preceded by that move. Owner decision; it touches the measured corpus and two fixed cases.
**Resolution:** Owner's choice 2026-11-30: move the evidence. `## Tennis audit evidence, 2026-10-18` and `## NFL audit evidence, 2026-10-18` moved verbatim from this ledger to the new tracked `docs/audit-evidence.md` (with a short intro), which joins `CORPUS` (`api/app/core/doc_chunks.py`). `docs-tennis-beat-market` and `docs-nfl-after-kickoff` now expect `docs/audit-evidence.md` with the same headings: a reported case change of the source path only, questions and rules unchanged; the 71d runs read the same text under the ledger's path. `## Full audit evidence, 2026-11-06` stays here because it heads live findings (F-42 on) and no case expects it. `test_no_case_expects_a_section_of_the_generated_findings_ledger` (`api/tests/test_ask_retrieval_cases.py`, written first and seen failing on `docs-tennis-beat-market`) keeps cases off this file. README and docs/commands.md list the new file, and commands.md says dated evidence goes there. Awaiting re-review. Re-reviewed 2026-11-30 by an independent reviewer at `06057e52`: lines 106-362 of `git show 0d6d52bb^:blueprint/context/findings.md` and `docs/audit-evidence.md` from its `## Tennis audit evidence, 2026-10-18` heading to the end (index blob) are byte-identical by `cmp` (257 lines, LF in the index). `CORPUS` lists `docs/audit-evidence.md`, and both cases (`ask_retrieval_questions.json:73`, `:81`) point there with unchanged headings, questions and rules. Apart from the new file, the case file and this entry, those headings appear only in the archived 71 probe tables (historical records), and `## Full audit evidence, 2026-11-06` is the only `##` section left here, expected by no case. `test_no_case_expects_a_section_of_the_generated_findings_ledger` and `test_every_expected_source_is_a_stored_chunk_pair` pass. Not a defect but pending: the stored `doc_chunks` still hold these sections under the ledger path until the next manual ingest, so `--recall` and search-mode runs would miss the two cases until then. Verdict: holds, closed.

### 22/F-77 [P3] closed - The NBA board's main-thread task after load is still about 200 ms on desktop

**File:** web/src/utils/nbaPropBoardWire.ts:36; web/src/pages/NbaPropBoardPage.tsx:26
**Found:** 2026-11-24 by /audit (scope: current; lens: performance)
**Why it matters:** F-46 measured a 207-259 ms long task after the board lands (parse, grouping every market, render, forced layout, GC). The body is now 44% smaller, which should shrink parse and GC, but `nbaExpandPropBoard` adds a pass that rebuilds 4,208 line objects, and the grouping, render and `BoardFilterBar` layout are unchanged. Without a trace there is no evidence the task got shorter.
**Suggested fix:** record a Performance trace of a direct production load of `#/nba/props` before and after this branch (same date, desktop and 4x CPU throttle) and compare the long task. If it is still over about 150 ms on desktop, the next lever is F-46's per-market fetching or the `scrollWidth` read.
**Resolution:** Profiled 2026-11-24 on production (`409e63b8`, both services live), direct loads of `#/nba/props?date=2026-11-23` (1,561,980 B raw, 4,208 lines, one request, `playerRecent` on all 10 games) in headless Chromium via CDP tracing plus a 100 us sampling profile, 1440x900, cold cache. Desktop unthrottled, 6 runs: the long task after the response ran 174, 205, 208, 209, 251 and 319 ms, the same as F-46's 207-259 ms before the fix (F-46's figures, not a like-for-like rebuild of `f7653cb3`). 4x CPU throttle, 6 runs: 956-1,756 ms, followed by more 230-510 ms tasks. In the three fully profiled desktop runs the task splits as: forced style and layout from rc-select's `scrollWidth` layout effect (the `BoardFilterBar` Select) 61-71 ms, React render and commit 35-48 ms, antd and app component code 32-42 ms, GC 19-23 ms, antd cssinjs style lookup (`Array.from(children).filter(STYLE)`) 8-9 ms; at 4x the forced layout is 362-633 ms. JSON parse and `nbaExpandPropBoard` are not in it: they run in their own task, 15 ms desktop (expansion 1.8 ms of it) and 66 ms at 4x (expansion 10 ms). The smaller body and the expansion pass therefore moved neither way; the task is the render of every market plus the forced layout. Still over the 150 ms bar, so left open. Next lever: the forced layout first (stop the Select measuring during the board's first commit, or render the board's rows after the filter bar has laid out), then F-46's per-market fetching or rendering only the selected market to cut the render share. Fixed on `fix/nba-board-long-task` (step 2, 2026-11-24), pending `/audit`: the board renders 25 rows with the page and adds 25 more after each paint (`useRowBatches`, `rowBatches.ts`), with memoized rows so a batch never re-renders the earlier ones. On a local production build for 2026-11-23 the largest task after the response fell from 190-227 ms to 104-124 ms on desktop (7 of 8 runs; one first run at 155 ms) and from 1,119-1,189 ms to 376-618 ms at 4x; all 119 rows land within about 250 ms on desktop. The `scrollWidth` read was where the layout landed, not its cause. Deployed as `bb37a99c` (2026-11-24 23:41 UTC; Verify and secret scan passed). Production re-trace the same evening: the board shows 25 rows first and all 119 within about 0.5 s, and the largest task lays out 1,813 objects instead of 7,923. The machine was about 3x slower than in the earlier traces (CPU load spikes to 87%; the same local batched build that measured 104-124 ms ran 289-475 ms), so absolute numbers are not comparable. Alternating production with a local build of the pre-fix code (`7e8f9b8f`) under the same conditions, 5 desktop runs each: production 192, 336, 339, 345, 411 ms (median 339) against 452, 620, 746, 749, 800 ms (median 746), about 55% shorter, in line with the quiet-machine local ratio (median 194 to 112 ms). The under-150 ms production figure is still to confirm on a quiet machine; 4x was not re-run in production for the same reason. Closed 2026-11-24 by /audit (scope: `bb37a99c`, the batching files; all lenses): `useRowBatches`, `rowBatches.ts`, `NbaPropBoardMarket` and `NbaBoardTable` re-read. The first commit renders 25 rows, and later batches add 25 after each paint until every row is in the DOM. Market and date changes remount and restart batching; a filter change keeps the reached limit and resumes if the row count grows. The memoized rows receive stable props (`item.row`, `item.game`, the memoized `now`, the `useCallback` `pathFor`, the constant `FROM_BOARD`), so a batch renders only its new rows. The note column and the P(over) note still read every row, so columns never shift. A hidden page takes the remaining rows at once. Typecheck and the 9 `rowBatches` tests pass. No new defect; the absolute production timing and phone-class batch cost move to F-78.

### 22/F-96 [P2] closed - The draw-field check admits a two-way row with one draw column filled

**File:** api/app/db/migrations/versions/0059_sport_game_odds_three_way.py:28-32
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's data contract says `draw_odds` and `draw_market_prob` are "set only for `moneyline_3way`". The check `(market = 'moneyline_3way') = (draw_odds IS NOT NULL AND draw_market_prob IS NOT NULL)` evaluates to `false = false` (true) for a `moneyline`, `spread` or `total` row with only one draw column set, so the database accepts it. `GameMarket.__post_init__` blocks this today, but the constraint is the guard for any writer that bypasses the dataclass, and migrations are never edited once applied. Step 5 (Neon) has not run yet, so this is the cheap moment to tighten it.
**Suggested fix:** Before Step 5, make the check require both columns to agree, for example `(market = 'moneyline_3way') = (draw_odds IS NOT NULL) AND (draw_odds IS NULL) = (draw_market_prob IS NULL) AND (market <> 'moneyline_3way' OR line IS NULL)`, update the expected string in `tests/test_migration_0059.py`, and align the spec's Step 3 text. No current requirement is lost.
**Resolution:** Fixed 2026-12-02 by /implement (spec Step 4a): the check is now `(market = 'moneyline_3way') = (draw_odds IS NOT NULL) AND (draw_odds IS NULL) = (draw_market_prob IS NULL) AND (market <> 'moneyline_3way' OR line IS NULL)`; `tests/test_migration_0059.py` asserts it and failed first. Awaiting re-review.
Closed 2026-12-02 by /audit independent (target `16808ba6`, claude-opus-5-5, fresh subagent): every term of the check is parenthesized, so Postgres precedence (`=` above `IS`, `AND` lowest) cannot regroup it. Truth table re-derived: a two-way row with neither draw column passes; a two-way row with only `draw_odds` fails the first term and one with only `draw_market_prob` fails the second; a `moneyline_3way` row needs both columns and a null `line`. `market` is `NOT NULL` (0020), so no term evaluates to NULL. The repair added no new defect; `tests/test_migration_0059.py` asserts the exact string and passes.

### 22/F-97 [P3] closed - `log_linear_pool` lets a NaN vector through its sum-to-one check

**File:** api/app/core/outcome_blend.py:16-20
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec says a vector that does not sum to 1 raises `ValueError`. `abs(sum(probs) - 1.0) > _SUM_TOLERANCE` is false for NaN, so `log_linear_pool((nan, 0.5, 0.5), (0.4, 0.3, 0.3), 1, 1)` returns `(nan, nan, nan)` (reproduced locally). Negative entries that sum to 1 also pass and are silently floored. No caller exists until item 23, so nothing served is affected.
**Suggested fix:** In `_check`, reject non-finite or negative entries (for example `if not all(math.isfinite(p) and p >= 0 for p in probs)`) and test it beside the existing raise cases. No current requirement is lost.
**Resolution:** Fixed 2026-12-02 by /implement (spec Step 4b): `_check` rejects non-finite or negative entries; NaN, infinite and negative cases in `tests/test_outcome_blend.py` raise for both vectors (NaN and negative failed first). Awaiting re-review.
Closed 2026-12-02 by /audit independent (target `16808ba6`, claude-opus-5-5, fresh subagent): `_check` now rejects any non-finite or negative entry before the sum test, for the market and the model alike, and the `model=None` path still validates the market first. Zero entries remain allowed and are floored, as the spec intends. The repair added no new defect; the parametrized NaN, infinite and negative cases pass. Weights are not validated, which the spec leaves to the caller (noted as remaining risk in the receipt, not a defect).

## Independent review

**Status:** passed
**Target commit:** 12ca495d904374b93d259f43e84d4a9133667a06
**Base commit:** abf24d7b3b5b338f548a9b6c81527da674d013e0
**Base ref:** refs/remotes/origin/master
**Spec hash:** 8dd1e07a037a5fc6d1c79f423266d9e37fde21bcb90722370dc982e13b6c6b33
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-02T04:00:46Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-02T04:03:30Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

## Handoff

Review the active spec and the complete `abf24d7b3b5b338f548a9b6c81527da674d013e0..12ca495d904374b93d259f43e84d4a9133667a06` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

## Commands

- `npm --prefix web run verify` (worktree root; `tsc -b && vitest run && vite build`): pass
- `cd api && DATABASE_URL=postgresql://localhost/ci /c/dev/SportAppV2/api/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`: pass, 6872 passed in 86.67s

## Evidence

- Freshness: `HEAD` = `12ca495d904374b93d259f43e84d4a9133667a06`; `git merge-base refs/remotes/origin/master HEAD` = `abf24d7b3b5b338f548a9b6c81527da674d013e0`; raw SHA-256 of `blueprint/context/current-feature.md` matches the Spec hash; only `review.md` and `findings.md` differ from `HEAD`.
- Delta reviewed in full (3 commits): `app/core/odds.py`, new `app/core/outcome_blend.py`, `app/core/game_odds.py`, `app/repositories/sport_game_odds.py`, migration `0059`, five test files, and the spec. The last commit (`12ca495d`) changes only the spec.
- Quality: `devig_two_way`, `overround` and `implied_prob_from_american` delegate to the n-way functions with identical results (same division, same 0.5/0.5 fallback, pinned by `test_two_outcomes_match_the_two_way_devig_exactly`). No em or en dashes in added lines. No `Any` and no I/O added to `core/`.
- Migration chain: `0059` revises `0058` (which revises `0057`), one head. `env.py` sets `target_metadata = None`, so no naming convention rewrites the constraint names. The downgrade restores the exact `0020` check text (renamed by `0040`) and refuses before any drop when a `moneyline_3way` row exists.
- Check-constraint precedence: every `IS NULL` / `IS NOT NULL` term is parenthesized, so Postgres precedence (`=` above `IS`, `AND` lowest) cannot regroup it; `market` is `NOT NULL` (0020), so no term is NULL. Two-way rows need both draw columns null; `moneyline_3way` needs both set and a null `line`. This matches `GameMarket.__post_init__`.
- `GameMarket` constructors: `core/nfl_odds.py:56`, `core/nfl_odds_io.py:49`, `core/nhl_odds.py:131` and the tests pass nine positional args and emit only `moneyline`, `spread`, `total`, so the trailing defaults and validation leave them unchanged; characterization and runner tests pass.
- `sport_game_odds` readers (`repositories/nba.py`, `nfl.py`, `nhl.py`, `data_freshness.py`) all filter by sport `nba`, `nfl` or `nhl` and mostly by market, so a future soccer `moneyline_3way` row cannot reach them.
- Security: no new route, input boundary, secret or config; the writer uses bound parameters. Performance: two extra bound columns per insert, no new queries.
- Tests: n-way de-vig, the blend (two-outcome equivalence with `market_anchored_prob`, permutation, NaN, infinite and negative rejection), `GameMarket` validation, writer binding and offline migration SQL are covered with concrete assertions; no skipped or focused tests in the delta.
- Spec consistency: the Step 5 record (Neon at `0059`, row counts unchanged, constraint forms) is consistent with the migration code; not re-verified against the database, by design.

## Findings

- None new. F-96 and F-97 stay closed: their files are unchanged since `16808ba6` and were re-read this pass. F-95 [P3] stays open, outside the product code changed here.

## Remaining risk

- Neon state (revision `0059`, constraint text, row counts) was not checked by this reviewer; the spec's Step 5 record is the only evidence.
- `log_linear_pool` does not validate its weights (NaN or infinite weights give NaN output); the spec leaves this to item 23's caller.
- Until this branch merges, alembic run from `master` alone cannot resolve Neon's `0059`; the spec's Notes line saying `0058` is the head on Neon is superseded by its Step 5 record.
- API tests ran with CI's dummy `DATABASE_URL` and the main folder's venv; no test touches a database.
