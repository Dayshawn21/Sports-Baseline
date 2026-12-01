# Feature: Data freshness check

**From build-plan:** feature 73
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/data-freshness-check`
**Worktree:** `.claude/worktrees/73-data-freshness-check`

## Goal

Find out within a day when an ingest feed stops landing data, not 9 days later.
The Candidate Tennis ELO job failed from 2026-11-21 to 2026-11-29 before anyone
noticed. Each workflow failure sends an email, but those emails don't cover a
job that "succeeds" with nothing written, a schedule GitHub paused, or a report
snapshot that stopped refreshing.

A daily GitHub Actions job reads the newest write time of each feed, compares
it with an allowed age, and fails the run with a table of stale feeds. GitHub's
failed-run email is the alert.

## In scope

- A pure rule set and evaluator in `app/core/` (no I/O), tested first.
- Read-only queries in `app/repositories/` for each feed's newest timestamp and
  for which sports have games in the window.
- A CLI, `python -m app.ingest.data_freshness [--markdown]`. It prints one row
  per feed (status, newest write, age, allowed age), exits 1 when any active
  feed is stale or missing, and exits 0 otherwise. It writes nothing.
- `.github/workflows/data-freshness.yml`: a daily cron plus `workflow_dispatch`
  and `contents: read`. It writes the markdown table to the job summary.
- Docs: one Commands line in `AGENTS.md`, an entry in `docs/commands.md`, and
  the interview guide (if present).

## Out of scope

- Sentry, error tracking, metrics, tracing and Render settings.
- Any API endpoint, web page or freshness badge.
- Slack, email or other alert channels beyond GitHub's failed-run email.
- Re-running or repairing a stale ingest.
- Polling GitHub's API for workflow run status. This check reads data, not runs.
- Tennis ELO candidate and shadow tables. Their own job already fails loudly,
  and they live under experiment rules.

## Build loop

One step at a time. Show the diff and the done-when evidence after each step,
then wait for approval. `/implement` offers a checkpoint commit as a per-step
choice, never automatically. `/complete` makes the feature commit.

## Build steps

- [x] **Step 1 - Pure rules and evaluator (test first).**
  `app/core/data_freshness.py` holds the following:
  - `FeedRule` (`name`, `sport`, `max_age: timedelta`)
  - `FeedObservation` (`name`, `newest: datetime | None`)
  - `FeedResult` (`status`: `fresh` | `stale` | `missing` | `inactive`, plus
    the age)
  - `evaluate(rules, observations, active_sports, now) -> list[FeedResult]`

  Rules for `evaluate`:
  - A feed whose sport is not active is `inactive` and never fails.
  - An active feed with no rows is `missing`.
  - An age equal to `max_age` counts as `fresh`. Only a larger age is `stale`.
  - A naive datetime raises an error.
  - `has_failures(results)` decides the exit code.

  Write the tests in `tests/test_data_freshness.py` and show them failing
  before the module exists.
  *Done when:* the new tests pass with fixed timestamps and no database.

- [x] **Step 2 - Queries, feed table and CLI.**
  - `app/repositories/data_freshness.py`, with one `MAX(<column>)` query per
    feed and an active-sports query. A sport is active when it has a game or
    match starting between now minus 72 hours and now plus 72 hours (tennis
    from `matches`, team sports from `sport_games`).
  - The rule list (table below) lives next to the evaluator in
    `app/core/data_freshness.py`.
  - The CLI is `app/ingest/data_freshness.py`. It prints a plain text table by
    default, and a markdown table with `--markdown`.

  **Before coding each feed:** read its writer to confirm the table, the
  timestamp column, the sport filter, and that the column moves on every
  successful run. A column that moves only when a row changes would make a
  quiet day look stale. Pick a column that moves on every run, or note the gap
  in the spec. Correct the table below to match what the writers do.
  *Done when:* the CLI tests (formatting and exit code, with the repository
  mocked) pass. A live read-only run against Neon prints every feed with a
  sensible status, and its output is pasted into Evidence.

- [x] **Step 3 - Workflow and docs.**
  - `.github/workflows/data-freshness.yml` copies the existing ingest workflow
    setup (Python 3.11, pip cache, `DATABASE_URL` secret, `contents: read`,
    a concurrency group and a 10-minute timeout). Its cron is `0 14 * * *`,
    after the morning ingests (tennis 06:30 to 13:30 UTC, NBA 09:30, NHL
    09:45). The workflow runs the CLI with `--markdown`, sends the output to
    `$GITHUB_STEP_SUMMARY` through `tee`, and keeps the CLI's exit code.
  - Docs: the `AGENTS.md` Commands line, `docs/commands.md` (what it reads,
    exit codes, how to tune an allowed age), and the interview guide passage
    on operations and observability.

  The workflow registers only after a push touches its file. Pushing waits for
  a separate yes.
  *Done when:* the YAML matches the existing workflows' shape. Seeing the
  workflow run in Actions needs a push, so that check is left for after merge.

- [x] **Step 4 - Verify.** `npm --prefix web run verify && cd api && python -m pytest`.

## Files / areas

- New: `api/app/core/data_freshness.py`,
  `api/app/repositories/data_freshness.py`,
  `api/app/ingest/data_freshness.py`, `api/tests/test_data_freshness.py`,
  `.github/workflows/data-freshness.yml`
- Edited: `AGENTS.md`, `docs/commands.md`, `blueprint/build-plan.md` (item 73,
  already added), `docs/SportApp-Employer-Interview-Guide.md` (untracked, never
  staged)

## Data / contracts

Feeds and allowed ages. Each allowed age is 1.25 x the longest gap between
writes from 2026-11-17 to 12-01, rounded up to an even hour (the owner's
choice on 2026-12-01, over ages built from the cron gaps).

| Feed | Source (to confirm) | Writer schedule (UTC) | Allowed age |
|---|---|---|---|
| tennis matches | `matches.updated_at` | daily 06:30 | 34 h |
| tennis odds | `match_odds.fetched_at` | every 4 h | 24 h |
| tennis prop lines | `props.fetched_at` | 13:00, 19:45 | 32 h |
| tennis predictions | `predictions.generated_at` | 13:30 | 40 h |
| NBA games | `sport_games` (nba) | 09:30 | 36 h |
| NBA odds | `sport_game_odds.fetched_at` (nba) | 15:00, 22:30 | 40 h |
| NBA prop lines | `sport_prop_lines.fetched_at` (nba) | 16:30, 22:15 | 36 h |
| NBA injuries | `nba_injury_snapshots.fetched_at` | every 2 h | 20 h |
| NBA ranking snapshot | `report_snapshots.computed_at` | 09:30 | 36 h |
| NHL games | `sport_games` (nhl) | 09:45 | 36 h |
| NHL odds | `sport_game_odds.fetched_at` (nhl) | every 3 h | 28 h |
| NHL prop lines | `sport_prop_lines.fetched_at` (nhl) | 14:37, 18:22, 21:27 | 34 h |
| NHL context | `nhl_context_snapshots.fetched_at` | hourly | 24 h |
| NHL ranking snapshot | `report_snapshots.computed_at` | 09:45 | 36 h |
| NFL games and scores | `sport_games` (nfl) | 07:17, 13:17 | 34 h |
| NFL odds | `sport_game_odds.fetched_at` (nfl) | every 3 h | 20 h |
| NFL prop lines | `sport_prop_lines.fetched_at` (nfl) | Thu, Sat, Sun, Mon | 88 h |
| NFL slate snapshot | `report_snapshots.computed_at`, reports starting `nfl_slate_home_` | 07:17, 13:17 (`nfl-scores`), plus weather and props runs | 34 h |
| NFL ranking snapshot | `report_snapshots.computed_at`, reports starting `nfl_model_ranking_` | Tue 15:00 | 9 d |
| NFL line grading snapshot | `report_snapshots.computed_at`, `nfl_line_grading` | Tue 15:00 | 9 d |

Step 2 findings from the writers:
- Every column above moves on every successful run: upserts set `now()`
  (`matches`, `sport_games`, `props`, `sport_prop_lines` for NBA and NHL) or
  each run inserts snapshot rows (odds, predictions, injury and context
  snapshots, `report_snapshots`).
- NFL ESPN injuries are left out: `nfl_player_espn_injuries` inserts with
  `ON CONFLICT DO NOTHING`, so `fetched_at` moves only when a new week starts.
- Tennis activity comes from `matches`, which the tennis matches feed fills. A
  dead matches ingest fails the check for about 2 days before tennis drops to
  inactive. The alert still fires.

How the check behaves:
- All times are UTC and timezone-aware. `now` is passed in, never read inside
  `core/`.
- Inactive sports are listed but never fail. This covers the off-seasons that
  match the workflow cron months, and tennis's December gap.
- The exit code is 0 when nothing active is stale or missing, and 1 otherwise.
  A database error is an uncaught failure (also a non-zero exit), so a broken
  connection still alerts.
- The check is read-only: no inserts, updates or migrations, and no paid API
  calls.

## Testing

- Write `app/core/data_freshness.py` test-first: fresh, stale, the
  exact-boundary case, missing, inactive, naive datetime, and the exit-code
  helper.
- The CLI tests cover formatting and exit codes with the repository mocked.
- The SQL is not unit-tested. Step 2's live read-only run is its evidence.
- The final gate is the Verify command.

## Evidence

### Step 2 - live read-only run (2026-12-01 19:15 UTC, Neon, read-only transaction)

`python -m app.ingest.data_freshness` exited 1 with 6 stale and 14 fresh;
every sport was active:

| Stale feed | Newest write | Age | Allowed |
|---|---|---|---|
| nba injuries | 12-01 07:14 | 12h 01m | 6h |
| nhl odds | 12-01 06:05 | 13h 10m | 8h |
| nhl context | 12-01 02:19 | 16h 56m | 4h |
| nhl ranking snapshot | 11-23 00:07 | 8d 19h | 30h |
| nfl games | 11-30 20:13 | 23h 02m | 18h |
| nfl odds | 12-01 05:58 | 13h 17m | 8h |

`gh run list` explains them:
- `nhl ranking snapshot` is a real break. `NHL Ingest` failed on 11-30, and
  `.claude/worktrees/nhl-ingest-failure-e27883` is already working on it.
- The other five come from GitHub firing schedules late and dropping some.
  Every run that started succeeded. The hourly `NHL Injury and Goalie
  Snapshots` started only at 11-30 11:43 and 12-01 02:18, and the 2-hourly
  `NBA Injury Snapshots` at 11-30 16:06 and 12-01 07:14. Allowed ages built
  from the cron gaps assume runs GitHub doesn't deliver.
- The owner chose (2026-12-01) to measure ages from 14 days of history,
  not the cron gaps.

### Step 2 - allowed ages measured (2026-12-01 22:14 UTC)

Snapshot-style feeds were measured from their own distinct write minutes over
14 days. Feeds stored by upsert keep only their latest time, so their gaps
come from the writer workflow's successful runs (`gh run list`, from 11-17):
NBA Ingest 28 h, NFL Scores 27 h (it ran 14 times against 28 scheduled),
Tennis Match Ingest 27 h, NFL Weather 24 h, NFL Ingest 168 h. NHL Ingest failed
11 of 14 runs, so NHL games and the NHL ranking use NBA Ingest's 28 h.

| Feed | Longest gap | p95 gap | Allowed |
|---|---|---|---|
| tennis matches | 26.6 h | 25.5 h | 34 h |
| tennis odds | 18.6 h | 13.7 h | 24 h |
| tennis prop lines | 24.4 h | 22.3 h | 32 h |
| tennis predictions | 30.6 h | 29.6 h | 40 h |
| nba odds | 31.6 h | 22.2 h | 40 h |
| nba prop lines | 27.7 h | 23.1 h | 36 h |
| nba injuries | 15.1 h | 12.3 h | 20 h |
| nhl odds | 21.7 h | 16.5 h | 28 h |
| nhl prop lines | 26.1 h | 21.5 h | 34 h |
| nhl context | 19.0 h | 12.0 h | 24 h |
| nfl odds | 15.8 h | 12.8 h | 20 h |
| nfl prop lines | 70.2 h | 62.8 h | 88 h |

The rerun exited 1 with 1 stale and 19 fresh. The stale feed is
`nhl ranking snapshot` (8d 22h against 36 h), the real NHL Ingest break.
Closest to the limit: `nba injuries` (15 h of 20 h) and `nfl odds` (16 h of
20 h).

### Step 3 - workflow and docs (2026-12-01)

- `.github/workflows/data-freshness.yml` parses as YAML (schedule and
  dispatch triggers, `contents: read`, 10-minute timeout). Its shape matches
  `nhl-odds.yml`. The step sets `pipefail`, so the CLI's exit 1 survives the
  `tee` into `$GITHUB_STEP_SUMMARY`. It is not run in Actions yet: the
  workflow registers only after a push.
- `AGENTS.md` and `docs/commands.md` have the command. The local interview
  guide gained a "Noticing when data stops arriving" example and a note in the
  GitHub Actions row, both marked built and not yet running.

### Step 4 - Verify (2026-12-01)

- Web: `npm --prefix web run verify` passed. Typecheck, 131 test files
  (1,971 tests) and the production build.
- API: `python -m pytest` passed, 6,819 tests in 3 min 39 s. It used the main
  checkout's venv and a dummy `DATABASE_URL`, as CI does.

## Notes for the AI

- Main checkout: `current-feature.md` there holds the open tennis ELO v4 fix.
  Work only in this worktree and never touch the main folder's spec.
- The CLI lives in `app/ingest/` because that is where the standalone
  `python -m` entry points live. It ingests nothing, and its docstring should
  say so.
- Read every setting through `Settings`. Never read `os.environ`. The workflow
  owns `$GITHUB_STEP_SUMMARY`, so the CLI just prints.
- Keep every SQL statement in the repository. `core/` stays pure.
- If a feed's allowed age makes the first live run fail on healthy data,
  correct the rule and record the reason. Never widen an age just to get a
  green run when a feed really is stale. Report a stale feed as a finding.
- Step 1 (2026-12-01): `tests/test_data_freshness.py` failed first on the
  missing module, then 10 passed. A rule with no observation raises, so a feed
  the repository forgot to query cannot pass silently.
- Step 2 (2026-12-01): 14 tests pass. The CLI opens a `SET TRANSACTION READ
  ONLY` session, so it cannot write even by mistake.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":13401,"specSha256":"048a0fd3cf7125c76dc8ded1a64702c203e5d45c5b6f0a3bbd630743a83a91fc","branch":"refs/heads/feature/data-freshness-check","head":"612eba76e473f68ba635a781789277d06019aeeb","baseRef":"refs/heads/master","baseCommit":"612eba76e473f68ba635a781789277d06019aeeb","sourceTree":"9ebbd9c37da4981c53df076b11066e416141f72e","landing":"local-merge","absentOptional":[]} -->

## Try it now

From `api/` with the venv active and `api/app/.env` pointing at the database:

```
python -m app.ingest.data_freshness
```

- **Expect:** a headline with counts, then one row per feed (20 rows) with its
  status, newest write (UTC), age and allowed age. Exit code 0 when every
  active feed is fresh, 1 when any is `STALE` or `MISSING`.
- **Expect today:** `nhl ranking snapshot` is `STALE` until the NHL Ingest
  failure is fixed, so the run exits 1.
- **Wrong:** any write to the database (the session is read-only and would
  error), a feed missing from the table, or a sport with no game within 72 h
  reported as stale instead of `inactive`.
- `--markdown` prints the same table as markdown, as the workflow writes it to
  the run summary. After a push, `Data Freshness Check` can also be started
  by hand from the Actions tab.
