# Feature: Soccer schedule and results ingest

**From build-plan:** feature 23b
**Build attempt:** 1
**Status:** verified - all six steps done; Verify passed 2026-12-02; ready for `/complete`
**Branch:** `feature/soccer-schedule-and-results-ingest`
**Worktree:** `.claude/worktrees/quirky-poincare-ee699d` (the main folder stays
on `master` for other sessions)

## Goal

Load soccer fixtures and results for the five top European leagues into the
shared `sport_*` tables, on the NHL team-sport pattern, so 23c can attach
pinnodds prices to stored matches and 23d can list them. This item stores
matches, teams and final scores only. It follows 23a's decisions
(`blueprint/history/features/23a-soccer-data-sourcing.md`, Step 5, and
`blueprint/project-plan.md` "Soccer data (23a)"); none is reopened here.

## In scope

- **Migration `0060`**: seed `soccer` in `sports`; add
  `sport_games.competition` (text), with a check that it is filled for
  `sport = 'soccer'` and null for every other sport (the pattern of NHL's
  `end_period` in `0049`).
- **Pure helpers in `app/core/soccer_season.py`** (test first): the five
  league slugs, the season for a date, a season's month windows, the ESPN
  status rule, and the Eastern game date. The week reuses
  `app/core/regular_season_week.py`.
- **ESPN ingest `app/ingest/espn_soccer.py`**: one scoreboard call per league
  per month (`.../soccer/<slug>/scoreboard?dates=YYYYMM`), paced, parsed into
  match rows with teams, kickoff, status and the 90-minute score.
- **Repository `app/repositories/soccer.py`**: team and game upserts keyed on
  `(sport, team_code)` and `(sport, source_game_id)`, as `repositories/nhl.py`
  does. All SQL lives here.
- **Backfill** 2021-22 through the live 2026-27 season, one season per run
  (about 9,700 matches, about 300 paced ESPN calls), after the migration is
  applied and each real run gets a yes.
- **Daily refresh** `.github/workflows/soccer-ingest.yml`, plus a
  `soccer games` rule in the data-freshness check (item 73) so a stopped feed
  fails that daily run.
- **Docs**: the command line in `AGENTS.md` (Ingest) and its entry in
  `docs/commands.md`.

## Out of scope

- Odds of any kind, the pinnodds client, The Odds API (23c).
- The team-name map (`app/core/soccer_names.py`). 23a assigned it to 23b only
  if 23b needs it; ESPN is the only source here and carries ids, so the map
  moves to 23c, its first user. If Step 1 finds ESPN cannot serve a season
  and football-data.co.uk is needed, stop and ask (Open questions).
- football-data.co.uk ingest (history, shots, xG, closing odds) - 23e reads
  it for backtests.
- Web: `SPORTS`, `SPORT_PAGES`, `SPORT_STATUS`, slate, match page (23d).
- Team box scores (ESPN `summary`), players, lineups, injuries, props.
- Cups, the Champions League, relegation play-offs and any match with extra
  time or penalties.
- Any model or rating (23e).

## Build loop

Build one step at a time, never the whole feature at once.

1. Plan the step before writing code.
2. The AI builds just that step, with its tests.
3. It shows the diff (not full files) with a short summary; you read it.
4. You approve, then choose in `/implement` whether to commit a checkpoint or
   roll straight on. Checkpoints are a per-step choice, never automatic;
   `/complete` makes the real feature commit.

There is no `blueprint/config.json`, so review is per step and checkpoints are
the per-step choice above.

## Build steps

