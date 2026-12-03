# AGENTS.md

Instructions for AI coding agents working in this project. This is the cross-tool
entry point: Codex, OpenCode, Cursor, GitHub Copilot, Gemini CLI, Aider, Zed,
Windsurf, and others read `AGENTS.md`. Claude Code reads `CLAUDE.md`, which imports
this file, so there is a single source of truth.

## What this is

**Lineform** (formerly SportApp V2) is a tennis betting intelligence app. It ingests ATP and WTA
matches, book odds, player stats, and props on a schedule, blends ELO, LightGBM,
and de-vigged market probabilities into a calibrated ensemble, and surfaces the
plays where the model disagrees with the market by enough to be worth a bet. It
also tracks placed bets so the edge is measurable rather than assumed.

Two parts: a FastAPI backend in `api/` (Python 3.11, async SQLAlchemy over
Postgres, LightGBM/XGBoost models) and a React SPA in `web/` (React 19, Vite,
TypeScript, Ant Design, Tailwind v4, TanStack Query).

This project uses the **AI Blueprint** workflow layer (local skills plus the
context files below). Never run a framework scaffolder in this directory.

## Read these for full context

- `blueprint/context/project-overview.md` - the project's source of truth
- `blueprint/context/coding-standards.md` - conventions to follow
- `blueprint/context/ai-interaction.md` - how to work with the user on this project
- `blueprint/context/current-feature.md` - the one feature, fix, or rollback being built right now

## Workflow

Build one feature or fix at a time, behind review gates. Skills live
in `.claude/skills/<skill>/SKILL.md` (Claude Code, `/name`) and
`.agents/skills/<skill>/SKILL.md` (Codex `$name`, Copilot, OpenCode); when
changing shared workflow behavior, update the skill in both folders. Each
skill's own description says when to use it.

Core loop: `brief` -> `feature` (or `fix`) -> `implement` -> `check` (or
`check guide` for a manual walkthrough) / `audit` -> `complete`. Also:
`blueprint-status`, `explore`, `debug`, `overview`, `invariants-review`, and
setup skills (`onboard`, `adopt`, `discovery`, `blueprint-doctor`, `tests`,
`ci`, `prototype`). Removing a shipped feature is a `/fix`; deploy setup is a
build-plan feature or a `/fix`. The workflow reference is
`blueprint/workflow.md`; read it only when a command needs it.

`autopilot` runs only when explicitly invoked and stops before `/complete`,
merge, push, deploy, or destructive actions. `continuous` also runs only when
explicitly invoked and never pushes. Nothing deploys, changes a remote service,
pushes, or publishes without a separate yes in chat.

## Automatic verification

`.github/workflows/verify.yml` runs the Verify command (under Commands) on
pull requests and pushes to `master`, with `contents: read` only. `/ci` owns
changes to it; never invent a check just to fill the command.

**This project (37c):** `verify.yml` has two jobs, `verify` (the Verify command,
with a password-free dummy `DATABASE_URL`, since no test connects) and
`secret-scan` (a pinned, checksum-verified gitleaks scanning the tracked tree
and the commits the push or pull request adds). The secret scan was a deliberate
build-plan choice for the public demo, not a default. Rename neither job without
updating any ruleset that requires it. A failing check does not stop a push;
GitHub push protection does, and is on since the repo went public (37e).

## Employer interview guide maintenance

Keep `docs/SportApp-Employer-Interview-Guide.md` current when completing an
important project change. The guide is a local, untracked file (ignored since
37e, so it never reaches the public repo); edit it on disk and never stage it.
If it is missing on this machine, skip this section. Update the relevant
passages in the same work as the change, without waiting for a separate
request. This applies to:

- Major features or sports becoming available, changing scope, or being removed.
- Architecture, technology, data provider, or deployment changes.
- Authentication, security, testing, or operational capabilities that materially
  change how the app can be described to an employer.
