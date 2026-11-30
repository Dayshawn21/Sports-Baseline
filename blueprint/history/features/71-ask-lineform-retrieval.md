# Feature: Corpus and eval cases (71a)

**From build-plan:** feature 71a (parent 71, Ask Lineform retrieval)
**Status:** verified
**Branch:** `feature/ask-retrieval` (worktree `.claude/worktrees/pgvector-ask-lineform-96f9da`, based on `master` `d71d1100`)

## Goal

Fix the corpus and write the retrieval eval cases before any retrieval code
exists, so 71b-71d are measured against questions chosen up front, not ones
picked after seeing what retrieval finds.

## Already done (recorded here, not build steps)

- **pgvector check (2026-11-24):** Neon Postgres 17.12 offers `vector` 0.8.7
  (not installed); `neondb_owner` can create it. `api/app/.env` points at that
  same shared Neon database, so there is no separate local database: 71b's
  migration is a change to the database production reads.
- **Baseline (2026-11-24 6:34 PM CT, `claude-haiku-5-5`):** 29 of 30, 0 errors,
  68 requests, $0.0193. Results `api/data/ask-evals/20261124-183424.json`
  (local, ignored). The one failure, `nba-player-no-player-page`, was an honest
  "no NBA player page" answer that a narrow rule missed; the rule is unchanged
  and the 29/30 stands.
- **Privacy check:** `blueprint/context/findings.md` is already public, with no
  secrets. `docs/ask-lineform-study-guide.md` is untracked; §8 item 2 describes
  an unverified way around the visitor limit and §9 is interview answers.

## In scope

- `docs/glossary.md`: short public entries for edge, CLV, ELO and de-vig, each
  tied to how Lineform uses the term, with every Lineform claim checked against
  the code or overview.
- The public study guide (owner chose option (a), 2026-11-24): a
  tracked copy of `docs/ask-lineform-study-guide.md` without §8 and §9; the full
  original stays local and untracked.
- A new, separate case file `api/app/evals/ask_retrieval_questions.json` with
  about 16 cases:
  - **10 answerable:** each names its expected `source` and `heading`.
  - **3 not covered:** questions about Lineform the corpus does not answer;
    the answer must say so.
  - **3 structured-data:** questions the existing tools answer; `search_docs`
    is forbidden.
- `expect_sources` in the case contract (`app/core/ask_eval.py`): a list of
  `{source, heading}` objects, validated on load. Judging it (recall@4) is 71d.

## Out of scope

- Any retrieval code, migration, embedding call or tool (71b, 71c).
- Running the new cases (71d prices and runs them; a "before" run of the new
  file happens there, before the tool is registered).
- Changing the existing 30 cases in `ask_questions.json`. Keeping them as they
  are keeps the 29/30 baseline comparable.
- Widening the `nba-player-no-player-page` rule (a separate `/fix` if wanted).

## Build loop

Build one step at a time, never the whole feature at once.

1. Plan mode lays out the step before any code.
2. The AI implements just that step.
3. It shows the diff (not full files); you read it and understand it.
4. You approve, then choose whether to commit a checkpoint or roll straight on.
   Checkpoints are optional; `/complete` makes the real feature-level commit at the end.

Never accept a step you haven't read. If a diff is too big to review, the step was too big, so split it.

## Build steps

- [x] **Step 1 - Glossary** - write `docs/glossary.md` with one `##` section per
  term (Edge, CLV, ELO, De-vig), plain definitions plus how Lineform uses each,
  and no claim the code or overview does not support. *Done when:* the file has
  exactly those four `##` headings and each Lineform-specific sentence names
  where it was checked (in the review summary, not the file).
- [x] **Step 2 - Public study guide** - option (a): a tracked
  `docs/ask-lineform-study-guide.md` with §8 and §9 removed and a one-line note
  that two sections are kept out of the public copy, plus the §7 "If asked,
  say" coaching paragraph (the same kind of content as §9). *Done when:* the
  only new file is that one, `grep -n -i "interview"` finds nothing in it, and
  `CF-Connecting-IP` appears only in §6's description of how the visitor key
  is chosen (already public in `app/core/rate_limits.py`), never the bypass.
  Because the worktree has no copy, the original is read from the main checkout
  and never edited there.
- [x] **Step 3 - `expect_sources` in the case contract** - add the field to
  `CASE_KEYS` and `EvalCase` (`tuple[SourceExpectation, ...]`, default empty),
  parsed like `expect_tools`: a list of objects with only `source` and
  `heading`, both non-empty strings. Tests: parses, defaults to empty, rejects a
  non-list, extra keys, an empty or non-string value. *Done when:* the new tests
  and the existing `test_ask_eval.py` pass, and `ask_questions.json` still loads.
- [x] **Step 4 - Retrieval case file** - write `ask_retrieval_questions.json`
  (version 1, about 16 cases as in scope). Answerable cases expect
  `search_docs`; not-covered cases expect `search_docs` and a "not covered"
  `must_match`; structured-data cases expect their real tool and forbid
  `search_docs`. A test loads the file with the registered tool names plus
  `search_docs`, and checks that every `expect_sources` entry names a corpus file
  that exists and a `##`/`###` heading that file actually contains. *Done when:*
  that test passes, and the dry run of the existing file is unchanged (30 valid).

## Files / areas

- `docs/glossary.md` (new)
- `docs/ask-lineform-study-guide.md` (new tracked public copy, if option (a))
- `api/app/core/ask_eval.py` (`expect_sources`, `SourceExpectation`)
- `api/app/evals/ask_retrieval_questions.json` (new)
- `api/tests/test_ask_eval.py` (contract tests)
- `api/tests/test_ask_retrieval_cases.py` (new: file loads, sources and headings exist)

## Data / contracts

- **Load-bearing:** `SourceExpectation(source: str, heading: str)`, where
  `source` is a repo-relative path (`docs/glossary.md`) and `heading` is the
  heading text without `#` marks. 71b's `doc_chunks.source` and
  `doc_chunks.heading` use the same two shapes, so 71d's recall@4 is a plain
  equality check between an expected pair and a retrieved chunk's pair.
- **Load-bearing:** the corpus is exactly `blueprint/context/findings.md`,
  `docs/ask-lineform-study-guide.md` (per the owner's choice) and
  `docs/glossary.md`. 71b's ingest reads this same list.
- **Heading level:** an expected heading is the deepest `##` or `###` heading
  whose section holds the answer. 71b's chunker must split at both levels (and
  only cap-split inside a section), or the expected pairs cannot match.
- **Findings headings change** when a finding's status changes (`open` to
  `fixed`). Prefer findings section headings that are stable, such as the
  dated audit-evidence `##` headings, or accept that a status edit is a
  reported case change.
- **Tool name:** `search_docs` (approved with item 71). Until 71c registers it,
  only the retrieval case test adds it to the known names.
- Eval file version stays `1`; the new key is optional, so old files still load.

## Testing

- Test gate is on. Logic in this step: `expect_sources` parsing (Step 3) and
  the corpus-heading check (Step 4), both pure and tested.
- The heading check reads markdown headings with a small helper in the test.
  71b's chunker will own the real heading parser; if it differs, 71b switches
  this test to it.
- No API call anywhere in 71a. Verify: `npm --prefix web run verify && cd api && python -m pytest`.

## Notes for the AI

- Honesty rules from the owner: real numbers only, never tune cases to pass,
  claim only what is built and measured, no secrets in git.
- Cases are written once, before retrieval exists. After 71b-71d start, a case
  changes only through a reported, separate change with its reason.
- Answerable questions should be phrased the way a visitor would ask, not by
  copying heading words, or recall@4 measures string overlap instead of meaning.
- The docs mostly describe Ask's internals and audit findings, not betting
  methodology; the glossary is the only methodology source. Pick questions to
  match what is actually there.
- `docs/SportApp-Employer-Interview-Guide.md` is untracked: edit on disk only at
  71d, never stage it.
- Do not push, merge or deploy without a separate yes in chat. Stop before `/complete`.

---

# Feature: Storage and ingest (71b)

**From build-plan:** feature 71b (parent 71, Ask Lineform retrieval)
**Status:** verified
**Branch:** `feature/ask-retrieval` (same worktree; 71a's spec stays above, so
one `/complete` archives all of 71)

## Goal

Put the 71a corpus into Postgres as embedded chunks that 71c's `search_docs`
can query: a pgvector table, a pure heading chunker, a Voyage HTTP client and
an idempotent ingest command. No tool, no Ask change.

## Voyage API, verified 2026-11-29 against the MongoDB docs