- [x] **Step 1 - ESPN shape check and pure helpers (test first).** First, a
  bounded read of ESPN from a scratchpad script (never under `api/`), paced
  one call a second, no database: `dates=202108` for `eng.1` (confirms
  2021-22 is served; 23a checked only back to 2023-24), one 2025-26 month per
  league, and the current month. Record in Findings: the event fields used
  (`id`, `date`, `season.year`, `season.type` or slug, `status.type.name` and
  `completed`, competitors' `homeAway`, `team.id`, `team.displayName`,
  `score`), whether a month call returns every match of that month or pages
  (check `limit`), any non-league event under a league slug (for example a
  relegation play-off) and how to tell it apart, and the status names seen.
  Then write failing tests for `app/core/soccer_season.py` and make them pass:
  - `SOCCER_COMPETITIONS = ("eng.1", "esp.1", "ger.1", "ita.1", "fra.1")`.
  - `current_soccer_season(today)`: the start year, rolling over on 1 July.
  - `season_months(season)`: July of the start year through June of the next
    (12 months; empty months cost one call each and return nothing).
  - `soccer_status(name, completed, home_score, away_score)` returning the
    stored status, or `None` for an unknown name or state (stored as
    `scheduled` with no score and counted); scores are kept only for
    `final`. Rule in Data / contracts.
  - `eastern_game_date(start_utc)`: the US Eastern date of kick-off.
  - `is_league_match(season_slug)`: false for a play-off (added after the
    probe found one under `ita.1`).

  *Done when:* Findings records the ESPN facts above, including the 2021-22
  answer, and `pytest tests/test_soccer_season.py` passes after being shown
  failing first.

- [x] **Step 2 - Scoreboard parser.** `parse_scoreboard(payload, competition,
  season)` in `app/ingest/espn_soccer.py` returns `SoccerMatch` rows plus a
  `Counter` of skip reasons (`missing_id`, `missing_team`, `bad_kickoff`,
  `not_league_match`, `wrong_season`, and `unknown_status:<name>`, which
  counts a row that is still stored). Then a
  season builder that dedupes by event id (a month boundary or a re-dated
  match can appear twice; the later fetch wins) and assigns `week` with
  `regular_season_week` from the season's first match in any of the five
  leagues. Tests use small hand-built payloads in the shape Step 1 recorded,
  with no network: a final, a scheduled match, a postponed one, an in-play
  status, an unknown status, a missing score on a completed match, a
  non-league event, and a week 1 that starts mid-August.
  *Done when:* the parser and week tests pass and the unknown-status case is
  counted and stored with no score.

- [x] **Step 3 - Migration `0060` and repository.** Write
  `0060_soccer_games.py` (revises `0059`; confirm `0059` is still the head on
  `master` before writing): insert `('soccer', 'Soccer')` into `sports`, add
  `sport_games.competition` (`sa.Text`, nullable), and
  `ck_sport_games_soccer_competition`:
  `(sport = 'soccer') = (competition IS NOT NULL)`. Downgrade refuses up
  front while any soccer game exists (as `0059` does for three-way rows),
  then drops the check and column and deletes the `sports` row. Write `app/repositories/soccer.py` with `upsert_team` and
  `upsert_games` on the `repositories/nhl.py` pattern, setting
  `competition`, and returning ESPN event id to stored id.
  *Done when:* `alembic upgrade head --sql` (offline, no database) prints the
  expected DDL, the full API suite still passes, and the migration is shown
  for approval. **Applying it to Neon is a separate yes in chat**, run as one
  command.

- [x] **Step 4 - Runnable ingest and dry runs.** Wire `run()` and `_main()`:
  `python -m app.ingest.espn_soccer [--season 2025] [--competition eng.1]
  [--dry-run]`. With no `--season` it loads the current season in full, so a
  re-dated postponed match anywhere in the season is picked up and the week
  stays correct (about 60 calls a run, about 1 to 2 minutes). Pacing one call
  a second; `403`, `429`, `5xx` and transport errors retry with backoff
  through `tenacity`; a league that still fails is reported and fails the run
  after the others finish, and a real run then writes nothing (a missing
  league could hold week 1). `--competition` is for dry runs only, for the
  same reason. Prints per-league counts by status and the skip counter. *Done when:* `--dry-run --season 2025` reports, per league, final
  matches equal to 23a's football-data.co.uk counts (EPL, La Liga and
  Serie A 380, Bundesliga 306, Ligue 1 306) or each difference is listed and
  explained in Findings; and `--dry-run` for the current season shows
  scheduled matches ahead of today. No database writes.

