# Feature: Soccer three-way odds

**From build-plan:** feature 23c
**Build attempt:** 1
**Status:** verified - all five steps done; Verify passed 2026-12-02; ready for `/complete`; 3 pinnodds requests spent
**Branch:** `feature/soccer-three-way-odds`
**Worktree:** `.claude/worktrees/quirky-poincare-ee699d` (the main folder stays
on `master` for other sessions)

## Goal

Store Pinnacle's full-time home/draw/away price for every upcoming soccer
match 23b loaded, from pinnodds, in `sport_game_odds` as `moneyline_3way`,
de-vigged, within the 100-request daily trial limit shared with tennis. This
gives 23d a market to show and 23e a forward price record. It also builds the
committed team-name map (pinnodds and football-data.co.uk names to ESPN team
ids) that 23b handed forward. 23a's decisions
(`blueprint/history/features/23a-soccer-data-sourcing.md`, Steps 2 and 5;
`blueprint/project-plan.md` "Soccer data (23a)") are not reopened.

**Prerequisite met:** 23b is on `master` (`a1e8b0f0`, `0e5627ae`): migration
`0060` is applied on Neon, `sport_games.competition` exists, and 10,660
soccer games and 138 teams are stored.

## In scope

- **Team-name map `app/core/soccer_names.py`** (test first): pinnodds and
  football-data.co.uk spellings to ESPN team id, accents folded as
  `nhl_names.fold_name` does, covering every team stored for 2021-22 to
  2026-27.
- **Board parser and matcher `app/core/pinnodds_soccer.py`** (test first):
  the five league ids, parent events only, the `num_0` three-way price,
  de-vig, and the match to one stored game.
- **Migration `0061`**: `pinnodds` added to `ck_sport_game_odds_provider`;
  `PINNODDS` added to `app/core/odds_providers.py`.
- **Settings** `pinnodds_api_key` (read only through `Settings`).
- **Repository** `soccer.get_upcoming_games` in `app/repositories/soccer.py`.
- **Ingest `app/ingest/pinnodds_soccer.py`**: one board request a run,
  written through the shared `sport_game_odds.insert_snapshot`.