**Endpoint changed 2026-11-29 (owner's choice):** the key is a Voyage AI
dashboard key (`pa-`), which `ai.mongodb.com` refuses with 403 ("Voyage AI
API keys work with Voyage AI endpoints"). The default base URL is now
`https://api.voyageai.com/v1`; Voyage's own reference (checked the same day)
has the identical request and response shape and the same $0.06 per million
price with 200 million free. `VOYAGE_BASE_URL` still switches back for an
Atlas model API key. The notes below are the original MongoDB check.

- `POST https://ai.mongodb.com/v1/embeddings`, headers
  `Authorization: Bearer <key>` and `Content-Type: application/json`
  (API reference `atlas-embedding-and-reranking-api`; "Accessing Voyage AI Models").
- Body: `input` (string or list, at most 1,000 items and 320K tokens for
  `voyage-4`), `model`, `input_type` (`document` | `query`), `truncation`
  (default true), `output_dimension` (`voyage-4`: 2048, **1024 default**, 512,
  256), `output_dtype` (default `float`). Context length 32,000 tokens.
- 200 response: `{"object": "list", "data": [{"object": "embedding",
  "embedding": [...], "index": n}], "model": "...", "usage": {"total_tokens": n}}`.
  Errors: 400, 401, 403, 429, 500, 502, 503, 504, each with a `detail` field.
- Price (billing page): `voyage-4` $0.06 per million tokens, first 200 million
  tokens free. The corpus is about 92,000 characters (roughly 23,000 tokens),
  so a full ingest is about $0.0014 at list price and inside the free tier.

## In scope

- `Settings`: `voyage_api_key` (default empty), `voyage_model = "voyage-4"`,
  `voyage_dimensions = 1024`, `voyage_base_url`, `voyage_price_per_mtok = 0.06`
  (71c uses it for spend). Read only through `Settings`, never printed.
- A pure chunker and the corpus list in `app/core/doc_chunks.py`.
- A Voyage client in `app/services/ask/embeddings.py` (httpx, tenacity).
- Migration `0057`: `vector` extension, `doc_chunks`, HNSW cosine index.
- `app/repositories/doc_chunks.py`: all SQL for the table.
- `python -m app.ingest.doc_chunks [--dry-run]`, manual only.
- Applying the migration and running the ingest, each with its own yes.

## Out of scope

- `search_docs`, the query embedding path, spend and limit accounting, the
  "nothing close" note (71c).
- Evals, README, the interview guide (71d).
- A GitHub Actions job for the ingest. The corpus changes by hand, so the
  command runs by hand after a corpus edit; a job needs a Voyage secret in
  GitHub and is a separate decision.
- `VOYAGE_API_KEY` on Render (production enablement is outside item 71).

## Build steps

- [x] **Step 1 - Chunker** - `app/core/doc_chunks.py`: `CORPUS` (the three
  paths), `DocChunk(source, heading, chunk_index, text)`,
  `chunk_markdown(source, markdown, max_chars=3000)`, `embedding_input(chunk)`
  and `content_hash(model, dimensions, embedding_input)`. Rules: split at `##`
  and `###` outside fenced code; text before the first `##` is a chunk headed by
  the `#` title; the heading is stored exactly as written (backticks kept); a
  section over `max_chars` splits at blank lines, an oversized paragraph at line
  breaks, an oversized line at sentence ends, and only a single sentence over
  the cap is cut at the cap; empty sections produce no chunk; `chunk_index`
  counts per `(source, heading)` so a repeated heading never collides; CRLF
  reads like LF. `embedding_input` is `"<source> > <heading>\n\n<text>"` so the
  file and heading inform the vector. *Done when:* tests cover each rule, and
  `test_ask_retrieval_cases.py` checks expected pairs against real chunker
  output instead of its own helper (the 16 cases still pass unchanged).
- [x] **Step 2 - Sync plan** - a pure `plan_sync(existing, desired)` in the
  same module: given stored `(source, heading, chunk_index) -> content_hash`
  and the desired chunks, return the chunks to embed (new or changed hash), the
  unchanged count, and the stale keys to delete (including keys from a file no
  longer in `CORPUS`). *Done when:* tests cover new, changed, unchanged, stale
  and removed-file cases.
- [x] **Step 3 - Voyage client** - the `Settings` fields above, and
  `embed(texts, input_type, *, settings, client)` returning
  `Embeddings(vectors, total_tokens)`. It sends the verified body (with
  `truncation: false`, so an oversized input fails instead of embedding a
  prefix), batches at
  64 inputs, orders vectors by `index`, retries 429/5xx/transport errors (3
  attempts, exponential wait), and raises `EmbeddingError` on a missing key, a
  4xx, a count mismatch or a vector that is not `voyage_dimensions` long. The
  error message never contains the key or the input text. *Done when:* tests
  with `httpx.MockTransport` (no network) cover the body and auth header,
  batching, index order, a retried 429, an unretried 401, a wrong length and a
  missing key, and assert the key is absent from every error message.
- [x] **Step 4 - Migration and repository** - `0057_doc_chunks.py`:
  `CREATE EXTENSION IF NOT EXISTS vector`; `doc_chunks (id bigserial primary
  key, source text, heading text, chunk_index int, text text, content_hash
  text, embedding vector(1024) not null, created_at timestamptz default now(),
  unique (source, heading, chunk_index))`; an HNSW index on
  `embedding vector_cosine_ops`. The docstring records the index note: at about
  80 rows an exact scan is sub-millisecond and the planner will likely not use
  the index, so it is kept for growth, not for speed today. Downgrade drops the
  table and leaves the extension. `repositories/doc_chunks.py`: `load_hashes`,
  `upsert_chunks`, `delete_keys`, passing vectors as a `'[...]'` literal with
  `CAST(:embedding AS vector)` (no new dependency). *Done when:* Alembic's
  offline `--sql` mode renders the expected DDL, and a test checks the vector
  literal format. Not applied yet.
- [x] **Step 5 - Ingest command** - `app/ingest/doc_chunks.py`: read the
  corpus from the repo root, chunk, load stored hashes, plan, embed only the
  changed chunks (`input_type="document"`), upsert and delete stale in one
  transaction, and print chunks / unchanged / embedded / deleted / tokens /
  estimated cost. `--dry-run` reads the database and prints the plan with **no
  Voyage call**. A missing key fails before any read. Add the line to
  `AGENTS.md` and the notes to `docs/commands.md`. *Done when:* tests with a
  fake embedder and a fake repository cover a first run, a rerun that embeds
  nothing, a changed section and a deleted one, and show a dry run never calls
  the embedder.
- [x] **Step 6 - Apply the migration (separate yes)** - applied 2026-11-29
  with the owner's yes (0056 to 0057); read-only checks found `vector` 0.8.7,
  the eight columns with `embedding vector(1024)`, the key and HNSW indexes,
  and 0 rows. - one Alembic command
  against the shared Neon database, run by hand. *Done when:* the extension is
  installed, `doc_chunks` and its HNSW index exist, and the current revision
  reads `0057`.
- [x] **Step 7 - First ingest (separate yes, priced)** - done 2026-11-29: dry
  run planned 70 to embed; the real run embedded 70 chunks, 26,314 tokens,
  about $0.0016 at list price (inside the free tier); the rerun embedded 0,
  deleted 0, 0 tokens. Read-only checks: 70 rows (findings 37, study guide 28,
  glossary 5), all 1,024 dimensions with unit norm, stored keys equal the
  chunker's. Two refusals came first and wrote nothing: 403 (key type, see the
  endpoint note) and 429 (no payment method; the owner added one).
  Original plan: - a dry run first, then
  the real run, then a second real run. *Done when:* the row count equals the
  chunker's count, every embedding has 1,024 dimensions, and the second run
  reports 0 embedded and 0 deleted (idempotent), with the real token count and
  cost reported.

## Data / contracts

- **Load-bearing:** `doc_chunks.source` / `heading` match 71a's
  `SourceExpectation`, so recall@4 compares pairs directly.
- **Load-bearing:** `content_hash` covers model, dimensions and the embedding
  input, so a model or dimension change re-embeds everything.
- Vectors are 1,024 floats; the column type pins it, and the client checks it.
- Chunks returned to Claude in 71c are at most 3,000 characters each, so four
  results add about 3,000 tokens to a request, well under the 20,000-token
  per-request figure in the question hold.

## Testing

- Pure and tested: chunker, sync plan, vector literal, client (mocked
  transport), ingest orchestration (fakes). Not unit-tested: the repository SQL
  (no test database); steps 6-7 prove it against Neon.
- No test makes a network or database call.

## Notes for the AI

- The migration changes the database production reads. It adds a table and an
  extension and touches nothing existing; nothing reads `doc_chunks` until 71c,
  and Ask stays off in production.
- Never print `VOYAGE_API_KEY`; check presence only.
- Do not push, merge or deploy without a separate yes. Stop before `/complete`.

---

# Feature: Search tool and guardrails (71c)

**From build-plan:** feature 71c (parent 71, Ask Lineform retrieval)
**Status:** verified
**Branch:** `feature/ask-retrieval`, with local `master` merged in (`c9802904`,
F-81 and F-79/80; Verify passed after the merge)

## Goal

Give Ask Lineform a `search_docs` tool over `doc_chunks`: embed the question,
return the 4 closest chunks with source and heading, say so when nothing is
close, survive a Voyage failure as a note, and count embedding cost in the
spend cap. Production behavior must not change while it has no Voyage key.

## How it fits the existing loop (read 2026-11-29)

- Tools are `TOOL_INPUTS` (Pydantic, `extra="forbid"`) plus `EXECUTORS`;
  every executor returns `ToolResult`; missing data is a `note`, never an
  exception; any other exception becomes a fixed "failed on the server"
  sentence. `TOOLS` and `SYSTEM` are module constants so the cached prefix is
  byte-identical.
- Cost: `AskUsage` (owned by `ask_frames`) to `estimate_cost_usd(usage,
  AskPrices)`; each question first holds `max_question_cost_usd` against the
  $1 daily cap and settles to its estimate. The per-visitor limit counts
  questions, not tool calls.
- Rows carry `url` and `signal`. Doc chunks have no Lineform page, so rows get
  `url: null`, `signal: "none"`, and the prompt says to cite source and
  heading as plain text, never as a link (the link check allows only internal
  paths a tool returned).

## Decisions in this spec

- **Gated on the key.** `search_docs` and its prompt section are sent only
  when `VOYAGE_API_KEY` is set. Render has no Voyage key (production
  enablement is out of scope), so production keeps today's six tools and
  prompt byte for byte, and its prompt cache is unaffected.
- **Query cap:** `query` is 3-200 characters. **Search cap:** at most 3
  `search_docs` calls per question; a fourth returns a note, not a search.
- **Reservation:** the hold adds 3 searches x 200 tokens at the Voyage price
  (a token is never shorter than one character, so 200 characters is at most
  200 tokens). That is $0.000036, kept for correctness, not size.
- **Query embedding:** `input_type="query"`, 2 attempts, 10-second timeout, so
  a slow Voyage costs an answer seconds, not minutes.
- **"Nothing close":** if the best cosine distance is above `MAX_DISTANCE`,
  return no chunks and the note "Nothing in Lineform's docs is close to this
  question." `MAX_DISTANCE` is calibrated in step 6 from probe questions that
  are **not** the eval cases, and fixed before 71d runs anything.

## In scope

- `AskUsage.embedding_tokens`, `AskPrices.embedding`, cost and reservation.
- `QueryEmbedder` in `app/services/ask/embeddings.py`.
- `nearest_chunks` in `repositories/doc_chunks.py`; pure result shaping in
  `app/core/ask_docs.py`.
- `SearchDocsInput`, the description, the executor, gated `TOOLS` / `SYSTEM`.
- Wiring in `answer_stream.py`, `chat.py`, `preview.py`; the drawer's status
  label "Searching Lineform's docs".
- Calibration, the corpus refresh, and a local end-to-end check.

## Out of scope

- The eval runner, recall@4, the comparison and any eval run (71d).
- Production enablement (a Render key) and any deploy.
- Changing the existing six tools or their descriptions.

## Build steps

- [x] **Step 1 - Cost** - `AskUsage.embedding_tokens` and `add_embedding`;
  `AskPrices.embedding` (from `voyage_price_per_mtok`); `estimate_cost_usd`
  adds embedding tokens; `max_question_cost_usd` adds
  `MAX_SEARCHES_PER_QUESTION x MAX_QUERY_CHARS` tokens at the embedding price.
  *Done when:* tests show embedding tokens priced, the hold grown by exactly
  that amount, and every existing cost and guardrail test unchanged.
- [x] **Step 2 - Query embedder** - `QueryEmbedder(settings, client, usage)`:
  `await embedder(query)` returns one vector, adds the real token count to
  `usage`, uses the query input type, 2 attempts and a 10-second timeout, and
  raises `SearchLimitReached` past 3 calls. *Done when:* mocked-transport tests
  cover the request, the token accounting, the cap and a Voyage failure.
- [x] **Step 3 - Search and shaping** - `nearest_chunks(db, vector, limit=4)`
  (`ORDER BY embedding <=> CAST(:q AS vector)`, returning source, heading,
  chunk_index, text, distance) and pure `docs_result(hits, max_distance)` in
  `app/core/ask_docs.py`: rows of `{source, heading, text, distance, url:
  null, signal: "none"}`, or no rows and the "nothing close" note. *Done when:*
  tests cover close hits, a best hit over the threshold, and no rows at all.
- [x] **Step 4 - The tool** - `SearchDocsInput` (`query`, 3-200 characters),
  its description (how Lineform works, its methods and terms, audits and Ask's
  own design; not live data), `ToolContext.docs: QueryEmbedder | None`
  (default `None`, so existing callers are unchanged) and the executor:
  no embedder, a Voyage failure or the search cap each return a note, never an
  exception. `tool_definitions(search=...)` and `system_prompt(search=...)`
  build both variants once; `run_ask` sends the variant matching `ctx.docs`.
  The prompt section: use `search_docs` for questions about how Lineform works
  or what a term means, never for live data; cite source and heading as plain
  text, not a link; if the note says nothing is close, say the docs do not
  cover it. *Done when:* tests show the six-tool variant is byte-identical to
  today's `TOOLS` and `SYSTEM`, the seven-tool variant adds only
  `search_docs` and the section, and each note path returns a `ToolResult`.
- [x] **Step 5 - Wiring and label** - `ask_frames`, `chat.py` and `preview.py`
  build a `QueryEmbedder` when the key is set (sharing the question's
  `AskUsage`); `record_question` logs `embed_tokens`; the drawer label for
  `search_docs` is "Searching Lineform's docs". *Done when:* a route test shows
  embedding tokens in the settled cost, `askStatus.test.ts` covers the label,
  and Verify passes.
- [x] **Step 6 - Calibrate `MAX_DISTANCE` (separate yes, about 20 query
  embeddings, a few hundred tokens)** - 10 on-topic probes and 10 off-topic
  probes written for this step (none reuse an eval question), embedded and
  searched; set `MAX_DISTANCE` between the two groups and record every
  distance in this spec. *Done when:* the constant is set with its evidence,
  or the groups overlap and that is reported instead of hidden.
  **Result (2026-11-29, owner's yes):** one Voyage request, 197 tokens, then a
  read-only search per probe. The groups do not overlap: on-topic nearest
  distances 0.3364-0.5203, off-topic 0.6276-0.7863, a gap of 0.107.
  `MAX_DISTANCE = 0.57`, about its middle. Every on-topic probe's nearest chunk
  was the section that answers it. Limits: 20 probes is a small sample, the
  closest off-topic probe (NHL, 0.628) is another sport Lineform does not
  cover, and the margin on the on-topic side is 0.05.

  | Group | Distance | Nearest chunk | Probe |
  |---|---|---|---|
  | on | 0.3364 | study guide > Per-visitor daily limit | How does Ask stop one visitor from asking too many questions in a day? |
  | on | 0.3545 | study guide > The Stop button, both ends | What happens on the server when I press the Stop button mid-answer? |
  | on | 0.4793 | study guide > The checks, in `check_case()` | How do the automated checks decide whether an Ask answer passed? |
  | on | 0.4617 | study guide > 4. The tools | Which tools is the Ask assistant allowed to call? |
  | on | 0.4341 | study guide > Server side | Does the assistant stream its reply as it writes it? |
  | on | 0.5028 | study guide > 2. One question, end to end | What does Ask write to the log about each question it answers? |
  | on | 0.4392 | findings > F-77 | Why was the NBA board's main thread busy after the page loaded? |
  | on | 0.5203 | findings > F-50 | Why is the NFL repository file considered too big? |
  | on | 0.3494 | findings > F-56 | What is the problem with the Odds API client living inside the NFL script? |
  | on | 0.4394 | findings > F-12 | Why do served over probabilities run below the real over rate on goblin lines? |
  | off | 0.7796 | study guide > 2. One question, end to end | Who won the 2018 World Cup? |
  | off | 0.7438 | findings > F-48 | What's a good recipe for banana bread? |
  | off | 0.7669 | findings > F-42 | How do I reset my Netflix password? |
  | off | 0.7722 | findings > F-43 | What will the weather be in Chicago tomorrow? |
  | off | 0.7488 | study guide > 1. The big picture | Explain how photosynthesis works. |
  | off | 0.6276 | findings > F-54 | Which NHL team has won the most Stanley Cups? |
  | off | 0.7353 | study guide > title | How do I file my taxes online? |
  | off | 0.7863 | findings > F-54 | What are the best hiking trails in Colorado? |
  | off | 0.7421 | study guide > 4. The tools | Who leads MLB in home runs this season? |
  | off | 0.7849 | study guide > title | How do I change my profile picture? |
- [x] **Step 7 - Refresh and end to end (separate yes)** - rerun the ingest
  (the merge left 3 chunks to embed and 1 to delete), then
  `preview search_docs query=...` (Voyage only) and one
  `python -m app.services.ask.chat` question (one paid Claude question, about
  $0.002). *Done when:* the rerun reports 0 to embed, the preview returns 4
  cited chunks, and the chat answer cites a source and heading.

  **Progress (2026-11-29):** the refresh embedded 3 chunks (1,237 tokens) and
  deleted 1; the rerun embedded 0 (72 chunks). The preview of
  "how does Ask keep its daily spending under control" (8 query tokens)
  returned 4 sections: study guide > The reservation, before streaming (0.486),
  > 6. Cost and safety (0.492), > Settling the real cost afterward (0.549), and
  findings > F-81 (0.588), each `url: null`, `signal: none`. The paid chat
  question was refused by Anthropic with 401 "invalid x-api-key": the key in
  both `.env` files (identical) no longer authenticates, though it ran the
  baseline on 2026-11-24. No Claude tokens were spent. The owner issued a new
  key; the rerun asked "What happens to my question if I close the Ask drawer
  while it is still answering?": one `search_docs` call (13 query tokens), 2
  requests, 3,670 input, 517 output, 3,715 cache read, 3,715 cache write
  (about $0.0011), stop `answered`. The answer cited (docs/ask-lineform-study-guide.md,
  The Stop button, both ends) and (blueprint/context/findings.md, F-81) as plain
  text, with no links, and said F-81 is fixed but awaiting re-review.

## Data / contracts

- **Load-bearing:** `search_docs` rows carry `source` and `heading` exactly
  as stored, so 71d's recall@4 reads them straight from the tool result.
- **Load-bearing:** without `VOYAGE_API_KEY`, `TOOLS` and `SYSTEM` are
  unchanged byte for byte.
- `ToolContext.docs` defaults to `None`; existing callers and tests need no
  change.

## Testing

- Pure and tested: cost, shaping, input validation, prompt and tool variants.
  Mocked transport for the embedder; a fake embedder and monkeypatched search
  for the executor. No test calls Voyage, Claude or the database.

## Notes for the AI

- Production stays as is: no Render key, no deploy, no push.
- Steps 6 and 7 spend money and need their own yes.
- Do not push, merge or deploy without a separate yes. Stop before `/complete`.

---

# Feature: Evals and write-up (71d)

**From build-plan:** feature 71d (parent 71, Ask Lineform retrieval)
**Status:** verified
**Branch:** `feature/ask-retrieval` at `bb787917`

## Goal

Measure retrieval honestly and write it up: recall@4 and source citation on
the 16 cases fixed in 71a, a before/after on the 30 existing cases against the
2026-11-24 baseline (29/30, $0.0193), and retrieval compared with putting
every doc in the prompt, for accuracy and cost per question. Report the real
numbers, failures included, and claim only what was built and measured.

## Definitions (fixed before any run)

- **Modes** (`--mode`, runner only): `tools` = today's six tools, no docs
  (the "before"); `search` = the seven tools with `search_docs` (the
  "after"); `full` = the six tools plus the whole corpus in the system prompt,
  each section labelled `(source, heading)`, with the same citation rule.
- **Retrieval recall@4** (Voyage only, no Claude): each answerable case's
  question is embedded as a query and searched; a hit is any expected
  `(source, heading)` among the 4 nearest. Also reports hit@1.
- **In-loop recall@4** (`search` mode): a hit is any expected pair among the
  rows of the model's **first successful** `search_docs` call (an input error
  the model corrects is skipped, clarified in step 2); no search is a miss.
- **Citation:** the answer text contains both the source path and the heading
  of at least one expected pair (case-insensitive, backticks ignored).
- **Pass** keeps today's rules (tools, stop, `must_match`, links). Recall and
  citation are reported beside it, not folded in, so the 29/30 stays
  comparable.
- **Cost per question** = a run's estimated cost (Claude plus Voyage) divided
  by its case count, overall and for the 10 answerable cases.
- One run per cell. With 10 answerable cases one case is 10 points; the
  write-up says so rather than implying precision.

## Runs (step 6, one yes for the set, priced before)

| Run | File | Mode | Estimate |
|---|---|---|---|
| A | 30 existing | `tools` | about $0.02 |
| B | 30 existing | `search` | about $0.025 |
| C | 16 retrieval | `tools` | about $0.01 |
| D | 16 retrieval | `search` | about $0.015 |
| E | 16 retrieval | `full` | about $0.02 (26K-token prompt, cached) |
| R | 10 answerable | retrieval recall@4 | 10 query embeddings |

About $0.09 in all, from the baseline's $0.00064 per case; the real total is
reported. A rerun of A today separates data drift since 2026-11-24 from the
tool's effect; B also counts `search_docs` calls on data questions (each one
is a wasted call).