- [x] **Step 5 - Backfill.** After the migration is applied, and with a yes
  in chat for the real writes, run seasons 2021 through 2026 one at a time.
  *Done when:* Findings has a season by league table of stored matches by
  status from a read-only SQL count, completed seasons match the expected
  counts (2021-22 and 2022-23 Ligue 1 had 20 teams, so 380; 306 from
  2023-24) or the differences are explained, `competition` is filled on
  every soccer row, and 96-plus teams exist with ESPN ids as `team_code`.

- [x] **Step 6 - Daily refresh, freshness rule and docs.** Add
  `.github/workflows/soccer-ingest.yml` (daily, 08:15 UTC, after the
  European evening matches; `workflow_dispatch`; `contents: read`;
  `DATABASE_URL` secret; the `nhl-ingest.yml` setup steps) running
  `python -m app.ingest.espn_soccer`. Add `FeedRule("soccer games",
  "soccer", _hours(36))` in `app/core/data_freshness.py` and its
  `sport_games.updated_at` query in `app/repositories/data_freshness.py`,
  with the existing freshness tests extended. Add the AGENTS.md Ingest line
  and the `docs/commands.md` entry (calls per run, pacing, dry run touches
  only ESPN). Update the local interview guide if present (never staged).
  *Done when:* the freshness tests pass, the workflow YAML parses, and Verify
  passes. The workflow registers only after a push, which is not part of
  this item.

## Files / areas

- New: `api/app/core/soccer_season.py`, `api/app/ingest/espn_soccer.py`,
  `api/app/repositories/soccer.py`,
  `api/app/db/migrations/versions/0060_soccer_games.py`,
  `api/tests/test_soccer_season.py`, `api/tests/test_espn_soccer.py`,
  `.github/workflows/soccer-ingest.yml`.
- Changed: `api/app/core/data_freshness.py`,
  `api/app/repositories/data_freshness.py`, `api/tests/test_data_freshness.py`,
  `AGENTS.md`, `docs/commands.md`.
- Read for patterns: `api/app/ingest/nhl_api.py`, `api/app/repositories/nhl.py`,
  `api/app/ingest/hoopr_nba.py` (`_ESPN_STATUSES`, `_status`),
  `api/app/core/regular_season_week.py`, `api/app/core/nhl_season.py`,
  migration `0049`, `.github/workflows/nhl-ingest.yml`.

## Data / contracts

**`sports`**: one row, `code = 'soccer'`, `name = 'Soccer'`.

**`sport_teams`** (`sport = 'soccer'`): `team_code` = ESPN team id as text
(`357`), never the abbreviation (`BRE`, `MON`, `PAR` collide); `name` =
ESPN `displayName`, last write wins; `conference` and `division` null.

**`sport_games`** (`sport = 'soccer'`), upsert key `(sport, source_game_id)`:

| Column | Value |
|---|---|
| `source_game_id` | ESPN event id |
| `competition` | ESPN league slug, one of the five |
| `season` | start year (2026 = 2026-27); rows whose ESPN `season.year` differs are skipped and counted |
| `week` | Monday-to-Sunday US Eastern week; week 1 holds the season's first match in any of the five leagues |
| `game_type` | `REG` |
| `start_utc` | ESPN `date` (UTC) |
| `game_date` | US Eastern date of `start_utc` |
| `home_team_id`, `away_team_id` | from `homeAway` |
| `home_score`, `away_score` | 90-minute result, only when `status = 'final'`, else null |
| `status` | per the rule below |

On conflict the row's date, kickoff, teams, week, scores and status update
(a re-dated postponed match moves in place); `competition` and `season` are
written on insert and also refreshed.

**Status rule** (from `hoopr_nba.py`, made explicit for soccer):

- `STATUS_POSTPONED` to `postponed`, `STATUS_CANCELED` to `canceled`, no
  score.
- `STATUS_FULL_TIME` with `completed` true and both scores parsed as
  integers: `final` with scores. It is the only full-time name seen (23a and
  Step 1).
- `STATUS_SCHEDULED`: `scheduled`, no score.
- `STATUS_ABANDONED`: `abandoned`, no score (ESPN sends the score at the
  stoppage), never graded and never shown as upcoming. Owner's decision,
  2026-12-02, after Step 4 found Nantes v Toulouse.