- Model validation findings, adopted or rejected signals, and changes to which
  outputs are recommendations versus reference information.
- Engineering decisions or measured results that provide a useful interview example.

Skip cosmetic changes, routine dependency updates, and small fixes unless they
change a claim in the guide. Check actual implementation and verification
evidence before making claims. Keep planned, implemented, validated, and deployed
work distinct; do not describe a partially completed spec as shipped. Preserve
the guide's plain-language interview style and update existing explanations
instead of appending a changelog. Mention guide updates in the work summary.

## Commands

Two apps, two command sets. Paths are relative to the repo root.

### Web (`web/`, npm)

- Dev server: `npm run dev` (http://localhost:3001, proxies `/api` to the API)
- Build: `npm run build` (runs `tsc -b` first, so this typechecks too)
- Preview production build: `npm run preview`
- Test: `npm run test` (Vitest, single run)
- Test watch: `npm run test:watch`

### API (`api/`, pip + venv)

- Dev server: `uvicorn app.main:app --reload` (http://127.0.0.1:8000)
- Install: `pip install -r requirements.txt`
- Test: `pytest`
- Migrate: `alembic upgrade head`
- New migration: `alembic revision -m "description"`

### Ingest (`api/`, each runnable standalone)

One line each. **Read `docs/commands.md` before running, scheduling or changing
one:** it holds quotas, schedules, dry-run behavior and verification limits.

- Matches: `python -m app.ingest.livetennis --days-back 1 --days-ahead 1`
- Tennis odds: `python -m app.ingest.odds_api --hours-ahead 4` (moneyline only
  since 2026-10-26; stops at `--min-requests-remaining`)
- Tennis total games: `python -m app.ingest.tennis_totals [--hours-ahead 24] [--min-credits 150] [--dry-run]`
  (The Odds API, 1 credit per tour-level key with a stored match; dry run spends too)
- Tennis props: `python -m app.ingest.prizepicks`
- ELO: `python -m app.ingest.elo --web`
- Player stats: `python -m app.ingest.player_stats --today-only`
- TennisMyLife box scores: `python -m app.ingest.tennismylife [--days-back 21] [--since YYYY-MM-DD] [--dry-run]`
- Candidate tennis ELO: `python -m app.ingest.tennis_elo` (dry run by default)
- Tennis ELO shadow freeze: `python -m app.ingest.tennis_elo_comparison` (dry
  run by default; never substitute new downloads for a stored roster's originals)
- Tennis ELO report: `python -m app.backtest.tennis_elo --count` (`--score`
  needs a separate once-only approval)
- PrizePicks projection snapshots: `python -m app.ingest.prop_snapshots [--dry-run]`
  (stores `props-v3` and the `props-v4` simulation shadow row per line)
- Tennis forward prop check (48e): `python -m app.backtest.tennis_prop_check
  [--version props-v3] [--as-of YYYY-MM-DD]` (read-only; the first real run
  needs a separate yes in chat)
- Tennis shrinkage diagnostic (66a): `python -m app.backtest.tennis_shrink_diagnostic
  --live | --history [--data-dir DIR]` (read-only exploration, never a verdict)
- Tennis shrinkage forward check (66a): `python -m app.backtest.tennis_shrink_check
  [--score --slice ATP+WTA|CHALLENGER]` (counts only by default; each slice's
  first `--score` run needs a separate yes in chat)
- Tennis prop adoption (48g): `python -m app.ingest.tennis_prop_adoption
  [--version props-v3] [--as-of YYYY-MM-DD] [--dry-run]` (stores the adopted
  slices the props page ranks; the first real run, dry run included, needs a
  separate yes in chat)
- NFL schedule + stats: `python -m app.ingest.nflverse --season 2024`
- NFL props: `python -m app.ingest.prizepicks_nfl [--relink]`
- NFL game odds: `python -m app.ingest.nfl_odds --days-ahead 14 [--dry-run]`
- NFL ESPN injury statuses: `python -m app.ingest.nfl_espn_injuries [--dry-run]`
  (needs migration `0055`; display only, downgrades the nflverse report, never clears it)
- NFL depth charts: `python -m app.ingest.nflverse_depth_charts [--season 2024] [--dry-run]`
  (2025 on is the daily ESPN layout; 2024 is the older weekly layout, where
  `snapshot_at` is the game date at 00:00 UTC, not an observed time)
- NFL depth and Out coverage (70b1): `python -m app.backtest.nfl_depth_coverage
  [--seasons 2024,2025]` (read-only counts; reads no projection or result)
- NFL usage-shift counts (70b2): `python -m app.backtest.nfl_usage_shift_counts
  --transfer T --min-own-volume M --max-multiplier X` (2024 only, refuses any
  other season; counts rows a parameter set would shift, prints no error or
  result; slow, about 10+ minutes for 18 replay weeks)
- NFL usage-shift backtest (70b3): `python -m app.backtest.nfl_usage_shift
  [--count-only]` (2024 development pick; rule pre-registered in `a0941c32`,
  pick in `43198da1`). The one 2025 holdout read (`--season 2025 --holdout`)
  is spent: every market read `insufficient` and receiving got worse, so 70c
  and 70d are not built; never rerun the holdout
- NBA schedule + box scores: `python -m app.ingest.hoopr_nba [--season 2025] [--days-back 3] [--dry-run]`
- NBA preseason: `python -m app.ingest.espn_nba_preseason [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--dry-run]`
- NBA props: `python -m app.ingest.prizepicks_nba [--dry-run] [--relink]`
- NBA injuries: `python -m app.ingest.nba_injuries [--dry-run]` (needs migration `0048`)
- NBA game odds: `python -m app.ingest.nba_odds [--days-ahead 2] [--min-credits 100] [--dry-run]`
  (3 The Odds API credits a run, dry run included)
- NHL schedule + box scores: `python -m app.ingest.nhl_api [--season 2025] [--days-back 3] [--dry-run]`
- NHL props: `python -m app.ingest.prizepicks_nhl [--dry-run] [--relink]`
- NHL frozen predictions (56c4): `python -m app.ingest.nhl_prop_predictions [--dry-run]`
  (freezes the current week's pre-puck-drop projection and P(over) into
  `sport_prop_predictions`; the first real run needs a separate yes in chat)
- NHL game odds: `python -m app.ingest.nhl_odds_io [--days-ahead 2] [--min-requests-remaining 20] [--dry-run]`
  (dry run still spends hourly Odds-API.io requests)
- NHL injuries and goalies: `python -m app.ingest.nhl_context [--dry-run] [--date YYYY-MM-DD]`
  (migration `0050` must be applied before real writes and nonempty NHL reads)
- NHL projection backtest (56b): `python -m app.backtest.nhl_projections [--season 2024] [--arms reference,last_10]`
  (read-only; development is 2024-25; any run that reads the 2025-26 holdout
  needs `--holdout` and a separate yes in chat). The opposing-goalie arms
  `opp_goalie_b05` and `opp_goalie_b10` (67a, rule in `2a74cfbf`) picked
  `beta = 0` in every market on 2024-25, so `opp_goalie` has no holdout candidate
  and the 2025-26 holdout was not read for it
- Soccer fixtures and results (23b, MLS 23g1): `python -m app.ingest.espn_soccer [--group europe|mls] [--season 2026] [--competition eng.1] [--dry-run]`
  (ESPN; `europe` is the default five leagues, about 60 calls a run; `mls`
  is `usa.1` alone, calendar-year seasons, 12 calls (6 for the 2027 Sprint
  Season), and fails from 1 July 2027 until the 2027-28 rule is set; one call
  a second; `--competition` is dry-run only; needs migration `0060`)
- Soccer three-way odds (23c): `python -m app.ingest.pinnodds_soccer [--days-ahead 14] [--dry-run]`
  (pinnodds, one request a run, dry run included, never retried; the 100-a-day
  trial key is shared with tennis; a 429 exits 75; needs migration `0061`)
- Soccer team-strength backtest (23e): `python -m app.backtest.soccer_team_strength
  --count | --develop | --score` (read-only; football-data.co.uk files in the
  gitignored `api/data/football-data/`, fetched by `python -m
  app.backtest.soccer_closing_lines --download`; rule pre-registered in
  `632f6574`, pick frozen in `9c585c6c`). The development gate failed (rating
  weight -0.11, SE 0.10): verdict `no candidate`, so the 2024-25 holdout was
  never read and `--score` refuses; a new rating is `soccer-rating-v2` under
  its own pre-registration
- Data freshness check (73): `python -m app.ingest.data_freshness [--markdown]`
  (read-only; exits 1 when an active sport's feed is older than its allowed
  age; `data-freshness.yml` runs it daily at 14:00 UTC, with backups at 18:07
  and 22:07, and the failed run is the alert)

### Ask Lineform (`api/`, 47)

Full notes, the guardrails, the SSE contract and a `curl` example: `docs/commands.md`.

- Tool preview (no API call): `python -m app.services.ask.preview <tool> key=value ...`
- Chat: `python -m app.services.ask.chat <question>`. **Every run is a paid
  request**; needs `ANTHROPIC_API_KEY`, read only through `Settings`. Never
  part of Verify or CI.
- Evals (47e): `python -m app.evals.ask --dry-run` (no API call), then
  `--confirm-spend [--only ids] [--out]` for a paid run (30 cases, about
  $0.02). 71d adds `--file retrieval` (16 cases), `--mode tools|search|full`
  and `--recall` (Voyage only). Never part of Verify or CI.
- Retrieval corpus (71b): `python -m app.ingest.doc_chunks [--dry-run]`
  embeds changed corpus chunks into `doc_chunks` with Voyage (needs
  `VOYAGE_API_KEY` and migration `0057`); run by hand after a corpus edit.
  The dry run makes no Voyage call. Never part of Verify or CI.
- **Off unless `ASK_ENABLED=true`.** In production `ASK_ENABLED` and
  `ANTHROPIC_API_KEY` are Render dashboard values (`sync: false`); never
  commit `ASK_ENABLED=true`. Production refuses to start with it on and no
  key. Locally, set it in `api/app/.env` and restart the API to try the drawer.
- Guardrails (47d, in memory, reset on restart): 20 questions per client a
  day and a $1 global daily spend cap, both refused before Claude is called.
  The Anthropic Console monthly spend limit is the hard stop.

### Verify (both apps, from the repo root)

- Verify: `npm --prefix web run verify && cd api && python -m pytest`

Web typecheck, web tests and web build, then the API tests. This is the one
automated gate: `.github/workflows/verify.yml` runs it on every pull request
and push to `master`. Locally, `python` must be the API venv (activate
`api/.venv` first, or run the halves separately with
`.venv\Scripts\python.exe -m pytest` from `api/`).

No lint command is configured.

### Deploy (Render, 37d)

`render.yaml` defines both hosted services, deployed from the repo:

- `sportapp-api`: a Python web service on the always-on `0.5c-512mb` plan in
  Virginia, beside Neon's us-east-1. It runs `uvicorn ... --proxy-headers
  --forwarded-allow-ips '*'` with `API_ENV=production` (kept for the https
  scheme); per-client limits key on Cloudflare's `CF-Connecting-IP`, not the
  spoofable `request.client.host` (F-19). Its secrets
  (`DATABASE_URL`, `ADMIN_API_KEY`, `CORS_ORIGINS`) are entered in the
  dashboard, never committed.
- `sportapp-web`: a static site built with `VITE_API_BASE_URL` set to the API
  origin. The value is read at build time, so changing it needs a web
  redeploy.

Things that are easy to get wrong:

- **Memory.** The API runs on the always-on `0.5c-512mb` plan, with 512 MB.
  Production never builds a heavy report on request; it serves copies
  stored in `report_snapshots` and returns 503 when one is missing:
  - `/nfl/slate`: `python -m app.ingest.nfl_slate_snapshot` (the previous,
    current and next week, bounded to weeks 1-18; `--weeks all` backfills).
    The four NFL workflows that write slate inputs run it as their last step,
    so any new slate input's writer must refresh it too.
    The stored body writes each history sample once (`app/core/nfl_slate_wire.py`)
    and `fetchNflSlate` expands it, which halved a 25 MB week. To change that
    shape, ship a web that reads both shapes first, deploy it, and only then
    rewrite the stored weeks.
  - `/nfl/slate/home`: the home page's slice of each week (standard full-game
    lines plus `propRowCount`, `nfl_slate_home_<week>`), stored by the same
    `nfl_slate_snapshot` run. Week 11 of 2026 was 2.1 MB against 14.2 MB, and
    the full week was the slowest home call (2026-11-23).
  - `/nfl/model/prop-lines`: `python -m app.ingest.nfl_model_snapshot`, run
    by `nfl-ingest.yml`.
  - `/nfl/model/ranking`: `python -m app.ingest.nfl_ranking_snapshot`, all
    three model versions, run by `nfl-ingest.yml`.
  - `/nba/model/ranking`: `python -m app.ingest.nba_ranking_snapshot`, run
    by `nba-ingest.yml`. The live builds of these two rankings overlapped and
    crashed the API on 2026-11-08.
  - `/nhl/model/ranking`: `python -m app.ingest.nhl_ranking_snapshot`, run
    by `nhl-ingest.yml`. Its live build took 8.3 s cold and 14 s beside the
    home page's other builds on 2026-11-22.

  Keep any new heavy report off the request path the same way. In dev a
  stored copy also wins over a live build.
- **Ingest** stays on GitHub Actions; Render runs no cron jobs.
- **Render installs `api/requirements-api.txt`**, not `requirements.txt`, which
  adds scikit-learn (about 49 MB at startup, since LightGBM imports it) and
  pytest. A new runtime dependency goes in `requirements-api.txt`;
  `tests/test_api_install.py` fails if the app needs scikit-learn to start.
- **Migrations are manual and run one command at a time** against the shared
  Neon database. `alembic.ini` is untracked, so pass one with `-c`: it needs
  `[alembic] script_location = <repo>/api/app/db/migrations` plus logging
  sections, because `env.py` calls `fileConfig`.

### Repository (37e)

Tennis Actions are split by operation into six workflows. See
`docs/tennis-actions.md` for schedules, manual choices, and dependent ELO jobs.
This operational guide supersedes the older combined-workflow description in
the generated project overview until its next regeneration. The split is local
until separately approved merge/push; GitHub runner acceptance remains pending.

- **Public:** `Dayshawn21/Sports-Baseline` (remote `origin`). Render, CI and
  every cron run from its `master`.
- **History:** it starts from one snapshot commit (`2312f3a`). Everything
  before 37e lives in the archived private `Dayshawn21/SportAppV2` (remote
  `private`), so the commit hashes in pre-37e archives resolve only there.
  Removing a pre-37e feature (a `/fix`) reads its commit from that repo.
- **Workflows register only when a push changes their file.** A new
  workflow that runs only on a schedule or by hand does not appear in
  Actions until a commit touches it.
- **GitHub pauses schedules in a public repo after 60 days with no
  commit.** After a quiet spell, re-enable them in Actions or push a commit.

**Testing is on.** Both `npm run test` and `pytest` are real, so the test gate
applies: a step that adds logic ships a passing test in the same diff. See the
Testing section of `blueprint/context/coding-standards.md` for scope.