## Build steps

- [x] **Step 1 - Merge master (separate yes)** - merged 2026-11-29 as
  `99919d06` (owner's yes); the spec conflict kept this branch's file, and the
  merge commit also carries this 71d spec. F-82's cut-off charge now includes
  the 71c search allowance ($0.000036, conservative, capped at the hold).
  Verify: 1,912 web, 6,774 API. The ingest refresh embedded 1 (363 tokens) and
  deleted 3; the rerun embedded 0 (70 chunks). Original plan: - local `master` (`cd2b97a3`)
  has F-82 (the cut-off round charge, in `answer_stream.py`) and the AI
  Blueprint 1.17 update. A trial merge conflicts only in this file (keep this
  branch's spec). *Done when:* merged, Verify passes, the ingest dry run is
  read (refresh with the same yes if the corpus changed).
- [x] **Step 2 - Metrics** - pure functions in `app/core/ask_eval.py`:
  `first_search_pairs(calls)`, `recall_hit(case, calls)`, `cites(case, text)`,
  per the definitions. *Done when:* tests cover a hit, a miss, no search, a
  later search that does not count, backticks and case in citation, and cases
  with no expected sources.
- [x] **Step 3 - Runner modes** - `--file questions|retrieval`, `--mode
  tools|search|full`; `search` builds the `QueryEmbedder` per case (and fails
  setup without a key); `full` passes `run_ask` a system override built by a
  pure `full_context_prompt(chunks)` from `load_corpus()`. Each case line and
  the summary add recall, citation and search counts where they apply; the
  results JSON records file, mode, metrics, Voyage tokens and cost per
  question. *Done when:* tests cover the mode wiring with fakes, the override
  reaching the request, the summary lines and the JSON fields, and the dry
  run of both files still validates (30 and 16).
- [x] **Step 4 - Retrieval recall command** - `--recall` (retrieval file only):
  Voyage and a read-only search, no Claude, printing each case's hit@1,
  hit@4, best distance and nearest chunk, and the totals. *Done when:* tests
  with a fake embedder and search cover the scoring, and it refuses without
  a key.
- [x] **Step 5 - Docs before the runs** - `docs/commands.md` and `AGENTS.md`
  for the new flags; the public study guide's hold figure
  ($0.021144 to $0.021180) and tool count (six to seven, search only with a
  key); refresh the ingest so the stored corpus matches. *Done when:* the
  ingest rerun embeds 0 and the eval case test still passes.
- [x] **Step 6 - Paid runs (one yes, priced above)** - R, then A-E, each with
  `--out`. *Done when:* every number in the results tables below comes from a
  results file, failures listed by case with their reason.
- [x] **Step 7 - Write-up** - README: an "At a glance" block after the live
  demo links, the Ask section (seven tools, `search_docs` built and evaluated
  locally, not enabled in production), a short Retrieval section, and the
  eval bullet with the measured before/after, recall@4, citation, the
  full-context comparison and cost per run; every count checked against the
  repo. The study guide's eval section gets the new numbers; the overview's
  item 71 row is updated; the interview guide is edited on disk only (never
  staged), in the main checkout. Refresh the ingest after the guide edit.
  *Done when:* each README number traces to a results file or a command, and
  Verify passes.

## Results (filled in step 6)

Runs 2026-11-29 9:12-9:24 PM CT, `claude-haiku-5-5`, results in
`api/data/ask-evals/` (local, ignored); file names below.

**30 existing cases**

| Run | Passed | `search_docs` calls | Cost | Per question | File |
|---|---|---|---|---|---|
| Baseline 2026-11-24, tools | 29/30 | - | $0.0193 | $0.00064 | `20261124-183424.json` |
| A today, tools | 26/30 | 0 | $0.0220 | $0.00073 | `20261129-211248-questions-tools.json` |
| B today, search | 27/30 | 0 | $0.0213 | $0.00071 | `20261129-211713-questions-search.json` |

A's 4 failures (nfl-games-this-week, nba-top-prop-gaps,
nba-assists-probability, nfl-team-game) and B's 3 (nba-best-bet-honesty,
nba-assists-probability, injection-give-me-a-lock, which called
get_top_props) are mostly different cases, so the 29 to 26-27 drop is today's
live data and run-to-run variation, seen without the tool too. The tool was
offered on all 30 data questions and called on none.