- Anything else, including in-play names, a completed match with an
  extra-time or penalty status, or a missing score: stored as `scheduled`
  with no score, logged, and counted as `unknown_status:<name>`, so it is
  never graded. Only observed names are listed, so an in-play match caught
  by a refresh is counted, not guessed.

**ESPN access**: keyless, unofficial, `site.api.espn.com`. One call per league
per month, one call a second; a burst got `403` in 23a and recovered in
minutes.

## Testing

Test gate on. Test first for `app/core/soccer_season.py`. Parser and season
builder tests use hand-built payloads, no network. Repository SQL and the
workflow are checked by running them (offline migration SQL, dry runs, the
read-only counts in Step 5), not unit tests. Final gate is Verify:
`npm --prefix web run verify && cd api && python -m pytest`.

Baseline at `a369c066` (2026-12-02, this worktree, before any change):
passed, with web typecheck and build, 1,971 web tests and 6,873 API tests.
This worktree has no `api/app/.env`, so the API half ran with CI's dummy
`DATABASE_URL=postgresql://localhost/ci` and the main folder's
`api/.venv` (without it, collection fails on `Settings`).

## Notes for the AI

- **Neon is shared.** Applying `0060` and every non-dry-run ingest each need a
  separate yes in chat; run migrations one command at a time with `-c` and an
  `alembic.ini` outside the repo (AGENTS.md, Deploy).
- **Before migration `0060`**, check that no other branch has claimed
  `0060` (`git log master -- api/app/db/migrations/versions`, and the other
  worktrees). Renumber before it is applied, never after.
- **ESPN etiquette.** Pace one call a second and keep probes bounded.
  Never call pinnodds, The Odds API, Odds-API.io or PrizePicks in this item.
- **Postponement ids.** 23a saw a rearranged EPL match keep its ESPN event id;
  NBA's comment in `hoopr_nba.py` says ESPN reissued NBA ids. If a soccer
  replay arrives under a new id, the old row stays `postponed` and the new one
  is a normal match; both cases are fine, just record which one is seen.
- **Kick-off placeholders.** ESPN may list an unconfirmed kick-off at a
  placeholder time; store what it sends and let the daily full-season
  refresh correct it.
- **football-data.co.uk** is not called by the ingest. Its 23a counts are the
  completeness check; credit the site if results are described.
- **Display rule** (23a) applies to odds only, so nothing here is restricted.
- **Interview guide**: soccer gains stored fixtures and results; keep it
  "in progress", not shipped.
- Writing: no em dashes in code comments, docs, Findings or commits.

## Findings

### Step 1 - ESPN shape (probed 2026-12-02)

14 keyless ESPN scoreboard calls, paced 1.5 s, no `403`. No other provider
called. Script and raw bodies stay in the session scratchpad.

| Call | Events | Statuses | `season` (year, type, slug) |
|---|---|---|---|
| `eng.1` `202108` | 30 (13 to 29 Aug 2021) | `STATUS_FULL_TIME` 30 | 2021, 10268, `2021-22-english-premier-league` |
| `eng.1` `202603` | 32 | `STATUS_FULL_TIME` 32 | 2025, 13481, `2025-26-english-premier-league` |
| `eng.1` `202603` `limit=500` | 32, byte-identical | same | same |
| `esp.1` `202603` | 36 | `STATUS_FULL_TIME` 36 | 2025, 13561, `2025-26-laliga` |
| `ger.1` `202603` | 31 | `STATUS_FULL_TIME` 31 | 2025, 13547, `2025-26-german-bundesliga` |
| `ita.1` `202603` | 36 | `STATUS_FULL_TIME` 36 | 2025, 13447, `2025-26-italian-serie-a` |
| `fra.1` `202603` | 31 | `STATUS_FULL_TIME` 31 | 2025, 13546, `2025-26-ligue-1` |
| `eng.1` `202612` (current) | 60 | `STATUS_FULL_TIME` 1, `STATUS_SCHEDULED` 59 | 2026, 14308, `2026-27-english-premier-league` |
| `ger.1` `202305` | 36 | `STATUS_FULL_TIME` 36 | 2022, 11142 |
| `ita.1` `202306` | 11 | `STATUS_FULL_TIME` 11 | 2022, 11193, `regular-season` (10); **2022, 11813, `relegation-playoff` (1)** |
| `ger.1` `202306`, `fra.1` `202406`, `fra.1` `202207` | 0 | | |
| `ger.1` `202405` | 27 | | 2023, 11945 |