- **Schedule** `.github/workflows/soccer-odds.yml`, every 6 hours (4
  requests a day, 23a's proposal), plus a `soccer odds` freshness rule.
- **Docs**: the AGENTS.md Ingest line and the `docs/commands.md` entry, with
  the shared budget.

## Out of scope

- Totals, handicaps, team totals and first-half prices (Open question 2).
- pinnodds' `/kit/v1/closing` endpoint and any post-kick-off closing store
  (Open question 1). The shared writer refuses started games by design.
- Any API route, web page, export or Ask Lineform tool that returns soccer
  odds (23d decides display, under 23a's terms rule).
- football-data.co.uk ingest of results, stats or closing odds (23e). This
  item reads its CSVs only to collect team spellings.
- The Odds API fallback (no credits spent), Odds-API.io (never for soccer).
- Any model, edge or signal (23e).
- The five unclosed La Liga 2022-23 matches (23b Open question 4).
- Tennis's use of pinnodds (`fix/tennis-odds-coverage-probe`).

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

- [x] **Step 1 - Collect spellings, then the name map (test first).**
  Collection, from a scratchpad script (never under `api/`):
  - a read-only Neon query of `sport_teams` (`sport = 'soccer'`: id,
    `team_code`, `name`) and of which competitions and seasons each team
    played, for the map's coverage list;
  - football-data.co.uk `E0`, `SP1`, `D1`, `I1`, `F1` for 2021-22 to 2026-27
    (30 keyless downloads, paced), `HomeTeam` and `AwayTeam` names;
  - **one pinnodds board request** (`GET /kit/v1/prematch/fixtures?sport_id=1`,
    1 of the day's 100; a separate yes in chat), saved in the scratchpad for
    Steps 2 and 4. It shows only teams on the current board, so other
    2026-27 pinnodds spellings are added when first seen (Notes).

  Then write failing tests and make them pass for
  `soccer_team_id(name) -> str | None` (fold accents, casefold, collapse
  whitespace, then look up) and the map behind it.
  *Done when:* `pytest tests/test_soccer_names.py` passes after being shown
  failing first, with cases for `Man United`, `Manchester United`,
  `Nott'm Forest`, `FC Koln`, an accented name, an unmapped name returning
  `None`, and a check that no key maps to two ids; Findings records that
  every football-data.co.uk name in the 30 files and every top-five team name
  on the saved board resolves, and that every stored team has a
  football-data.co.uk spelling (or lists the exceptions).

- [x] **Step 2 - Board parser and matcher (test first).** In
  `app/core/pinnodds_soccer.py`:
  - `SOCCER_LEAGUES = {1980: "eng.1", 2196: "esp.1", 1842: "ger.1",
    2436: "ita.1", 2036: "fra.1"}` (23a Step 2). Corners and Bookings leagues
    have other ids and are skipped.
  - `parse_board(payload)`: one record per parent event (`parent_id` null)
    in those leagues, with `event_id`, competition, home and away names,
    `starts` (UTC), and the `periods.num_0.money_line` decimal `home`,
    `draw`, `away`, each a number above 1.0. A child event, a missing draw,
    or a malformed field is skipped and counted.
  - `three_way_market(record) -> GameMarket`: implied probabilities `1/d`,
    `devig_n_way` in home, draw, away order, American odds by
    `decimal_to_american`, `market = "moneyline_3way"`, `first_side "home"`,
    `second_side "away"`, `line None`, and `raw_market` holding only
    `{"period": "num_0", "league_id", "money_line": {home, draw, away}}`.
  - `match_soccer_game(record, games)`: both names through
    `soccer_team_id`, the stored game with the same competition, the same
    home and away ESPN ids in that order, and a start within
    `MATCH_WINDOW = 6 hours` (as NBA and NHL); exactly one candidate or
    `None`. A reversed home and away is counted `home_away_reversed` and
    never stored flipped: league play has no neutral venue, so a reversal
    is a data error.

  Tests use small hand-built payloads in the recorded shape (never a raw
  pinnodds body, which the terms keep out of the repo).
  *Done when:* the parser and matcher tests pass after being shown failing
  first, including a child event, a missing draw, a Corners league, an
  unmapped name, a reversed fixture, two candidates, and a de-vig check that
  the three probabilities sum to 1; and the saved Step 1 board, parsed
  offline, gives per-league counts close to 23a's (19 / 22 / 18 / 20 / 18
  then), recorded in Findings.

- [x] **Step 3 - Provider, migration `0061`, setting and repository.**
  Confirm `0060` is still the head on `master` and that no branch or worktree
  has claimed `0061` (none had on 2026-12-02). Write
  `0061_sport_game_odds_pinnodds.py`: drop and re-create
  `ck_sport_game_odds_provider` with `'pinnodds'` added. Downgrade refuses up
  front while any `pinnodds` row exists, as `0059` does. Add
  `PINNODDS = "pinnodds"` to `PROVIDERS`, `pinnodds_api_key: str = ""` to
  `Settings`, and `get_upcoming_games(db, days_ahead, *, now=None)` to
  `repositories/soccer.py` on the `repositories/nhl.py` pattern: scheduled
  `REG` soccer games in `(now, now + days_ahead]`, with `competition` and
  both teams' `team_code`, every join filtered to `sport = 'soccer'`.
  *Done when:* `alembic upgrade 0060:0061 --sql` and `downgrade 0061:0060
  --sql` (offline, a scratchpad ini) print the expected DDL, the API suite
  passes, and the migration is shown for approval. **Applying it to Neon is
  a separate yes in chat**, run as one command.

- [x] **Step 4 - Runnable ingest.**
  `python -m app.ingest.pinnodds_soccer [--days-ahead 14] [--dry-run]`
  (14 since Step 5; see its Findings):
  - Load upcoming games first. With none, make no request and exit 0.
  - Exactly one board request a run, header `x-portal-apikey`, 30 s timeout,
    **never retried**. A `429` is counted as `rate_limited`, writes nothing
    and exits 75 (the NHL odds "stopped" code). Any other failure is reduced
    to a safe category (`http_<code>`, `network_error`, `invalid_json`,
    `invalid_payload`), writes nothing and exits 1. A missing key with games
    to price is an error naming `PINNODDS_API_KEY`, never its value.
  - Parse, match, and for each matched game re-check the start against now,
    then `insert_snapshot(db, "soccer", game_id, PINNODDS, "pinnacle",
    market, game_types=("REG",), event_id=..., books={"pinnacle"})`. One
    commit at the end.
  - Print counts: request made, events per league, matched, written,
    `ineligible_at_write`, and every skip reason (unmapped names listed).
  - Tests with a mock transport: no games means no request; a `429` and a
    `500` each write nothing with the right exit; the key never appears in
    any log line or exception text; a matched game writes one
    `moneyline_3way` row through the writer.
  *Done when:* those tests pass, and with a yes in chat for each run: one
  `--dry-run` (1 request) shows matched games for all five leagues with no
  unmapped top-five name (or each one added to the map and explained), then
  one real run, after `0061` is applied, followed by a read-only count of
  `pinnodds` rows by competition, a check that the three probabilities sum to
  1 on every row, and that `draw_odds` is filled on all of them.

- [x] **Step 5 - Schedule, freshness rule and docs.**
  `.github/workflows/soccer-odds.yml`: every 6 hours (`cron: '35 */6 * * *'`),
  `workflow_dispatch`, `contents: read`, `DATABASE_URL` and
  `PINNODDS_API_KEY` secrets, the `soccer-ingest.yml` setup steps, running
  the ingest. Exit 75 fails the job, as it does in `nhl-odds.yml`, so a
  rate-limited run is visible in Actions. Add `FeedRule("soccer odds", "soccer", _hours(20))` (three
  missed runs) and its `sport_game_odds` query through the existing `_team`
  helper, with the freshness tests extended. The 72-hour active window keeps
  international breaks and the summer quiet. Add the AGENTS.md Ingest line
  and the `docs/commands.md` entry: 1 request a run, the dry run also
  spends 1, 4 a day on the schedule, the 100-a-day limit shared with tennis,
  no retry, the exit codes. Update the local interview guide if present
  (never staged).
  *Done when:* the freshness tests pass, the workflow YAML parses, and
  Verify passes. The `PINNODDS_API_KEY` repository secret is the owner's to
  add, and the workflow registers only after a push; neither is part of
  this item.

## Files / areas

- New: `api/app/core/soccer_names.py`, `api/app/core/pinnodds_soccer.py`,
  `api/app/ingest/pinnodds_soccer.py`,
  `api/app/db/migrations/versions/0061_sport_game_odds_pinnodds.py`,
  `api/tests/test_soccer_names.py`, `api/tests/test_pinnodds_soccer.py`,
  `api/tests/test_pinnodds_soccer_ingest.py`,
  `.github/workflows/soccer-odds.yml`.
- Changed: `api/app/core/odds_providers.py`, `api/app/config.py`,
  `api/app/repositories/soccer.py`, `api/app/core/data_freshness.py`,
  `api/app/repositories/data_freshness.py`, `api/tests/test_data_freshness.py`,
  `AGENTS.md`, `docs/commands.md`.
- **Ownership, for a parallel 23d.** 23c owns the pinnodds ingest, the name
  map, migration `0061`, the `PINNODDS` provider, every soccer write into
  `sport_game_odds`, and the soccer odds freshness rule. It adds one read
  helper, `get_upcoming_games`, to `api/app/repositories/soccer.py`, so 23d
  should put its slate and match-page reads in a file of its own (or
  coordinate before touching `soccer.py`). 23c also edits `AGENTS.md`,
  `docs/commands.md` and the data-freshness files, which 23d may touch too:
  whichever lands second merges those by hand.
- Read for patterns: `api/app/core/nhl_odds.py` (`match_nhl_game`,
  `_parse_market`), `api/app/core/nhl_names.py` (`fold_name`),
  `api/app/ingest/game_odds_io.py` (safe failure categories, counts),
  `api/app/ingest/nhl_odds_io.py` (exit codes), `api/app/core/game_odds.py`
  (`GameMarket`), `api/app/core/odds.py` (`devig_n_way`,
  `decimal_to_american`), migrations `0044` and `0059`,
  `.github/workflows/nhl-odds.yml`, and read-only the tennis probe's
  `api/app/core/pinnodds_tennis.py` on `fix/tennis-odds-coverage-probe`.

## Data / contracts

**pinnodds request** (23a Step 2): `GET
https://pinnodds.com/kit/v1/prematch/fixtures?sport_id=1`, header
`x-portal-apikey`. One response covers every league (about 3 MB, about 5 s).
No remaining-count header; limits show only as `429` with `Retry-After`.
Trial limits: 100 a day, 100 an hour, 20 a minute, shared with tennis.

**`sport_game_odds` row** (one per matched game per run, appended):

| Column | Value |
|---|---|
| `sport` | `soccer` |
| `provider` | `pinnodds` (new in `0061`) |
| `book` | `pinnacle` |
| `market` | `moneyline_3way` |
| `line` | null |
| `first_side`, `second_side` | `home`, `away` (stored home team is ESPN's) |
| `first_odds`, `draw_odds`, `second_odds` | American, from the decimal price |
| `first_market_prob`, `draw_market_prob`, `second_market_prob` | proportional de-vig of `1/decimal`, home, draw, away; sum 1 |
| `raw_json` | `period`, `league_id`, the three decimals, and `event_id` (added by the writer) |
| `fetched_at` | statement time |

The writer stores only for a `scheduled`, unstarted `REG` game, so a
postponed or started match gets no row. `0059`'s check already requires the
draw columns filled exactly for `moneyline_3way` and `line` null.

**Name map**: keys are folded, casefolded, whitespace-collapsed provider
names; values are ESPN team ids as text (`sport_teams.team_code`). Both
providers share one table; a spelling used by two clubs is a test failure.
An unmapped name is counted and logged, never guessed.

**Exit codes**: 0 done (including no games), 1 failed request or database
error, 75 rate-limited.

**Display terms** (23a): per-match prices and derived probabilities only;
no bulk export, raw-odds endpoint or Ask Lineform odds tool. This item adds
no reader at all.

## Testing

Test gate on. Test first for `app/core/soccer_names.py` and
`app/core/pinnodds_soccer.py`. Ingest tests use a mock transport and no
network. The migration, repository SQL and workflow are checked by running
them (offline SQL, the Step 4 runs and read-only counts), not unit tests.
Final gate is Verify: `npm --prefix web run verify && cd api && python -m pytest`.

Baseline at `0e5627ae` (2026-12-02, this worktree, before any change):
passed, with web typecheck, web tests and build (exit 0; the test count was
not captured) and 6,929 API tests. This worktree has no `api/app/.env`, so the API half ran with
CI's dummy `DATABASE_URL=postgresql://localhost/ci` and the main folder's
`api/.venv`.

## Notes for the AI

- **Budget.** The build needs about 3 pinnodds requests (Step 1 board, Step 4
  dry run and real run); each needs a yes in chat. Count every request in
  Findings. Step 2 parses the saved Step 1 body offline, spending nothing.
  Never call pinnodds' closing endpoint, The Odds API, Odds-API.io or
  PrizePicks in this item.
- **Secrets.** `PINNODDS_API_KEY` is read only through `Settings`; for
  scratchpad scripts, from `api/app/.env`. Never print, log or commit it.
  Copy the main folder's `api/app/.env` into this worktree only when a Neon
  step needs it (git-ignored, never staged).
- **Raw bodies stay out of the repo** (terms): no fixture captured from
  pinnodds; tests use hand-built payloads.
- **Neon is shared.** Applying `0061` and every non-dry run each need a
  separate yes; migrations run one command at a time with `-c` and an
  `alembic.ini` outside the repo (AGENTS.md, Deploy).
- **Conflict to expect.** `fix/tennis-odds-coverage-probe` also adds
  `pinnodds_api_key` to `Settings` with a different comment. Whichever lands
  second keeps one field; the name is the same, so nothing else changes.
- **Promotion.** The map covers every stored team; a newly promoted club's
  pinnodds spelling is added when the ingest first logs it as unmapped. That
  is a one-line map change with a test, not a redesign.
- **Invariants.** Every `sport_game_odds` reader filters by sport (23b's
  review checked the `sport_games` readers); confirm no reader lists
  providers in a way the new value changes before Step 3 is shown.
- **Interview guide**: soccer gains live Pinnacle three-way prices,
  stored only; keep soccer "in progress".
- Writing: no em dashes in code comments, docs, Findings or commits.

## Findings

### Step 1 - Spellings and the name map (2026-12-02)

- **Neon, read only** (`SET TRANSACTION READ ONLY`): 138 soccer teams; final
  games joined to their ESPN team ids. The main folder's `api/app/.env` was
  copied into this worktree (git-ignored, never staged).
- **football-data.co.uk**: 30 keyless files (`E0`, `SP1`, `D1`, `I1`, `F1`,
  2021-22 to 2026-27), paced one a second, 9,504 rows, 138 distinct names.
  Each name was matched to the ESPN id whose final-game dates it shared in the
  same league and season (90% or more of its dates). 137 names matched one id
  in every season. `Hoffenheim` tied with Leverkusen in one season (same
  match days) and was set by hand to `7911` (TSG Hoffenheim). The result is
  one-to-one: every one of the 138 stored teams has exactly one
  football-data.co.uk spelling, and no name serves two ids.
- `app/core/soccer_names.py`: 138 ids, each with ESPN's `displayName` and,
  where it differs, the football-data.co.uk name. `pytest
  tests/test_soccer_names.py` failed at collection first (module missing),
  then passed (18).
- **pinnodds: 1 request** (owner's yes, 2026-12-02): `GET
  /kit/v1/prematch/fixtures?sport_id=1`, 200, 3.08 MB, 1,373 events, saved
  to the session scratchpad only. Top-five parent events: 96 (EPL 19, La
  Liga 21, Bundesliga 18, Serie A 20, Ligue 1 18), every one `event_type
  "prematch"` with a draw price. Their 96 team names all resolve after four
  pinnodds spellings were added: `Athletic Bilbao`, `Deportivo La Coruna`,
  `Hamburger SV`, `Mainz 05`. Tests: 22 pass.
- Event fields seen: `event_id`, `league_id`, `league_name`, `parent_id`,
  `event_type`, `home`, `away`, `starts` (UTC `Z`), `start_ts`,
  `live_status_id`, `is_have_odds`, `periods`, `updated_at`.

### Step 2 - Parser and matcher (2026-12-02)

- `app/core/pinnodds_soccer.py`: `parse_board`, `three_way_market`,
  `match_soccer_game`. `pytest tests/test_pinnodds_soccer.py` failed at
  collection first, then passed (24); with the name tests, 46 pass.
- The parser also skips events whose `event_type` is not `prematch`
  (`not_prematch`), so an in-play price is never read as pre-match. Every
  top-five parent on the Step 1 board was `prematch`.
- **Saved Step 1 board, parsed offline** (no pinnodds request): EPL 19,
  La Liga 21, Bundesliga 18, Serie A 20, Ligue 1 18 (23a saw 19 / 22 / 18 /
  20 / 18). Skips: 1,161 other-league events, 116 child events, nothing
  else.
- **Matched read-only against Neon** (2026-27 soccer games): 96 of 96
  matched exactly one stored game, all `scheduled`; no unmapped name,
  reversal or ambiguity. Home, draw and away probabilities summed to 1 on
  every match.

### Step 3 - Provider, migration, setting and repository (2026-12-02)

- `0060` is the head on `origin/master`; `0061` is unclaimed on every local
  and remote branch and in every worktree.
- Offline SQL for `0060:0061` and `0061:0060` (dummy URL, a scratchpad ini)
  printed the provider check dropped and re-created with `'pinnodds'`, and on
  the way down the refusal block, then the narrower check.
- **Applied to Neon** on the owner's yes (2026-12-02), as one upgrade
  command from `0060`. Read-only check afterwards: `alembic_version` is
  `0061`; the provider check lists `pinnodds`; no `pinnodds` row exists yet.
- `PINNODDS` joins `PROVIDERS`; `Settings.pinnodds_api_key` added.
- Readers: every `sport_game_odds` read names its sport and its provider
  (`test_sport_game_odds_provider.py` guards it), so the new value reaches no
  existing reader.
- `soccer.get_upcoming_games`, run read-only against Neon for 7 days: 58
  scheduled games (EPL 19, La Liga 11, Serie A 10, Bundesliga 9, Ligue 1 9).
- API suite: 6,975 passed.

### Step 4 - Ingest (2026-12-02)

- `app/ingest/pinnodds_soccer.py`: `fetch_board`, `select_markets`,
  `load_games`, `store` and `run`; exit 0, 1 or 75. A matched game whose
  kick-off has passed is counted `started`; a second board match for one
  stored game is counted `duplicate_game` and only the first is kept.
- `tests/test_pinnodds_soccer_ingest.py`: 18 pass (mock transport, no
  network): the key travels only as a header; 429, 500, 401 and malformed
  bodies become safe categories with no chained exception; no stored games
  means no request; a dry run requests once and writes nothing; a 429 or 500
  writes nothing and no log line or count holds the key; a missing key is an
  error; `store` passes `soccer`, `pinnodds`, `pinnacle`, `REG`, the event id
  and the one allowed book to the shared writer.
- **Dry run** (owner's yes, 2026-12-02; pinnodds request 2 of the build):
  58 stored games in the next 7 days, 58 matched. Board: EPL 19, La Liga
  21, Bundesliga 18, Serie A 20, Ligue 1 18; the 38 not matched kick off
  beyond the 7-day window (`no_stored_game`); 1,163 other-league and 116
  child events skipped; no unmapped name, reversal or ambiguity. Nothing
  written; exit 0.
- **Real run** (owner's yes, 2026-12-02; pinnodds request 3 of the build):
  58 matched, 58 written, exit 0. Read-only check afterwards:

  | League | Rows | Games | Prob sum off 1 | Draw missing | Wrong shape | Mean draw prob |
  |---|---|---|---|---|---|---|
  | `eng.1` | 19 | 19 | 0 | 0 | 0 | 0.242 |
  | `esp.1` | 11 | 11 | 0 | 0 | 0 | 0.226 |
  | `fra.1` | 9 | 9 | 0 | 0 | 0 | 0.219 |
  | `ger.1` | 9 | 9 | 0 | 0 | 0 | 0.207 |
  | `ita.1` | 10 | 10 | 0 | 0 | 0 | 0.217 |

  "Wrong shape" counts a row with a line, another market or another book.
  Sample row: American -231 / +476 / +524 from decimal 1.432 / 5.76 /
  6.24, probabilities 0.677 / 0.168 / 0.155, `raw_json` holding only the
  period, league id, three decimals and event id.
- pinnodds requests for the whole build: 3 of the day's 100.

### Step 5 - Schedule, freshness rule and docs (2026-12-02)

- **Deviation from the spec: the default window is 14 days, not 7.** With
  7, writes stop for up to 6 days in an international break (no game in the
  window), while the freshness check still counts soccer as active for 72
  hours after the last match, so the 20-hour rule would fail on a healthy
  feed every break. The Step 1 board priced matches about 12 days out, so 14
  days keeps writing whenever Pinnacle has posted the next round. A test
  pins the default. The Step 4 runs used 7 days (58 matches); a 14-day run
  stores about 96. Still within `get_upcoming_games`' 1 to 14 days.
- `.github/workflows/soccer-odds.yml`: `35 */6 * * *`, `workflow_dispatch`,
  `contents: read`, `DATABASE_URL` and `PINNODDS_API_KEY` secrets; YAML
  parses. Exit 75 fails the job, as in `nhl-odds.yml`.
- `FeedRule("soccer odds", "soccer", _hours(20))` and its
  `sport_game_odds` query; freshness, ingest and provider-guard tests: 39
  pass.
- `AGENTS.md` Ingest line and `docs/commands.md` entry (quota, no retry,
  exit codes, matching, window, terms); the freshness entry now counts 22
  feeds.
- Interview guide (local, untracked, main folder) updated: soccer now has
  stored Pinnacle prices, still in progress.
- **Final Verify** (2026-12-02): web typecheck, 131 test files (1,971
  tests) and build; 6,995 API tests passed.
- **Owner actions, not part of this item:** add the `PINNODDS_API_KEY`
  repository secret; the workflow registers only after a push.

## Open questions

None blocks Step 1. Each has a default the spec follows unless the owner
says otherwise.

1. **Closing prices for 23e.** pinnodds' `/kit/v1/closing` has `close` and
   `close_fair` per match from 2026-11-18, and is "not an odds archive", so
   its retention is unknown. Storing it needs its own table or a writer
   variant, because `insert_snapshot` refuses started games. Default: not in
   23c; the last pre-kick-off snapshot (at most 6 hours old) stands in, and a
   closing capture becomes its own sub-item before 23e if wanted.
2. **Totals.** The build-plan line keeps a total only "if 23a keeps one";
   23a recorded totals (quarter lines included) but no item uses them.
   Default: three-way only. A clean 2.5-goal total could be added later as a
   two-way `total` row.
3. **Schedule.** Every 6 hours spends 4 requests a day but leaves the last
   pre-kick-off price up to 6 hours old. A tighter schedule (for example
   hourly 10:00 to 20:00 UTC on match days) costs about 11 to 13 a day.
   Default: every 6 hours, per 23a.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":25434,"specSha256":"864b7ee5e1c33dff92a1f90abae164332984114c84a4749dd6d4432062a71d2d","branch":"refs/heads/feature/soccer-three-way-odds","head":"83a88311cce06d98b7d63474bd8dc3ca9326a57a","baseRef":"refs/heads/master","baseCommit":"0e5627ae5cc23e839dbf6c0674b2f8cd70d85a7d","sourceTree":"3de7cf9727d5c751877ccb70edfed57cb8d98a20","landing":"local-merge","absentOptional":[]} -->

## Findings

### 23c/F-98 [P3] closed - The real-run store gate in `espn_soccer.run()` has no test

**File:** api/app/ingest/espn_soccer.py:260-261; api/tests/test_espn_soccer.py:212-226
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's safety rule for 23b is that a real run with any failed league writes nothing, because a missing league could hold week 1. That rule is the single line `if not dry_run and not result.failed: await store_season(...)`. The tests cover `fetch_season` recording a failed league and `format_summary` printing "stored nothing", and they cover `run()` input refusals, but no test drives `run()` itself past the fetch, so inverting or dropping that condition (or storing on a dry run) would still pass the suite. The behavior was exercised by the Step 4 and Step 5 runs, not by a unit test.
**Suggested fix:** Add two tests that monkeypatch `store_season` and `fetch_season` (or pass a mock transport) and assert `run(..., dry_run=False)` stores only when `failed` is empty, and that `dry_run=True` never stores. No current requirement is lost.
**Resolution:** Fixed 2026-12-02 by /fix (`fix/soccer-run-store-gate-tests-and-command-order`): three tests in `api/tests/test_espn_soccer.py` drive `run()` with `fetch_season` and `store_season` monkeypatched (no network, no database): a real run with no failed league stores the season once, a real run with a failed league stores nothing, and a dry run never stores, with or without a failure. Mutation run: inverting the gate (`if dry_run or not result.failed`) failed 2 tests, dropping the dry-run check failed 1, dropping the failure check failed 1; the unmodified code passes all 29 tests in the file. No product change. Awaiting re-review. Closed 2026-12-02 by /audit independent (scope: current, target `83a88311`; lenses: all): re-read `espn_soccer.run()` (the store gate at lines 260-261) and the three `_run_with` tests in `api/tests/test_espn_soccer.py`; they drive `run()` past the fetch with both outcomes and both modes, and the repair added no new defect.

### 23c/F-99 [P3] closed - The soccer command entries split the NHL group in `AGENTS.md` and `docs/commands.md`

**File:** AGENTS.md:168; docs/commands.md:201
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** Both Ingest lists are grouped by sport. The new soccer line sits between `NHL schedule + box scores` and `NHL props`, so the NHL commands are no longer contiguous and a reader scanning for NHL or soccer commands can miss one. Documentation only; no behavior is affected.
**Suggested fix:** Move the soccer entry after the last NHL command in both files (in `AGENTS.md`, after the NHL projection backtest entry; in `docs/commands.md`, after the last NHL entry). No current requirement is lost.
**Resolution:** Fixed 2026-12-02 by /fix (`fix/soccer-run-store-gate-tests-and-command-order`): the soccer entry moved unchanged to after the last NHL entry in both files (`AGENTS.md` after the NHL projection backtest, `docs/commands.md` after the NHL opposing-goalie arms), just before the data freshness check; the removed and added lines are identical (3 in `AGENTS.md`, 16 in `docs/commands.md`). Awaiting re-review. Closed 2026-12-02 by /audit independent (scope: current, target `83a88311`; lenses: all): in both files the NHL entries are contiguous and the two soccer entries (23b, then 23c) sit after the last NHL entry, before the data freshness check; no new defect.

## Independent review

**Status:** passed
**Target commit:** 83a88311cce06d98b7d63474bd8dc3ca9326a57a
**Base commit:** 0e5627ae5cc23e839dbf6c0674b2f8cd70d85a7d
**Base ref:** master
**Spec hash:** 864b7ee5e1c33dff92a1f90abae164332984114c84a4749dd6d4432062a71d2d
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-02T19:49:31Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-02T19:53:02Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

## Commands

- `git rev-parse HEAD`, `git merge-base master HEAD`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD, merge base and spec hash match the request; only `review.md` differed)
- `npm --prefix web run verify` (tsc -b, vitest run, vite build): pass
- `DATABASE_URL=postgresql://localhost/ci python -m pytest -q` from `api/` (main folder venv): pass, 6,995 passed

## Evidence

- Reviewed the full `0e5627ae..83a88311` delta: 17 files (core name map and board parser, migration `0061`, ingest, repository read, freshness rule, settings, workflow, tests, `AGENTS.md`, `docs/commands.md`, spec).
- Invariants: `get_upcoming_games` filters `g.sport` and both `sport_teams` joins to `soccer`; the shared writer filters `g.sport = :sport`, `REG`, `scheduled` and unstarted; no new `sport_game_odds` reader (the freshness query follows the existing `_team` pattern for every sport); `app/core` additions do no I/O; SQL stays in repositories; `test_sport_game_odds_provider.py` passes.
- Secrets: key read only through `Settings`, sent only as a header; failures reduced to safe categories with `from None`; httpx loggers capped by `configure_ingest_logging`; tests assert the key is absent from URL, logs and counts; workflow uses repository secrets and `contents: read`.
- Migration `0061` drops and re-creates the provider check with `pinnodds`; downgrade refuses while `pinnodds` rows exist.
- One board request per run, no retry, no request when no game is stored; matching O(board matches x games) on about 100 x 100 rows.
- Re-examined F-98 (`espn_soccer.run()` store-gate tests) and F-99 (command ordering) and closed both.

## Findings

- F-100 [P3] open: a missing `PINNODDS_API_KEY` exits 2 via argparse, outside the documented 0 / 1 / 75 exit codes.
- F-101 [P3] unverified: the 20-hour soccer odds freshness rule may fire early in an international break.
- F-98 [P3] and F-99 [P3] closed on re-review.

## Remaining risk

- The workflow is not exercised until a push registers it and the owner adds the `PINNODDS_API_KEY` secret; the real pinnodds board, Neon writes and the applied migration were not re-checked here (no network or database access by design).
- Freshness behavior across an international break is unobserved (F-101).
- No lint command is configured.