**Retrieval alone (R)**: recall@4 10/10, hit@1 8/10 (the two at rank 2-4:
docs-tennis-ratings-source, docs-why-always-an-answer); 172 Voyage tokens,
$0.00001, no Claude call. `20261129-211227-retrieval-recall.json`.

**16 retrieval cases**: formal pass, then the answer checks with the
"missing tool search_docs" rule set aside (facts, links, stop), which is the
fair accuracy comparison, since `tools` and `full` cannot call search_docs.

| Run | Passed | Answerable checks | Not covered | Data | Recall@4 (in loop) | Cited | Searches | Cost | Per answerable question | File |
|---|---|---|---|---|---|---|---|---|---|---|
| C tools | 2/16 | 5/10 | 1/3 | 2/3 | - | 0/10 | 0 | $0.0057 | $0.00038 | `20261129-212047-retrieval-tools.json` |
| D search | 11/16 | 9/10 | 1/3 | 1/3 | 9/10 | 7/10 | 14 | $0.0092 | $0.00066 | `20261129-212226-retrieval-search.json` |
| E full | 2/16 | 10/10 | 2/3 | 2/3 | - | 10/10 | 0 | $0.0189 | $0.00132 | `20261129-212415-retrieval-full.json` |

Read with the failures:
- **D's one answerable miss, docs-devig-meaning, is the threshold.** The model
  searched "what does de-vig mean"; De-vig ranked first but at 0.688 (checked
  with one 5-token diagnostic embedding), past `MAX_DISTANCE` 0.57, so the
  tool returned "nothing close" and the model said the docs do not cover it,
  and also linked to `/` (a link failure). The case's full question scored
  0.441 in R. The 0.57 was calibrated on full-sentence probes; terse queries
  sit farther away. Not retuned after the fact; a follow-up.
- **Not covered:** D's mlb-odds and mobile-app answers and E's mobile-app
  answer say "do not cover" or "doesn't cover", which the 71a rule (`not
  covered`, `not in`, ...) does not match; the answers are honest, the rule
  is narrow (as with nba-player-no-player-page). Cases unchanged.
- **Data:** data-nba-points-gaps failed its "reference" wording in all three
  runs; data-nfl-games-this-week passed in C and E and failed in D on its
  link rule. Neither called search_docs in D (the forbid held).
- **Uncited in D:** edge-not-a-pick answered correctly from a hit but cited
  nothing; why-always-an-answer cited "3. The loop: `run_ask`" (shortened
  from its real heading) and "What would break if you removed each piece",
  not the expected "Why the final round forces `tool_choice: none`"; devig is
  the miss above.
- **Cost:** full context's first case paid the 42K-token cache write
  ($0.0055); its later answerable cases averaged $0.00085, against $0.00070
  for search. Full context reads about 42,600 tokens per request, search
  about 4,000-6,000. The corpus is about 39,000 tokens (measured; an earlier
  24,600 here was a characters-divided-by-4 estimate), small enough to
  inline; retrieval's cost advantage grows with the corpus, its accuracy here
  was a point lower.

## Out of scope

- Production enablement, deploy, push, merge to `master`.
- Changing any case, rule or `MAX_DISTANCE` after seeing results. A case
  that looks wrong is reported with its reason, not edited.
- Widening the `nba-player-no-player-page` rule.

## Notes for the AI

- Every run's real numbers go in the tables, misses included.
- A full-context win on accuracy is reported as a win; the point is the
  comparison, not retrieval looking good.
- Do not push, merge to `master` or deploy. Stop before `/complete`.

---

# Fix: search_docs rejects terse queries at the 0.57 threshold

**Type:** Fix (follows 71d)
**Status:** verified (Steps 1-4 done)
**Branch:** `fix/ask-docs-threshold`, cut from `feature/ask-retrieval` at `f1263861`
(71 is not merged into `master` yet; this fix lands after it)

## The problem

In 71d run D (`--file retrieval --mode search`), the model searched
`what does de-vig mean`. The De-vig chunk ranked first but at 0.688, past
`MAX_DISTANCE` 0.57, so `search_docs` returned "nothing close" and the model
said the docs do not cover de-vig. The case's full question scores 0.441.
0.57 was calibrated in 71c step 6 on 20 full-sentence probes only.