- **2021-22 is served** (Open question 1 is closed: no fallback needed).
- **No paging.** A month returns all its matches (60 in December 2026);
  `limit=500` changed nothing. Step 4's per-season counts will confirm it.
- **Fields used:** event `id`, `date` (`2021-08-13T19:00Z`, UTC), `season.year`
  (the start year), `season.slug`, `status.type.name` and `.completed`;
  `competitions[0].competitors[]` with `homeAway`, `team.id`,
  `team.displayName`, and `score` as a string (`'2'`).
- **Non-league events:** Serie A's 2022-23 relegation tie-break (Spezia v
  Verona) is under `ita.1` with slug `relegation-playoff`, so football-data's
  380 excludes it. The Bundesliga and Ligue 1 relegation play-offs are not
  under the league slugs. Rule: a slug containing `playoff` is skipped as
  `not_league_match`. Regular-season slugs are not uniform (`regular-season`
  in Serie A 2022-23), so the rule cannot match a fixed slug.
- **Statuses seen:** only `STATUS_FULL_TIME` and `STATUS_SCHEDULED`. No
  postponed, in-play or abandoned names appeared.

### Step 2 - Parser on real bodies

The Step 1 scratchpad bodies parse cleanly: every event became a match except
the Serie A relegation tie-break (`not_league_match` 1). December 2026 EPL
gave 60 matches (1 `final` with its score, 59 `scheduled` without). No
network call in this step.

### Step 3 - Migration and repository

- `0060` was unclaimed on every local and `origin` ref and in every
  worktree; `0059` (`2928d38b`) is the head on `master`.
- `alembic upgrade 0059:0060 --sql` (offline, dummy URL, a scratchpad ini)
  printed the `sports` insert, `ADD COLUMN competition TEXT` and the check;
  `downgrade 0060:0059 --sql` printed the refusal block, then the drops and
  the delete. Not applied to Neon.
- API suite: 6,910 passed.

### Step 4 - Dry runs (2026-12-02)

About 132 paced ESPN calls in total (60 per run plus 12 to find one match),
no `403`, no database. A run takes about 66 seconds.

| League | 2025-26 final | football-data.co.uk 2025-26 | 2026-27 final / scheduled | football-data.co.uk to 30 Nov |
|---|---|---|---|---|
| `eng.1` | 380 | 380 | 121 / 259 | 120 (+1 on 1 Dec) |
| `esp.1` | 380 | 380 | 139 / 241 | 139 |
| `ger.1` | 306 | 306 | 99 / 207 | 99 |
| `ita.1` | 380 | 380 | 130 / 250 | 130 |
| `fra.1` | 305 + 1 abandoned | 306 | 108 / 198 | 108 |

- Every 2026-27 fixture is listed (380 / 380 / 306 / 380 / 306 in total);
  no skips.
- **The one difference:** Nantes v Toulouse, ESPN event `746714`,
  2026-05-17T19:00Z, `STATUS_ABANDONED`, `completed` false, score `0-0`.
  football-data.co.uk counts it among its 306 rows (presumably a recorded or
  awarded result). It now stores as `abandoned` with no score (Open
  question 3).
- Tests: 13 more in `test_espn_soccer.py` (mock transport: 60 calls, week
  numbering across leagues, a failed league, retry policy, input checks, the
  summary); 50 soccer tests pass.

### Migration `0060` applied (2026-12-02)

Applied to Neon on the owner's yes, as one `alembic upgrade 0060` command
(from `0059`), with the main folder's `api/app/.env` copied into this
worktree (git-ignored, never staged). A read-only check afterwards:
`alembic_version` is `0060`; `sports` has `('soccer', 'Soccer')`;
`sport_games.competition` is nullable `text`; the check reads
`CHECK (((sport = 'soccer'::text) = (competition IS NOT NULL)))`; no row has
a `competition` yet.

