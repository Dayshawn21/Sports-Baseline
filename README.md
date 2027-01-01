# Lineform

[![Verify](https://github.com/Dayshawn21/Sports-Baseline/actions/workflows/verify.yml/badge.svg)](https://github.com/Dayshawn21/Sports-Baseline/actions/workflows/verify.yml)

A sports betting research app for tennis, NFL, NBA and NHL, with soccer
schedules and odds. It ingests
matches, odds, player stats and prop lines on a schedule, and builds model
projections. It then grades those projections against the betting market,
so an edge is measured rather than assumed. An AI assistant, Ask Lineform,
answers questions about that data in plain English.

**Live demo:** <https://sportapp-web-7v3r.onrender.com>
(read-only; anyone can browse every page)
**How it works:** <https://sportapp-web-7v3r.onrender.com/#/how-it-works>

**At a glance**

- Four modeled sports (tennis, NFL, NBA, NHL) plus soccer on one FastAPI and
  React codebase, with 62 Alembic migrations on Neon Postgres.
- About 8,800 pytest and 2,200 Vitest tests, run in CI on every push.
- Ask Lineform: a Claude tool loop, built with Claude Code and no agent
  framework, over six live-data tools, plus `search_docs`, which retrieves
  Lineform's own docs from pgvector. The search tool is built and evaluated
  locally; it is not enabled in the live demo.
- Retrieval, measured 2026-11-29: the right doc section was in the top 4
  for 10 of 10 questions. With search, 9 of 10 answers passed their checks
  at first; after the tool asked for full-sentence queries, a rerun passed
  10 of 10 at $0.00079 a question. With every doc in the prompt, 10 of 10, at
  $0.00132.

![NFL game page: market beside a muted model, best line and injuries](docs/screenshots/nfl-game.png)

## What it shows

| Sport | Pages | What is a pick today |
|---|---|---|
| Tennis | Daily slate, prop board, match (research and picks tabs), player, model track record | Total Games and Game Spread picks with a book price and expected value, plus set-score, total-sets, win-a-set and serve picks from the model alone, with no price or expected value. None has passed a pre-registered check. PrizePicks lines stay gray and unranked until a forward check adopts their slice (none has yet). Moneyline picks are off (see below). |
| NFL | Game-first slate, prop board, game (matchups, usage, injuries, best line), player, model track record | None. Prop edges, the Rec Targets projection, the game-line model and the best-line view are reference only, shown in gray. |
| NBA | Slate, prop board, game (injuries, team stats), model track record | None. A reference projection with P(over) for assists only, shown in gray. |
| NHL | Slate, prop board, game (market, line movement, injuries, starting goalies), player, model track record | Goblin overs that beat the payout's break-even by at least 3 points, while that kind of line holds an adopted forward check. Every other projection is reference, shown in gray. |
| Soccer | Slate, match (market, price movement) | None. Schedules and odds only; the one model tested did not pass. Prices are hidden on the live demo until the provider agrees to their display. |

Every page shares one layout: a sidebar on desktop and a bottom tab bar on
phones. On slates, boards and player pages, green marks only a validated pick. On
track record pages, green and red mark results more than two standard errors
better or worse than their baseline. Amber marks an injury status or a warning;
every other model number is gray reference. A Watchlist saves prop lines in the
visitor's own browser, with no account, and each prop board shows whether a
saved line has moved or been pulled.

![Tennis slate](docs/screenshots/tennis-slate.png)

![NBA prop board: gray reference rows, P(over) for assists only](docs/screenshots/nba-board.png)

The tennis slate shows a pick only when a book price is stored for it, with
its modelled EV in gray; otherwise a banner says there are no validated picks. Each
match shows its model lean and the gap between the model and the market in
gray, unranked. A large EV figure is the model's own
estimate, not a validated edge. Tennis prop lines
no longer carry confidence tiers: the old tier record lost at every tier, so
it is kept as history, and each line is now graded forward by P(over) slice
under a rule written down before the data is read.

## Ask Lineform

![Ask Lineform answering "What are today's top tennis picks?"](docs/screenshots/ask-lineform.png)

A chat panel, opened from the sidebar (or the Ask tab on phones), answers
questions about NBA, NFL, NHL and tennis, such as "what are tonight's
NBA props?" or "what are today's validated NHL picks?". It is built on the Claude API
with six tools that call the same services the pages use, so the assistant
and a page cannot describe one line differently. A seventh, `search_docs`,
answers questions about how Lineform works from its written docs (see
Retrieval below).

- **Numbers come only from tool results.** Every answer links to the
  Lineform page behind it, and reference-only or rejected signals are never
  presented as picks. Asked for picks on a day with none, it says so.
- **The tool loop uses no agent framework.** Built with Claude Code, it handles
  parallel tool calls, tool errors, unknown tools and a five-round limit,
  and is tested against a mocked client. Answers stream over Server-Sent
  Events.
- **Cost is capped before Claude is called:** a per-visitor daily question
  limit, a global daily spend cap and a token cap per answer, with each
  request's tokens and estimated cost logged. A monthly limit in the
  Anthropic Console is the hard stop.
- **An eval script** (kept out of CI because it spends money) runs 30
  questions, each checking the tools called, the facts required and that
  every number in the answer appears in a tool result. A full run costs
  about two cents. On 2026-11-29 it passed 26 of 30 without `search_docs`
  and 27 of 30 with it, and the model called the search tool on none of
  those 30 data questions. The two runs failed mostly different cases, and
  the same file passed 29 of 30 five days earlier, so a point or two is
  run-to-run noise on live data, not a measured effect.

### Retrieval (`search_docs`)

The data tools cannot answer "what does de-vig mean?" or "why does the
chat stream over POST?". `search_docs` answers those from four public
docs: a [glossary](docs/glossary.md), the
[Ask Lineform study guide](docs/ask-lineform-study-guide.md), the
audit [findings ledger](blueprint/context/findings.md) and the dated
[audit evidence](docs/audit-evidence.md) moved out of it.

- **Storage:** the docs are split at `##` and `###` headings into 70
  chunks of at most 3,000 characters, embedded with Voyage `voyage-4`
  (1,024 dimensions) and stored in a pgvector table in the same Postgres
  database, with an HNSW cosine index. A manual ingest command re-embeds
  only changed chunks; a rerun with no edits embeds nothing.
- **Search:** the question is embedded and the 4 nearest chunks come back
  with their source file and heading, which the answer cites as plain text.
  If even the nearest is farther than a cosine distance of 0.57 (set from
  20 probe questions that are not eval cases), the tool says nothing is
  close and the answer says the docs do not cover it. Terse queries sit
  farther from their section, and on 60 later probes no cut-off separated
  short on-topic from short off-topic ones, so the tool asks the model to
  search with the user's full question instead.
- **Guardrails:** query embeddings count toward the daily spend cap, a
  question gets at most 3 searches, and a Voyage failure comes back as a
  note, never an error. The tool and its prompt are sent only when a Voyage
  key is set, so without one the request is byte for byte the six-tool one.

Measured 2026-11-29 on 16 questions written before any retrieval code (10
answerable, 3 the docs do not cover, 3 live-data questions that must not
search), plus the 10 answerable questions searched directly:

| | Passed the answer checks (of 10) | Cited a source | Cost per question |
|---|---|---|---|
| No docs | 5 | 0 | $0.00038 |
| `search_docs`, first version | 9 | 7 | $0.00066 |
| `search_docs`, asking for full-sentence queries | 10 | 10 | $0.00079 |
| Every doc in the prompt | 10 | 10 | $0.00132 |

The answer checks are each case's required facts, links and stop reason. Its
"must call `search_docs`" rule is left out so the rows are scored alike,
since only the search rows can call it. One caveat on the "cited" column:
when these runs were made, the prompt's citation example,
`(docs/glossary.md, De-vig)`, was also the expected answer of one eval case.
The two runs that cited it (search with full-sentence queries, and every doc
in the prompt) may owe that one citation to the example; the first search
version did not cite it. The example now names a section no case expects,
and a test keeps it that way; these runs have not been repeated since.

Searching each question directly put the right section in the top 4 for
10 of 10 (first for 8). The first version's one miss was the distance
cut-off: the model searched "what does de-vig mean", the De-vig section
ranked first at 0.688, and the tool reported nothing close. After the tool
asked for the user's full question, a rerun passed and cited all 10 (14 of
16 overall; two "not covered" answers, on pricing and a mobile app, failed
their narrow wording rule). With
that change, search matched every-doc-in-the-prompt on these questions at
about 60% of its cost per question. At about 39,000 Claude input tokens (measured: the
docs added that much to each full-context request) the whole corpus still
fits in the prompt, so cost, not accuracy, is the reason to search
here, and the gap grows with the docs. Ten answerable questions, one run per
row, is a small sample: each is 10 points.

## What I found

The interesting part of this project is what the testing showed, not the
models themselves.

- **Every signal had to pass a backtest first.** Each new signal had to beat
  the market or the production model on a held-out season, under an
  adoption rule written down before the data was read. Most failed, and the
  app says so.
- **Tennis.** On the 2023 to 2025 holdout (12,068 ATP and WTA matches), the
  Pinnacle closing line beat computed ELO and the original hand-set blend on
  log loss. A blend fitted on 2022 matched the close (+0.0002 +/- 0.0004), but
  betting its larger disagreements still lost money. So the served tennis
  model is now anchored to the market, and moneyline picks are switched off.
  A separate WTA 125 blend failed to beat the pooled one on 970 fresh 2026
  matches, so it was dropped. ATP and WTA now use an ELO computed from
  Lineform's own stored results. Men's Challenger uses ratings computed from
  TennisMyLife results when both players have at least 10 rated matches;
  otherwise it uses the market alone, or a recent TennisAbstract rating when
  there is no price. Each change followed one pre-registered check showing
  the new ratings were not meaningfully worse, which is not evidence of a
  betting edge.
- **NFL game lines.** Team ELO, a scoring rating, weather, rest and
  play-by-play efficiency were each tested against closing lines on
  2022 to 2025. None beat the close, so the model is shown as context, never
  as a pick.
- **NFL props.** The first grading of the PrizePicks prop model (2026-09-26)
  hit 48.1% of 750 calls, against a 57.7% per-pick break-even. Prop edges
  have been gray since. Frozen pre-kickoff predictions are graded weekly
  under a rule fixed before any week was played. Through week 6 of 2026,
  two of its four slices (standard unders and demon overs) have been
  rejected under that rule; the other two are still accruing. A new Rec Targets
  projection is served as a reference, but its over probability failed its
  one 2025 calibration check, so it stays hidden.
- **NBA over probabilities.** The first method passed the calibration rule
  for assists only and hid the other eight markets. A second method, with
  its rules committed to git before any fit, passes six of those eight on
  2024-25. That is development evidence only: the probabilities stay hidden
  until a single check on the first four weeks of the 2026-27 season.
- **Color is a claim.** Green means a result beat its baseline by more than
  two standard errors. Anything still accruing or unvalidated stays gray.

The live track records:
[tennis](https://sportapp-web-7v3r.onrender.com/#/tennis/model),
[NFL](https://sportapp-web-7v3r.onrender.com/#/nfl/model),
[NBA](https://sportapp-web-7v3r.onrender.com/#/nba/model),
[NHL](https://sportapp-web-7v3r.onrender.com/#/nhl/model).

![NFL model track record](docs/screenshots/nfl-model.png)

## Architecture

- **API** (`api/`): FastAPI on Python 3.11, async SQLAlchemy over Postgres.
  The code is layered: thin routers, services for orchestration, pure
  functions in `app/core/` with no I/O, and all SQL in `app/repositories/`.
- **Web** (`web/`): a React single-page app that only talks to the API.
- **Ask Lineform:** `POST /ask` in the API, streaming over SSE. The tools
  live in `app/services/ask/` and the cost math in `app/core/ask_cost.py`.
  It is off unless `ASK_ENABLED` is set.
- **Database:** PostgreSQL on Neon, with 62 Alembic migrations, and
  pgvector for the retrieval chunks.
- **Ingest:** standalone `python -m app.ingest.<name>` jobs, scheduled in
  GitHub Actions. The hosted API runs no cron jobs.
- **Hosting:** Render, a Python web service and a static site, defined in
  [`render.yaml`](render.yaml). Reports too heavy to build inside the
  512 MB instance are precomputed by the scheduled jobs and served from
  the database. That covers the NFL slate (up to 18 MB of JSON a week) and
  the NFL prop-line grading.
- **CI:** [`verify.yml`](.github/workflows/verify.yml) runs the linters, typecheck,
  both test suites and the build, plus a pinned gitleaks secret scan, on
  every push and pull request.

## Stack

- **Backend:** FastAPI, SQLAlchemy 2 (async, psycopg 3), Alembic,
  Pydantic 2, LightGBM, scikit-learn.
- **AI:** the Anthropic Messages API (Claude Haiku) for Ask Lineform;
  Voyage `voyage-4` embeddings and pgvector for its doc retrieval.
- **Frontend:** React 19, Vite, TypeScript (strict), Ant Design 5,
  Tailwind CSS v4, TanStack Query.
- **Tests:** pytest (about 8,800 tests) and Vitest (about 2,200).
- **Data:**
  - **Tennis:** livetennisapi, TennisAbstract, TennisMyLife, Odds-API.io,
    PrizePicks.
  - **NFL:** NFLverse, The Odds API, Odds-API.io, PrizePicks.
  - **NBA:** hoopR's ESPN releases, ESPN's injury feed, The Odds API,
    PrizePicks.
  - **NHL:** the NHL API, ESPN's injury and goalie feed, Odds-API.io,
    PrizePicks.
  - **Soccer:** ESPN, pinnodds (Pinnacle prices).

## Running locally

You need Python 3.11, Node 20.19 or newer, and PostgreSQL 15 or newer. The
pages fill only once the ingest jobs have run, and those need the provider
API keys listed in `api/.env.example`.

**API**

```bash
cd api
python -m venv .venv
.venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
cp .env.example app/.env                    # then set DATABASE_URL
```

Migrations need an `alembic.ini`, which is not tracked. Copy
`.claude/skills/neon-migrate/alembic.ini.template` to `api/alembic.ini`, set
`script_location = app/db/migrations`, then run `alembic upgrade head`
from `api/`.

```bash
uvicorn app.main:app --reload               # http://127.0.0.1:8000
```

On Windows, psycopg's async driver needs the selector event loop, so start
the API like this instead:

```bash
python -c "import asyncio, sys, uvicorn; sys.path.insert(0, '.'); asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy()); uvicorn.run('app.main:app', port=8000, loop='none')"
```

**Web**

```bash
cd web
npm ci
npm run dev                                 # http://localhost:3001, proxies /api to the API
```

**Checks** (the same command CI runs, from the repo root, with the API venv
active):

```bash
npm --prefix web run verify && cd api && python -m ruff check . && python -m pytest
```

## Repo map

| Path | What is there |
|---|---|
| `api/app/routers`, `services`, `core`, `repositories` | The API layers described above |
| `api/app/ingest` | Scheduled data jobs |
| `api/app/backtest` | The holdout tests and forward grading reports |
| `web/src` | Pages, hooks, typed API client, pure display helpers |
| `.github/workflows` | CI and the ingest schedules |
| `blueprint/` | The AI-assisted build workflow. It holds the plan, and a spec for every shipped feature with its test evidence. |

## About this repo

This is a personal research project, not betting advice.

The code is shared for review; all rights reserved.

The repository starts from a clean snapshot. Earlier development history is
kept privately.