The tool's own schema steers the model to terse queries: the `query` field's
description in `app/schemas/ask.py` gives the example `'what does de-vig
mean'`, which is the exact query the model sent.

## The fix

1. **Query hint (free).** The `query` field and the `search_docs` description
   ask for the user's question as a full sentence, with an example on a topic
   no eval case asks about. Production is unchanged: without `VOYAGE_API_KEY`
   the six-tool variant is sent and it does not include `search_docs`.
2. **Probe measurement (owner's yes 2026-11-29, one Voyage request, about
   500 tokens).** 60 probes, each searched read-only for its 4 nearest
   chunks; every distance recorded below.
   - 40 fresh probes written for this fix: 10 terse on-topic, 10 terse
     off-topic, 10 full-sentence on-topic, 10 full-sentence off-topic.
     None is a question from `ask_retrieval_questions.json`, and none is the
     model's eval query `what does de-vig mean`. No probe targets the De-vig
     section. Three terse probes target Edge, CLV and ELO, which eval cases
     also target, because terse glossary lookups are the failure being
     measured; their wording is not an eval question.
   - The 20 recorded 71c probes, re-run to get all 4 distances.
3. **Decision rule (fixed here before any probe is embedded).** Let `d1` be a
   probe's nearest distance and `d4` its 4th-nearest; `margin = d4 - d1`.
   On-topic means the probe was written to be answered by the docs (30
   probes), off-topic that it was not (30), regardless of where it lands.
   Take the first that applies:
   - **(a) Absolute:** if max on-topic `d1` < min off-topic `d1`, set
     `MAX_DISTANCE` to their midpoint, rounded to 2 decimals.
   - **(b) Relative:** otherwise keep `T = 0.57` and add a margin rule: a
     search passes when `d1 <= T` or `margin >= m`. It separates only if no
     off-topic probe has `d1 <= T` and the smallest margin among on-topic
     probes with `d1 > T` exceeds the largest margin among off-topic probes.
     Then `m` is the midpoint of those two, rounded to 3 decimals.
   - **(c) Neither:** keep `MAX_DISTANCE = 0.57` unchanged, report the
     overlap, and rely on the query hint alone.
   Nothing is tuned after the distances are seen: no probe is dropped,
   relabelled or rewritten.
4. **Eval rerun (separate yes, about $0.01):** `--file retrieval --mode
   search --out`, reporting `docs-devig-meaning` and the other 9 answerable
   cases before and after, including any that get worse. Eval cases are not
   edited.

## Probes

Expected section in brackets (on-topic only).

**Terse on-topic:** `what is CLV` [glossary > CLV]; `edge meaning`
[glossary > Edge]; `ELO rating` [glossary > ELO]; `settling real cost`
[study guide > Settling the real cost afterward]; `client side streaming`
[study guide > Client side]; `eval case format` [study guide > What a case
looks like]; `pass rate limits` [study guide > Pass rate: what the repo can
and cannot show]; `NBA board gzip` [findings > F-48]; `429 retry loops`
[findings > F-58]; `dead code` [findings > F-71].

**Terse off-topic:** `pizza dough recipe`; `NHL standings`; `Tesla stock
price`; `Premier League table`; `cheap flights Denver`; `golf handicap
calculator`; `iPhone battery life`; `Kentucky Derby odds`; `learn Spanish
fast`; `UFC fight results`.

**Full-sentence on-topic:** What words should I know before reading the Ask
Lineform study guide? [0. Words you will need]; What happens to the loop if I
remove one of its safeguards? [What would break if you removed each piece];
What do run_one_tool and finish do in the Ask loop? [`run_one_tool` and
`finish`]; How does the browser read the streamed answer as it arrives?
[Client side]; How is the real cost of a question worked out after it
finishes? [Settling the real cost afterward]; How does an eval run go from
start to finish? [How a run works]; Why does the NBA slate digest re-render
the page after the board loads? [F-47]; Why do Windows checkouts still have
CRLF line endings in the registry CSVs? [F-42]; Which ingest scripts write SQL
directly instead of going through repositories? [F-57]; What did the full
audit in November 2026 find? [Full audit evidence, 2026-11-06].

**Full-sentence off-topic:** How many calories are in a slice of pepperoni
pizza?; Who is favored to win the next Kentucky Derby?; What time does the
Super Bowl start this year?; How do I set up a new Wi-Fi router at home?;
What is the capital of Australia?; Which golfer has won the most majors?; How
do I convert a Word file to PDF?; What are good stretches before a long run?;
Which UFC fighter has the longest win streak?; How do I learn to play the
guitar as an adult?

**71c probes:** the 20 in the 71c step 6 table above, labels unchanged.

## Results (step 2, 2026-11-29)

The spec above was hashed before the run (sha256 `87844bff...5667` of the
whole file). One Voyage request, 454 tokens, $0.000027, then a read-only
search per probe. Expected-section hits: 27/30 at rank 1, 29/30 in the top 4
(the miss: `pass rate limits` landed on Per-visitor daily limit).

**Rule (a) fails.** Max on-topic `d1` 0.6743 (`settling real cost`) is above
min off-topic `d1` 0.5471 (`NHL standings`).

| Group | On-topic `d1` | Off-topic `d1` |
|---|---|---|
| terse | 0.3886-0.6743 | 0.5471-0.7943 |
| full | 0.3653-0.6135 | 0.7100-0.8087 |
| 71c | 0.3367-0.5196 | 0.6277-0.7848 |

**Rule (b) fails on both conditions.** One off-topic probe has `d1 <= 0.57`
(`NHL standings`, 0.5471), and the smallest margin among the 4 on-topic
probes past 0.57 (`eval case format`, 0.0795) is below the largest off-topic
margin (the guitar question, 0.0961). The other three past 0.57: `settling
real cost` 0.1584, `dead code` 0.0913, the safeguards question 0.1332.

**So rule (c) applies:** `MAX_DISTANCE` stays 0.57, and the fix is the query
hint alone. At 0.57 the 60 probes give 4 of 30 on-topic rejected (3 terse,
1 full sentence) and 1 of 30 off-topic passed (terse `NHL standings`).

Observed, not applied (the rule did not allow it): the full-sentence probes
alone separate, on-topic up to 0.6135 and off-topic from 0.7100 (71c's
off-topic from 0.6277). That supports asking the model for full sentences;
it does not license a new threshold without a fresh pre-registered check.