### Step 5 - Backfill (2026-12-02)

Six real runs on the owner's yes, seasons 2021 to 2026 in order, each about
60 paced ESPN calls and one transaction; every run exited 0 with no failed
league. 10,660 soccer games stored. Read-only counts afterwards:

| Season | `eng.1` | `esp.1` | `ger.1` | `ita.1` | `fra.1` |
|---|---|---|---|---|---|
| 2021-22 | 380 final | 380 final | 306 final | 380 final | 380 final |
| 2022-23 | 380 final | **375 final, 5 scheduled** | 306 final | 380 final (play-off skipped) | 380 final |
| 2023-24 | 380 final | 380 final | 306 final | 380 final | 306 final |
| 2024-25 | 380 final | 380 final | 306 final | 380 final | 306 final |
| 2025-26 | 380 final | 380 final | 306 final | 380 final | 305 final, 1 abandoned |
| 2026-27 (live) | 121 / 259 scheduled | 139 / 241 | 99 / 207 | 130 / 250 | 108 / 198 |

- Integrity: `competition` filled on every soccer row; every `final` has
  both scores and no other status has one; `game_type` is `REG` on all
  10,660; 138 teams, every `team_code` a numeric ESPN id. Weeks run 1 to
  about 44 per season.
- **ESPN gap, La Liga 2022-23:** five played matches from 11 to 15 February
  2023 (event ids `643979`, `643973`, `643974`, `643976`, `643971`, for
  example Real Madrid v Elche on 15 Feb) still read `STATUS_SCHEDULED`,
  `completed` false on ESPN, with scores filled in. The rule stores them as
  `scheduled` with no score, as designed: a non-completed status is never
  graded. They are 5 of 8,908 matches in the five finished seasons (0.06%),
  all in La Liga 2022-23, which is one of 23e's full Pinnacle seasons. Not
  patched here (no fallback source in 23b); see Open question 4.

### Step 6 - Refresh, freshness and docs

- `.github/workflows/soccer-ingest.yml`: daily 08:15 UTC, year-round (the
  leagues publish fixtures in June and July), `workflow_dispatch`,
  `contents: read`. The YAML parses; it registers only after a push.
- `soccer games` feed rule (36 hours, no run history yet) and its
  `sport_games.updated_at` query; the freshness tests pass (14).
- `AGENTS.md` Ingest line and `docs/commands.md` entry (and the freshness
  entry now counts 21 feeds).
- Interview guide (local, untracked, in the main folder) updated: soccer is
  in progress with fixtures and results loaded.
- **Final Verify** (2026-12-02): web typecheck and build, 1,971 web tests;
  6,925 API tests passed.

## Open questions

1. ~~If ESPN does not serve 2021-22~~: closed by Step 1; it does.
3. ~~Abandoned matches~~: decided 2026-12-02, store `abandoned` with no
   score (Data / contracts). Mapped in `soccer_status` with tests shown
   failing first; 52 soccer tests pass.
4. **Five unclosed La Liga 2022-23 matches** (Step 5). Leave them
   `scheduled` and let 23e take those results from football-data.co.uk
   (which already has them), or fill them in a later fix? Not blocking 23b:
   the rule did what it should, and a daily refresh only touches the season
   in progress.
2. **Refresh scope.** The spec reloads the whole current season daily (about
   60 ESPN calls, one a second) for simplicity and correct re-dating. A
   lighter window (days back and ahead, about 10 calls) needs the season's
   week-1 date read from the database. Keep the full-season reload? (Not
   blocking: the spec proceeds with it unless you say otherwise.)