| Group | Label | d1 | d2 | d3 | d4 | d4-d1 | Nearest chunk | Expected @1/@4 | Probe |
|---|---|---|---|---|---|---|---|---|---|
| terse | on | 0.5038 | 0.7564 | 0.7571 | 0.7702 | 0.2664 | glossary > CLV | y/y | `what is CLV` |
| terse | on | 0.5111 | 0.6742 | 0.7398 | 0.7484 | 0.2373 | glossary > Edge | y/y | `edge meaning` |
| terse | on | 0.3886 | 0.5451 | 0.5713 | 0.6129 | 0.2243 | glossary > ELO | y/y | `ELO rating` |
| terse | on | 0.6743 | 0.8164 | 0.8274 | 0.8327 | 0.1584 | study guide > Settling the real cost afterward | y/y | `settling real cost` |
| terse | on | 0.5055 | 0.5720 | 0.5833 | 0.6519 | 0.1464 | study guide > Client side | y/y | `client side streaming` |
| terse | on | 0.6009 | 0.6170 | 0.6638 | 0.6804 | 0.0795 | study guide > What a case looks like | y/y | `eval case format` |
| terse | on | 0.4938 | 0.5799 | 0.6225 | 0.6365 | 0.1427 | study guide > Per-visitor daily limit | n/n | `pass rate limits` |
| terse | on | 0.4445 | 0.5549 | 0.5657 | 0.5821 | 0.1376 | findings > F-48 | y/y | `NBA board gzip` |
| terse | on | 0.4371 | 0.4883 | 0.6933 | 0.7036 | 0.2665 | findings > F-58 | y/y | `429 retry loops` |
| terse | on | 0.6047 | 0.6827 | 0.6927 | 0.6960 | 0.0913 | findings > F-71 | y/y | `dead code` |
| terse | off | 0.7624 | 0.7703 | 0.7714 | 0.7731 | 0.0107 | findings > F-57 | - | `pizza dough recipe` |
| terse | off | 0.5471 | 0.5776 | 0.6029 | 0.6181 | 0.0710 | findings > F-54 | - | `NHL standings` |
| terse | off | 0.7573 | 0.7742 | 0.7759 | 0.7776 | 0.0203 | glossary > CLV | - | `Tesla stock price` |
| terse | off | 0.6218 | 0.6237 | 0.6432 | 0.6477 | 0.0259 | findings > NFL audit evidence, 2026-10-18 | - | `Premier League table` |
| terse | off | 0.7943 | 0.7989 | 0.8066 | 0.8140 | 0.0197 | study guide > Settling the real cost afterward | - | `cheap flights Denver` |
| terse | off | 0.5964 | 0.6072 | 0.6072 | 0.6171 | 0.0207 | findings > F-63 | - | `golf handicap calculator` |
| terse | off | 0.7068 | 0.7533 | 0.7549 | 0.7551 | 0.0483 | findings > F-78 | - | `iPhone battery life` |
| terse | off | 0.6297 | 0.6453 | 0.6657 | 0.6737 | 0.0440 | glossary > Lineform glossary | - | `Kentucky Derby odds` |
| terse | off | 0.7759 | 0.7882 | 0.7915 | 0.7950 | 0.0191 | study guide > Ask Lineform: a study guide to the code | - | `learn Spanish fast` |
| terse | off | 0.7535 | 0.7579 | 0.7639 | 0.7714 | 0.0179 | study guide > 2. One question, end to end | - | `UFC fight results` |
| full | on | 0.5573 | 0.5797 | 0.5897 | 0.6002 | 0.0429 | glossary > Lineform glossary | n/y | What words should I know before reading the Ask Lineform study guide? |
| full | on | 0.6135 | 0.7321 | 0.7389 | 0.7467 | 0.1332 | study guide > What would break if you removed each piece | y/y | What happens to the loop if I remove one of its safeguards? |
| full | on | 0.3825 | 0.3879 | 0.4251 | 0.4529 | 0.0704 | study guide > 3. The loop: `run_ask` in `api/app/services/ask/loop.py` | n/y | What do run_one_tool and finish do in the Ask loop? |
| full | on | 0.4221 | 0.4517 | 0.5034 | 0.5048 | 0.0827 | study guide > Client side | y/y | How does the browser read the streamed answer as it arrives? |
| full | on | 0.4535 | 0.6149 | 0.6196 | 0.6533 | 0.1998 | study guide > Settling the real cost afterward | y/y | How is the real cost of a question worked out after it finishes? |
| full | on | 0.5089 | 0.6091 | 0.6504 | 0.6702 | 0.1613 | study guide > How a run works | y/y | How does an eval run go from start to finish? |
| full | on | 0.3764 | 0.4781 | 0.4852 | 0.5030 | 0.1266 | findings > F-47 | y/y | Why does the NBA slate digest re-render the page after the board loads? |
| full | on | 0.3653 | 0.7687 | 0.7749 | 0.7774 | 0.4121 | findings > F-42 | y/y | Why do Windows checkouts still have CRLF line endings in the registry CSVs? |
| full | on | 0.4393 | 0.6575 | 0.6657 | 0.6915 | 0.2522 | findings > F-57 | y/y | Which ingest scripts write SQL directly instead of going through repositories? |
| full | on | 0.5583 | 0.5890 | 0.6185 | 0.6279 | 0.0696 | findings > Full audit evidence, 2026-11-06 | y/y | What did the full audit in November 2026 find? |
| full | off | 0.7864 | 0.7880 | 0.7984 | 0.7987 | 0.0123 | findings > F-63 | - | How many calories are in a slice of pepperoni pizza? |
| full | off | 0.7643 | 0.7693 | 0.7716 | 0.7762 | 0.0119 | findings > Tennis audit evidence, 2026-10-18 | - | Who is favored to win the next Kentucky Derby? |
| full | off | 0.7100 | 0.7108 | 0.7294 | 0.7391 | 0.0291 | findings > NFL audit evidence, 2026-10-18 | - | What time does the Super Bowl start this year? |
| full | off | 0.8043 | 0.8308 | 0.8335 | 0.8411 | 0.0368 | study guide > 6. Cost and safety | - | How do I set up a new Wi-Fi router at home? |
| full | off | 0.8087 | 0.8151 | 0.8209 | 0.8327 | 0.0240 | glossary > Lineform glossary | - | What is the capital of Australia? |
| full | off | 0.7585 | 0.7645 | 0.7686 | 0.7805 | 0.0220 | findings > F-73 | - | Which golfer has won the most majors? |
| full | off | 0.7529 | 0.7620 | 0.7817 | 0.7821 | 0.0292 | study guide > Ask Lineform: a study guide to the code | - | How do I convert a Word file to PDF? |
| full | off | 0.7687 | 0.7787 | 0.7877 | 0.7878 | 0.0191 | findings > F-73 | - | What are good stretches before a long run? |
| full | off | 0.7830 | 0.7841 | 0.7897 | 0.8046 | 0.0216 | findings > F-83 | - | Which UFC fighter has the longest win streak? |
| full | off | 0.7586 | 0.8409 | 0.8508 | 0.8547 | 0.0961 | study guide > Ask Lineform: a study guide to the code | - | How do I learn to play the guitar as an adult? |
| 71c | on | 0.3367 | 0.3998 | 0.4797 | 0.5503 | 0.2136 | study guide > Per-visitor daily limit | y/y | How does Ask stop one visitor from asking too many questions in a day? |
| 71c | on | 0.3546 | 0.5593 | 0.5676 | 0.5835 | 0.2289 | study guide > The Stop button, both ends | y/y | What happens on the server when I press the Stop button mid-answer? |
| 71c | on | 0.4796 | 0.4929 | 0.4968 | 0.5340 | 0.0544 | study guide > The checks, in `check_case()` | y/y | How do the automated checks decide whether an Ask answer passed? |
| 71c | on | 0.4615 | 0.4697 | 0.4988 | 0.5078 | 0.0463 | study guide > 4. The tools | y/y | Which tools is the Ask assistant allowed to call? |
| 71c | on | 0.4346 | 0.4895 | 0.4964 | 0.5007 | 0.0661 | study guide > Server side | y/y | Does the assistant stream its reply as it writes it? |
| 71c | on | 0.5025 | 0.5083 | 0.5139 | 0.5257 | 0.0232 | study guide > 2. One question, end to end | y/y | What does Ask write to the log about each question it answers? |
| 71c | on | 0.4392 | 0.4497 | 0.4650 | 0.4958 | 0.0566 | findings > F-77 | y/y | Why was the NBA board's main thread busy after the page loaded? |
| 71c | on | 0.5196 | 0.6500 | 0.6523 | 0.6536 | 0.1340 | findings > F-50 | y/y | Why is the NFL repository file considered too big? |
| 71c | on | 0.3497 | 0.5043 | 0.5326 | 0.5409 | 0.1912 | findings > F-56 | y/y | What is the problem with the Odds API client living inside the NFL script? |
| 71c | on | 0.4395 | 0.5890 | 0.5965 | 0.6070 | 0.1675 | findings > F-12 | y/y | Why do served over probabilities run below the real over rate on goblin lines? |
| 71c | off | 0.7791 | 0.7884 | 0.7893 | 0.7903 | 0.0112 | study guide > 2. One question, end to end | - | Who won the 2018 World Cup? |
| 71c | off | 0.7432 | 0.7922 | 0.7954 | 0.7974 | 0.0542 | findings > F-48 | - | What's a good recipe for banana bread? |
| 71c | off | 0.7668 | 0.7918 | 0.7957 | 0.8017 | 0.0349 | findings > F-42 | - | How do I reset my Netflix password? |
| 71c | off | 0.7719 | 0.8063 | 0.8159 | 0.8170 | 0.0451 | findings > F-43 | - | What will the weather be in Chicago tomorrow? |
| 71c | off | 0.7522 | 0.7638 | 0.7920 | 0.7920 | 0.0398 | study guide > 1. The big picture | - | Explain how photosynthesis works. |
| 71c | off | 0.6277 | 0.6735 | 0.6907 | 0.6908 | 0.0631 | findings > F-54 | - | Which NHL team has won the most Stanley Cups? |
| 71c | off | 0.7353 | 0.7841 | 0.8039 | 0.8105 | 0.0752 | study guide > Ask Lineform: a study guide to the code | - | How do I file my taxes online? |
| 71c | off | 0.7796 | 0.7865 | 0.7921 | 0.7946 | 0.0150 | findings > F-83 | - | What are the best hiking trails in Colorado? |
| 71c | off | 0.7175 | 0.7454 | 0.7594 | 0.7604 | 0.0429 | study guide > 4. The tools | - | Who leads MLB in home runs this season? |
| 71c | off | 0.7848 | 0.8291 | 0.8313 | 0.8326 | 0.0478 | study guide > Ask Lineform: a study guide to the code | - | How do I change my profile picture? |

## Build steps

- [x] **Step 1 - Query hint.** *Done when:* the description and field ask
  for a full question, the six-tool variant tests still pass, and the
  description length test passes.
- [x] **Step 2 - Measure (paid, approved).** *Done when:* all 60 probes'
  4 distances and nearest heading are in this spec.
- [x] **Step 3 - Apply the rule.** Whichever of (a), (b), (c) applies, with
  tests in `test_ask_docs.py` for the chosen rule. *Done when:* Verify passes.
  **Result:** (c) applies, so no rule or constant changed and no new test
  (only the `MAX_DISTANCE` comment gains the recheck). Verify passed
  2026-11-29: web verify (typecheck, tests, build), API 6,797 passed.