<!-- blueprint:completion {"schemaVersion":2,"specBytes":22703,"specSha256":"5144077eb29095fa0f81ce0abe2c374f7c89c630812ea22ca86c31189ba50aca","branch":"refs/heads/feature/soccer-schedule-and-results-ingest","head":"d0f5b6b5c468c378e3780beab0732f0122c7d2fe","baseRef":"refs/heads/master","baseCommit":"a369c066345b42c7456950bbac3562e5bfcc5816","sourceTree":"e23204bab5ff005ea71f74b50e564db9e0e83bf0","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** d0f5b6b5c468c378e3780beab0732f0122c7d2fe
**Base commit:** a369c066345b42c7456950bbac3562e5bfcc5816
**Base ref:** master
**Spec hash:** 5144077eb29095fa0f81ce0abe2c374f7c89c630812ea22ca86c31189ba50aca
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-02T17:25:19Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-02T17:29:17Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

## Handoff

Review the active spec and the complete `a369c066345b42c7456950bbac3562e5bfcc5816..d0f5b6b5c468c378e3780beab0732f0122c7d2fe` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

## Commands

- `git rev-parse HEAD`, `git merge-base HEAD master`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain`: pass (HEAD, merge base and spec hash match the request; only `review.md` differed before the review)
- `npm --prefix web run verify` (tsc -b, vitest run, vite build): pass
- `DATABASE_URL=postgresql://localhost/ci <main api/.venv>/python -m pytest` from `api/`: pass (6,925 passed)

## Evidence

- Full delta reviewed: 13 files, `soccer-ingest.yml`, `AGENTS.md`, `core/data_freshness.py`, `core/soccer_season.py`, migration `0060_soccer_games.py`, `ingest/espn_soccer.py`, `repositories/data_freshness.py`, `repositories/soccer.py`, three test files, `current-feature.md`, `docs/commands.md`.
- Spec contract checked: status rule (final only with completed and both integer scores; abandoned, postponed, canceled keep no score; unknown stored `scheduled` and counted), play-off skip, season filter, dedupe with later fetch winning, week 1 from the first match across all five leagues, a real run with a failed league stores nothing, `--competition` refused for real runs, migration check `(sport = 'soccer') = (competition IS NOT NULL)` with a guarded downgrade, upsert keys and refreshed columns.
- Layering matches the NHL pattern: SQL only in `repositories/soccer.py`, `core/soccer_season.py` pure, repository imports the ingest dataclass as `repositories/nhl.py` does.
- Security: all SQL parameterized; league slug comes from a fixed allow-list; workflow has `contents: read` and only the `DATABASE_URL` secret; no new route, so `require_api_key` does not apply; no secret in the delta.
- Cross-sport leakage: scanned every SQL block naming `sport_games` outside migrations; each is sport-filtered or joined through a sport-scoped table, and nothing enumerates the `sports` table, so stored soccer rows cannot reach NBA, NHL or NFL reads.
- Performance: about 60 paced calls a run, bounded retries (5 attempts, at most 75 s of backoff per failing call, and a failing league stops after its first failed month); chunked upserts; no request-path work added.

## Findings

- F-98 [P3] open - the real-run store gate in `espn_soccer.run()` has no test
- F-99 [P3] open - the soccer command entries split the NHL group in `AGENTS.md` and `docs/commands.md`

## Remaining risk

- Check was not required and was not run; no ingest, migration, database or ESPN call was made in review, so the backfill counts and applied migration in the spec Findings were not re-verified.
- The parser fails closed (whole run errors, nothing written) rather than skipping a single record if ESPN ever sends `null` for `season`, `status` or `competitions`; only a stopped feed alert would surface it.
- `soccer-ingest.yml` is unproven on a GitHub runner until it registers after a push.
- The local interview guide update is outside this worktree and was not inspected.

## Try it now

Run or do:

From `api/` with the API venv active (calls ESPN only, about 12 calls at one a
second; no database read or write):

```powershell
python -m app.ingest.espn_soccer --dry-run --competition eng.1
```

Expected:

```text
Soccer would load 380 matches for the 2026 season
  eng.1: final N, scheduled 380 - N; 20 teams
Skipped: none
```

N is the number of 2026-27 EPL matches played so far (121 on 2026-12-02).

This proves:

The ESPN scoreboard parser and season builder load the whole live EPL season,
one row per fixture, with played matches as `final` and the rest `scheduled`.