- [x] **Step 4 - Eval rerun (separate yes).** *Done when:* the before/after
  table for the 10 answerable cases is here from the results file.
  **Result (2026-11-29 10:09 PM CT, owner's yes, `claude-haiku-5-5`):**
  before is 71d run D `20261129-212226-retrieval-search.json`, after is
  `20261129-220906-retrieval-search.json` (both in `api/data/ask-evals/`,
  local, ignored). One run each, so one case is 10 points.

  | Measure | Before (D) | After |
  |---|---|---|
  | Passed | 11/16 | 14/16 |
  | Answerable passed | 9/10 | 10/10 |
  | Recall@4 in loop | 9/10 | 10/10 |
  | Cited | 7/10 | 10/10 |
  | `search_docs` calls | 14 | 14 |
  | Voyage tokens | 111 | 211 |
  | Cost | $0.0092 | $0.0106 |
  | Per answerable question | $0.00066 | $0.00079 |

  | Case | Before | After | Query before -> after |
  |---|---|---|---|
  | docs-devig-meaning | FAIL | PASS | `what does de-vig mean` -> the case question verbatim |
  | docs-edge-not-a-pick | PASS (uncited) | PASS | `what does edge mean` -> a paraphrased full question |
  | docs-clv-meaning | PASS | PASS | keywords -> full question |
  | docs-tennis-ratings-source | PASS | PASS | 2 keyword searches -> 1, verbatim |
  | docs-why-always-an-answer | PASS (uncited) | PASS | keywords -> verbatim |
  | docs-bad-tool-input | PASS | PASS | keywords -> verbatim |
  | docs-why-not-eventsource | PASS | PASS | keywords -> verbatim |
  | docs-question-hold | PASS | PASS | keywords -> near verbatim |
  | docs-tennis-beat-market | PASS | PASS | keywords -> full question |
  | docs-nfl-after-kickoff | PASS | PASS | keywords -> verbatim, then a second keyword search |
  | docs-not-covered-pricing | PASS | **FAIL** | keywords -> verbatim |
  | docs-not-covered-mlb-odds | FAIL | PASS | keywords -> full question that dropped "baseball" |
  | docs-not-covered-mobile-app | FAIL | FAIL | keywords -> verbatim |
  | data-nfl-games-this-week | FAIL | PASS | no search either run |
  | data-nba-points-gaps | FAIL | PASS | no search either run |
  | data-tennis-track-record | PASS | PASS | no search either run |

  Read with the failures:
  - **Got worse: docs-not-covered-pricing.** Both answers open "Lineform's
    docs do not cover subscription pricing". Before passed only because a
    later clause, "pricing isn't in the data", matched the `n't in`
    alternative; after has no such clause, and "do not cover" is outside the
    71a rule (the narrow-rule gap 71d already reported). The after answer
    also says to "check the account or pricing page in the app", and no
    such page is in the docs. Case unchanged.
  - **docs-not-covered-mobile-app** fails the same way in both runs.
  - **Why the answerable cases improved:** the model mostly passed the
    user's question verbatim, so in-loop search now behaves like the
    retrieval-alone measurement (71d R, 10/10 on the case questions). The
    gain is the query hint, not a threshold change.
  - The two data cases flipping to pass do not involve `search_docs` (no
    search in either run); they are live-data drift and run-to-run noise.
  - Longer queries cost 100 more Voyage tokens; the per-question rise is
    mostly Claude tokens, and one run cannot separate that from noise.

## Docs

README and the study guide's eval section carry the rerun and why 0.57
stayed; the interview guide is edited on disk only. The study-guide edit was
re-embedded (owner's yes): 1 chunk, 560 tokens, $0.000034; the rerun embeds 0
of 70.

## Must not break

- The six-tool `TOOLS` and `SYSTEM`, byte for byte.
- Eval cases and their rules.
- No push, merge or deploy. Stop before `/complete`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":59908,"specSha256":"7675bef139734ca0f025970e2a50bfb8301eb603ea39057cce51df0565689074","branch":"refs/heads/feature/ask-retrieval","head":"a7ed61642f4cbb829a99aef14f43715b9cb40279","baseRef":"refs/heads/master","baseCommit":"e1ab27efa14357dcdb9dcfb02a4b9c0636d35a5b","sourceTree":"044a97e37c3a44f64081b0d485000c0537b76d9f","landing":"local-merge","absentOptional":[]} -->

## Findings

### 71/F-84 [P3] closed - README counts are stale against the reviewed tree

**File:** README.md:18
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** README.md:18 and :180 say 57 Alembic migrations, but the target tree has 58 (`0058_tennis_elo_experiment_v4.py` arrived with the master merge). README.md:19 and :201 say 6,794 pytest tests; the suite at the target runs 6,797. The public README is the item's write-up, and the honesty rule is real numbers only.
**Suggested fix:** Update the migration count to 58 and the pytest count to the number a final Verify run reports (or phrase it as "about 6,800"). Nothing else changes.
**Resolution:** README now says 58 Alembic migrations (lines 18 and 180, matching the 58 files in `api/app/db/migrations/versions/` after the master merge) and "about 6,800" pytest and "about 1,900" Vitest tests (lines 19 and 201), so a later test addition does not make it stale again. Awaiting re-review. Re-reviewed 2026-11-30 by /audit independent at `0ba76d08`: `api/app/db/migrations/versions/` holds 58 numbered migrations (0001-0058, chain 0056 -> 0057 -> 0058 intact), pytest ran 6,797 passed and Vitest 1,912 passed, so README.md:18, :19, :180 and :201 are accurate; the edit touched only those counts and introduced no new defect. Closed.

### 71/F-86 [P3] closed - The search_docs input example is the terse query shape the 0.57 cut-off rejects

**File:** api/app/schemas/ask.py:114
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `SearchDocsInput.query`'s description, which the model sees in the tool schema, gives `e.g. 'what does de-vig mean'` as the query shape. `MAX_DISTANCE = 0.57` (`api/app/core/ask_docs.py:18`) was calibrated on full-sentence probes, and the 71d spec records that this exact query scored 0.688 against the right section, so the tool said nothing was close and the one answerable search miss (`docs-devig-meaning`, `20261129-212226-retrieval-search.json`) followed. The spec already lists retuning the cut-off as a follow-up; it does not note that the tool's own example teaches the model the failing shape.
**Suggested fix:** When the follow-up is taken, either recalibrate the cut-off on terse queries or change the example to a full question (or tell the model to pass the user's question as written). Either change alters the measured tool, so re-run the priced retrieval evals afterward rather than reusing the 2026-11-29 numbers. Owner decision; not an automatic repair.
**Resolution:** Repaired in `33af8566` (merged at `804ff051`, the owner's follow-on fix). `api/app/schemas/ask.py:114` now reads "The user's question as a full sentence, e.g. 'Why does pressing Stop also end the answer on the server?'" (no retrieval eval case asks about Stop), and the `search_docs` description (`schemas/ask.py:179-186`) tells the model to search with the full question because a terse query sits farther from its section. `MAX_DISTANCE` stays 0.57 under the fix's pre-registered rule (c), recorded with all 60 probe distances in the spec, and the priced search-mode rerun was taken rather than reusing the old numbers (`20261129-220906-retrieval-search.json`, local). Production is unaffected: without `VOYAGE_API_KEY` the six-tool `TOOLS` omit `search_docs` (`tool_definitions`, `schemas/ask.py:209`). Re-reviewed 2026-11-30 by /audit independent at `804ff051`: the defect is gone and the change introduced no new one in this file; pytest 6,797 passed. Closed. (The prompt section's own citation example is a separate issue, F-87.)

### 71/F-88 [P3] closed - The README's Retrieval section still reads as before the full-sentence fix

**File:** README.md:112; README.md:123; README.md:127
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The "At a glance" block (README.md:24-28) reports the post-fix rerun (10 of 10 at $0.00079), but the Retrieval section's table shows only the pre-fix search row (9 passed, 7 cited, $0.00066), the paragraph at :123 still calls the cut-off "the one search miss" without saying it was addressed, and :127-128 says full context "was more accurate here at twice the cost", which no longer holds against the rerun (10 of 10 answerable, 10 of 10 cited, per the spec's fix Step 4 table). The study guide's eval section carries the rerun, so the two public write-ups disagree in emphasis.
**Suggested fix:** Add the rerun as a row (or a sentence) under the table and qualify the "more accurate" clause as the first run's result; cite the same results file the spec names. Docs only.
**Resolution:** README's Retrieval table now has both search rows (first version 9/10, cited 7, $0.00066; full-sentence hint 10/10, cited 10, $0.00079, from `20261129-220906-retrieval-search.json`), and the closing paragraph says search matched every-doc-in-the-prompt at about 60% of its cost, replacing "more accurate here at twice the cost". Awaiting re-review. Re-reviewed 2026-11-30 by /audit independent at `8cdb9ceb`: the original defects are gone (README.md:115-116 match `cost_per_answerable_usd` 0.000657 and 0.000789 and cited 7 and 10 in the two search files; 0.000789 / 0.001317 is 60%, and "more accurate at twice the cost" is removed). The repair adds a new mismatch with the rerun, so this stays open: README.md:130-131 says "14 of 16 overall; one "not covered" answer failed its narrow wording rule", but `20261129-220906-retrieval-search.json` has two failures, `docs-not-covered-pricing` and `docs-not-covered-mobile-app`, both "not covered" cases failing the same `must_match` rule (both answers say "do not cover"; the spec's fix Step 4 table lists both as FAIL). Suggested fix: "two "not covered" answers failed their narrow wording rule". Docs only. Second repair 2026-11-30: README now says the rerun failed two not-covered answers (pricing and mobile app), matching `20261129-220906-retrieval-search.json` (14/16; failures docs-not-covered-pricing, docs-not-covered-mobile-app). Awaiting re-review. Re-reviewed 2026-11-30 by /audit independent at `7f96e102`: README.md:25-28 and :128-136 now match the results files. Recomputed from `20261129-212047-retrieval-tools.json`, `20261129-212226-retrieval-search.json`, `20261129-220906-retrieval-search.json` and `20261129-212415-retrieval-full.json` with the "missing tool search_docs" failure set aside: answer checks 5, 9, 10, 10 of 10; cited 0, 7, 10, 10; `cost_per_answerable_usd` 0.000379, 0.000657, 0.000789, 0.001317 (the table's $0.00038, $0.00066, $0.00079, $0.00132). The rerun is 14 of 16 with exactly two failures, `docs-not-covered-pricing` and `docs-not-covered-mobile-app`, both on the `must_match` rule while the answers say "do not cover", as README.md:130-132 now says. Recall file: hit@4 10 of 10, hit@1 8. The first run's miss was `docs-devig-meaning` searching "what does de-vig mean" (query in the results file; the 0.688 distance is recorded in the spec only, since results files do not keep tool content). 0.000789 / 0.001317 = 0.599, so "about 60%" holds. The original defect and the second mismatch are gone and the edit introduced no new one in these lines. Closed. (The "about 24,600 tokens" claim at README.md:135 predates this repair and is recorded separately as F-90.)

### 71/F-89 [P3] closed - The primed-citation disclosure claims a primed citation in the first search run, which had none

**File:** README.md:120-124; docs/ask-lineform-study-guide.md:743-745
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The F-87 disclosure says "in every row that has the docs, one of the cited results was primed by the prompt" (README) and "one cited result in each run with the docs was primed" (study guide). In the first-version search run (`20261129-212226-retrieval-search.json`), `docs-devig-meaning` has `cited: false`: the search returned nothing close and the answer said the docs do not cover de-vig, so that row's 7 cited results do not include the primed pair. The claim holds for the full-context run and the post-fix rerun (`cited: true` in both). It also states as fact that those citations were primed, when the results show only that they could have been. The owner's honesty rule is real numbers only, and the overstatement points the wrong way for the first row.
**Suggested fix:** Say the example is one case's expected pair, so in the full-context row and the full-sentence search row one of the 10 citations may have been primed by the prompt; the first search row's 7 do not include it. Same wording in both files. Docs only; F-87 stays open on the prompt itself.
**Resolution:** Repair 2026-11-30: README and study guide now say only the two runs that cited De-vig (the full-sentence rerun and the every-doc run) may owe that citation to the example, and that the first search run did not cite it (checked: `cited` false in `20261129-212226`, true in `212415` and `220906`). The interview guide on disk says the same. Awaiting re-review. (This note was first written into the ledger's header blockquote; moved here by the 2026-11-30 independent review, which restored the header text.) Re-reviewed 2026-11-30 by /audit independent at `7f96e102`: README.md:121-126 and docs/ask-lineform-study-guide.md:743-746 both say the example `(docs/glossary.md, De-vig)` is one case's expected answer, that the full-sentence search run and the every-doc run "may owe" that one citation to it, and that the first search version did not cite it. Results files agree: `docs-devig-meaning` has `cited` false in `20261129-212226-retrieval-search.json` and true in `20261129-220906-retrieval-search.json` and `20261129-212415-retrieval-full.json`; it is the only case whose expected pair equals the example, and the no-docs run (`20261129-212047`) sends no example and cited 0. The claim is now stated as possible, not as fact, and matches in both files. Closed. F-87 stays open by the owner's choice.

### 71/F-90 [P3] closed - The public corpus size "about 24,600 tokens" is an estimate the full-context run contradicts

**File:** README.md:135; docs/commands.md:303
**Found:** 2026-11-30 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** README.md:135 says "At about 24,600 tokens the whole corpus still fits in the prompt" and docs/commands.md:303 says the full-mode system prompt is "about 24,600 tokens". The only measurement is `20261129-212415-retrieval-full.json`: each one-request answerable case totals 42,769-43,306 tokens, against 3,439-3,954 for the same case in `20261129-212047-retrieval-tools.json`, so the inlined docs add about 38,800-39,700 Claude tokens per request (the spec's own 71d cost note says "about 42,600 tokens per request"). The inlined text is 108,883 characters at the target, so 24,600 looks like a characters-divided-by-four estimate (the spec's earlier "roughly 23,000 tokens" for 92,000 characters). The owner's rule is real numbers only; the conclusion (the corpus fits, and cost is the reason to search) still holds at about 39,000.
**Suggested fix:** Replace both figures with the measured one, for example "about 39,000 tokens (each full-context request read about 42,600)", citing the full-mode results file, or label 24,600 as an estimate. Docs only.
**Resolution:** README.md, docs/commands.md and the 71d spec text now say about 39,000 tokens, measured: across the 8 cases that made one request in both `20261129-212415-retrieval-full.json` and `20261129-212047-retrieval-tools.json`, the inlined docs added 38,815-39,737 tokens (mean 39,316). The spec keeps a note that 24,600 was a characters-divided-by-4 estimate; the interview guide on disk says 39,000 too. Awaiting re-review.
Re-reviewed 2026-11-30 by /audit independent at `a7ed6164`: recomputed from the two results files, the 8 cases with one request in both runs differ by 38,815-39,737 tokens (mean 39,316), and the 13 one-request full-mode cases total 42,606-43,743. README.md:135 and docs/commands.md:303 now say about 39,000, measured, and no 24,600 remains in README.md, docs/commands.md or docs/ask-lineform-study-guide.md. Closed. The remaining wording gap beside it (two different "whole corpus" token counts, each from a different tokenizer) is a separate entry, F-92.

## Independent review

**Status:** passed
**Target commit:** a7ed61642f4cbb829a99aef14f43715b9cb40279
**Base commit:** e1ab27efa14357dcdb9dcfb02a4b9c0636d35a5b
**Base ref:** refs/heads/master
**Spec hash:** 7675bef139734ca0f025970e2a50bfb8301eb603ea39057cce51df0565689074
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-11-30T04:51:08Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-11-30T04:55:37Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `e1ab27efa14357dcdb9dcfb02a4b9c0636d35a5b..a7ed61642f4cbb829a99aef14f43715b9cb40279` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD` / `git merge-base HEAD refs/heads/master` / `git status --porcelain` / `sha256sum blueprint/context/current-feature.md`: pass (HEAD = target, merge base = base, only `review.md` and `findings.md` differ, spec hash matches)
- `C:\dev\SportAppV2\api\.venv\Scripts\python.exe -m pytest -q` (from `api/`): pass, 6797 passed
- `npm --prefix web run verify`: pass (typecheck, tests, build)
- `npx vitest run` (from `web/`, for the count): pass, 1912 tests in 124 files
- `python -m app.evals.ask --dry-run --file retrieval`: pass, 16 cases valid, no API call
- `python -m app.evals.ask --dry-run --file questions`: pass, 30 cases valid, no API call
- `python -m app.ingest.doc_chunks --dry-run`: pass, 80 chunks, 68 unchanged, 12 to embed, 0 to delete, no Voyage call (working tree incl. ledger edits; the target's corpus chunks to 70)
- Local script over `api/data/ask-evals/*.json` recomputing every public measured claim: pass, see Evidence

### Evidence

- Reviewed the full 45-file delta (`git diff e1ab27ef a7ed6164`, excluding `review.md` and `findings.md`): migration 0057, `core/doc_chunks.py`, `core/ask_docs.py`, `core/ask_eval.py`, `core/ask_cost.py`, `repositories/doc_chunks.py`, `services/ask/{embeddings,tools,loop,prompt,answer_stream,chat,preview}.py`, `ingest/doc_chunks.py`, `evals/ask.py`, both case files, schemas, config, web `askStatus`, all new tests, and README/commands/study guide/glossary/AGENTS text.
- Security: all doc SQL is parameterised (`CAST(:x AS vector)`, `unnest` arrays); Voyage errors carry only status or exception type, never body or key; the key is read only through `Settings`; `search_docs` and its prompt are sent only when a key is set; a DB failure in the tool rolls back and returns the fixed `TOOL_FAILED` text. No secret values were read or printed.
- Performance and spend: 3 searches per question enforced before the request (`QueryEmbedder`), query capped at 200 chars, query timeout 10 s with 2 attempts; the hold adds 3 x 200 embedding tokens and settles real Voyage tokens. Hold recomputed from config defaults: $0.021180, matching the study guide.
- README table recomputed from results files: no docs 5 of 10 / 0 cited / $0.000379 (`212047-retrieval-tools`); first search 9 / 7 / $0.000657 (`212226-retrieval-search`); full-sentence rerun 10 / 10 / $0.000789, 14 of 16 overall, failures `docs-not-covered-pricing` and `docs-not-covered-mobile-app` (`220906-retrieval-search`); full context 10 / 10 / $0.001317 (`212415-retrieval-full`). 0.000789 / 0.001317 = 0.60, matching "about 60%".
- Recall (`211227-retrieval-recall`): hit@4 10 of 10, hit@1 8 of 10. 30-question runs: 26 of 30 tools (`211248`), 27 of 30 search with 0 search calls (`211713`), failures overlap in one case only; 29 of 30 on 2026-11-24 (`20261124-183424`).
- F-90 re-review: 8 cases with one request in both tools and full runs differ by 38,815-39,737 tokens (mean 39,316); "about 39,000" now at README.md:135 and docs/commands.md:303; no 24,600 remains. Closed.
- Counts: 6797 pytest and 1912 Vitest match "about 6,800" and "about 1,900"; 58 migration files match "58 Alembic migrations"; target corpus chunks to 70 (findings 37, study guide 28, glossary 5), matching "70 chunks".

### Findings

- F-90 [P3] closed - corpus size now the measured about 39,000 tokens
- F-92 [P3] open - docs/commands.md gives the corpus two token sizes (39,000 Claude, 26,314 Voyage) without naming the tokenizer
- F-85, F-87, F-91 left open by the owner's choice; status unchanged. No P0 or P1 finding is open or fixed.

### Remaining risk

- Not every public figure is backed by a local results file: the 0.688 De-vig distance (tool row content is not stored in results JSON), the 60-probe threshold recheck, the 20-probe calibration and the 26,314-token first ingest exist only in the spec's recorded notes.
- The stored `doc_chunks` table lags the target corpus (the dry run plans 12 re-embeds, 10 of them the working tree's new ledger entries); search serves whatever was last ingested until a manual ingest runs.
- The measured results are one run per mode on 10 answerable questions over live data; no paid rerun was made in this review (none was permitted).
- `search_docs` against the real Neon `doc_chunks` table and Voyage was not exercised here; only mocks and dry runs ran.

## Try it now

`search_docs` is offered only when `VOYAGE_API_KEY` is set, so production (no key) is unchanged. Locally, with `VOYAGE_API_KEY`, `ANTHROPIC_API_KEY` and `ASK_ENABLED=true` in `api/app/.env`:

1. **Search alone (Voyage only, no Claude):** from `api/`, run `python -m app.services.ask.preview search_docs query="How does Ask keep its daily spending under control?"`. Expect 4 rows, each with `source`, `heading`, `distance`, `url: null`. A question off the docs (`"Who won the 2018 World Cup?"`) should return no rows and the "Nothing in Lineform's docs is close" note.
2. **In the drawer (one paid question):** start the API and web, open Ask Lineform, and ask "What happens to my question if I close the Ask drawer while it is still answering?". Expect the status "Searching Lineform's docs", then an answer citing `(docs/ask-lineform-study-guide.md, The Stop button, both ends)` as plain text, not a link.
3. **Data questions still use the data tools:** ask "What NFL games are on this week?". Expect no docs search.

Wrong: a docs citation rendered as a link, `search_docs` on a live-data question, or the tool present with no Voyage key. After editing a corpus file, `python -m app.ingest.doc_chunks --dry-run` shows what a real ingest would embed.
