# Fix: Shared game-odds pipeline before soccer

**Type:** Fix
**Status:** verified
**Branch:** `fix/shared-game-odds`

## The problem

Four ingests write team-sport game odds (moneyline, spread, total) into
`sport_game_odds`, and each rebuilds the same loop: fetch, quota gate, match
provider events to stored games, skip started games, parse, write.

| CLI | Provider | Sport | Lines | Notes |
|---|---|---|---|---|
| `app.ingest.nfl_odds` (`--pinnacle`) | The Odds API | NFL | 131 | Credit gate via free `/sports` call; skips started games |
| `app.ingest.nba_odds` | The Odds API | NBA | 86 | Imports `nfl_odds`'s private helpers (`_odds_params`, `_bookmaker_sets`, ...); **no started-game check** |
| `app.ingest.nfl_odds_io` | Odds-API.io | NFL | 141 | Simple loop; **logs raw `httpx` errors** |
| `app.ingest.nhl_odds_io` | Odds-API.io | NHL | 242 | The hardened one: safe error categories, duplicate and conflicting event checks, response agreement check, write-time eligibility guard, exit 75 at the quota floor |

On top of that:

- **Three near-identical writers:** `insert_game_odds_snapshot` in
  `repositories/nfl.py`, `nba.py` and `nhl.py`. Only NHL's refuses a game that
  is no longer scheduled or has started at write time.
- **Two identical market types:** `NflGameMarket` and `NhlGameMarket` have the
  same nine fields.
- **A key in logs.** Both providers take the key as an `apiKey` query
  parameter, and an `httpx` error message includes the full URL.
  `nfl_odds_io` logs `exc` on a failed batch, and its `/events` call (like
  `nfl_odds` and `nba_odds`) raises a traceback with the URL when the request
  fails. A failing GitHub run can print the key in its log.
- **NBA can store in-play prices.** `get_upcoming_odds_games` keeps games with
  `status = 'scheduled'` from yesterday on, and the status stays `scheduled`
  until the next box-score run, so The Odds API's live prices for a game under
  way can be stored. Readers that filter `fetched_at < start_utc` drop them,
  but the rows should not exist.

Adding soccer (item 23, after item 22's three-way markets) the current way
means a fifth copy. With a shared runner, a new sport is a source module
(league slug, team matcher, parser) plus a workflow.

## The fix

One runner per provider, with a small per-sport source, following the
PrizePicks pattern (`prizepicks_props.run(source)` plus a `PropSource` per
sport, where `prizepicks_nhl.py` is 43 lines).

**Shared pieces**

- `app/core/game_odds.py` (pure): one `GameMarket` dataclass replacing
  `NflGameMarket` and `NhlGameMarket` (same fields; their call sites import the
  new name), and `credit_gate` moved out of `ingest/nfl_odds.py`.
- `app/repositories/sport_game_odds.py`: one `insert_snapshot(db, sport,
  game_id, provider, book, market, *, game_types, event_id=None)` with NHL's
  write-time guard for every sport (scheduled, allowed game type, starts after
  `statement_timestamp()`), returning the id or `None`. The three per-sport
  writers are removed.
- `app/ingest/game_odds_io.py`: the Odds-API.io runner, extracted from
  `nhl_odds_io.py`'s loop as it is (safe `FetchFailure` categories, duplicate
  and conflicting events, response agreement, never retry, stop at the floor).
- `app/ingest/game_odds_the_odds_api.py`: The Odds API runner from
  `nfl_odds.py` (free `/sports` balance check, credit gate, one paid `/odds`
  call, `us` region or Pinnacle alone), with errors reduced to safe categories.
- A `GameOddsSource` protocol in `app/services/game_odds.py`: sport code,
  provider sport and league slugs, allowed books, game types, `load_games`,
  `match`, `parse`. Each sport implements it in
  `app/services/<sport>/odds_source.py`.

**What each CLI becomes:** a thin wrapper like `prizepicks_nhl.py`. Module
names, flags, defaults, exit codes, provider strings and stored columns stay
exactly as they are, so no workflow file changes.

**Deliberate behavior changes (each named in the step that makes it)**

| Change | Who | Why |
|---|---|---|
| Errors logged as categories (`http_429`, `network_error`), never the URL | NFL, NBA | Keeps the key out of Actions logs |
| Started games skipped before the write | NBA (NFL and NHL already) | No in-play prices stored as pre-game |
| Write refused inside the insert unless the game is scheduled, of an allowed type and unstarted (a game with no stored start counts as unstarted, so NFL games without a kickoff time keep getting odds, as before) | NFL, NBA (NHL already) | One writer; a game that starts between fetch and write is never stamped pre-game |
| `fetched_at` set to `statement_timestamp()` | NFL, NBA (NHL already) | Was the column default; each row now carries its own write time, as NHL's always did |
| Duplicate, conflicting and changed events counted and skipped | NFL Odds-API.io | NHL's checks, now shared |
| `event_id` added to `raw_json` | NFL Odds-API.io | NHL already stores it; additive, no reader uses `raw_json` keys |
| Books it did not request are skipped and counted | NFL Odds-API.io | Today it stores any book in the response (Step 1 pinned `bet365` rows from a response that carried one); NHL already skips them |
| Returned counts use NHL's keys (`candidates`, `written`, ...) | NFL Odds-API.io | One runner, one count shape; no workflow reads the counts |
| No `/events` request when no upcoming game is stored | NFL Odds-API.io | It spent one request of the shared hour on every run; NHL already skipped |
| Two pending events for one game: both skipped (`conflicting_game`) | NFL Odds-API.io | Today both are stored, so one game can get two sets of rows from different events |
| A failed odds batch ends the run (earlier batches stay stored) | NFL Odds-API.io | NHL's never-retry rule for the hour shared with tennis; the exit code is unchanged (0) |

Exit codes are not changed: NFL Odds-API.io keeps exit 0 at the quota floor
(the runner returns `stopped_at_floor`; only the NHL wrapper turns it into 75).

**Not in this fix**

- Draws and three-way markets (item 22). `GameMarket` stays two-sided; item 22
  extends it.
- Tennis odds (`odds_api.py`, `tennis_totals.py`): player-based, tied to the
  ELO and props work, different matching.
- NFL player prop odds (`nfl_prop_odds.py`) and NFL anytime-TD prices.
- Any reader, endpoint, snapshot, model or UI change.
- Merging the six odds workflows into one (a later, separate change).
- A build-plan item: this is a refactor ahead of item 22. If the owner wants
  it tracked in the plan instead, it becomes item 22's first sub-item.

**Must not break**

- Every stored column of every row, for the same input, except the four named
  changes above.
- Item 28's CLV rule, which reads only `the_odds_api_us` rows.
- The shared Odds-API.io hourly quota with tennis (`can_request` unchanged,
  never retry) and The Odds API credit floors (NFL 5, NBA 100).
- Each workflow's command line and exit-code handling.

## Build steps

- [x] **Step 1 - Characterization tests (test first, on today's code).**
  For each of the four CLIs, a test that runs `run()` with mocked HTTP
  responses (existing fixtures `odds_api_io_nfl_event.json` and
  `odds_api_io_nhl_event.json`, plus trimmed The Odds API NFL and NBA
  fixtures) and a recording writer, and asserts the rows written (every
  column) and the returned counts. Plus one test per CLI that a failing
  request's log and exception contain no `apiKey` value: it fails today for
  `nfl_odds_io`, `nfl_odds` and `nba_odds`, and is marked expected-fail until
  Steps 3 and 4.
  *Done when:* the row and count tests pass on unchanged code, and the key-leak
  tests are shown failing.

- [x] **Step 2 - Shared market type, credit gate and writer.**
  `app/core/game_odds.py`, `app/repositories/sport_game_odds.py`, the three
  per-sport writers removed, callers moved. Repository tests for the write-time
  guard per sport (scheduled, game type, start in the future), ported from
  `test_nhl_odds_repository.py`.
  *Done when:* Step 1's tests still pass unchanged, except NBA's started-game
  case now writes nothing (the named change).

- [x] **Step 3 - Odds-API.io runner; NHL then NFL onto it.**
  `game_odds_io.py`, the `GameOddsSource` protocol, `NhlOddsSource` and
  `NflOddsSource`; `nhl_odds_io.py` and `nfl_odds_io.py` become wrappers.
  Existing `test_nhl_odds_io_ingest.py` and `test_nfl_odds_io_ingest.py` are
  kept and pointed at the wrappers.
  *Done when:* NHL's characterization output is byte-identical; NFL's differs
  only by the named changes; NFL's key-leak test passes.

- [x] **Step 4 - The Odds API runner; NFL (us and Pinnacle) and NBA onto it.**
  `game_odds_the_odds_api.py`, `NbaOddsSource`; `nfl_odds.py` and
  `nba_odds.py` become wrappers; NBA no longer imports from `nfl_odds`.
  *Done when:* NFL's characterization output is identical for both scopes,
  NBA's differs only by the started-game skip, and both key-leak tests pass.

- [x] **Step 5 - Verify and docs.**
  `npm --prefix web run verify && cd api && python -m pytest`. A short "adding
  a sport's game odds" note in `docs/commands.md` (the source to write and
  which runner to call). `AGENTS.md` commands are unchanged.
  *Done when:* Verify passes.

- [x] **Step 6 - Live dry runs (owner, separate yes).**
  `nhl_odds_io --dry-run` and `nfl_odds_io --dry-run` spend free Odds-API.io
  hourly requests only (shared with tennis; run outside a tennis odds run). The
  Odds API dry runs (`nfl_odds --dry-run`, `nba_odds --dry-run`) spend paid
  credits (about 3 each) and get their own yes, or are skipped and left to the
  first scheduled run after merge.
  *Done when:* each dry run's counts are recorded here beside the last
  scheduled run's counts for the same CLI.

- [x] **Step 7 - Repair the independent review's findings (F-93, F-94).**
  The owner chose (2026-12-02) to keep storing odds for NFL games with no
  stored start time, as both NFL ingests did before this fix (late-season games
  often have no kickoff time yet).
  - F-93 (P1): the Odds-API.io runner compares a game's stored start only when
    it is known, in `select_events` and before each write; the shared writer's
    guard becomes `g.start_utc IS NULL OR g.start_utc > statement_timestamp()`,
    still requiring `status = 'scheduled'`. NBA and NHL are unaffected: their
    loaders never return a game without a start.
  - F-94 (P3): The Odds API runner counts `stored` only when the writer returns
    an id and the rest as `ineligible_at_write` (a dry run still counts every
    candidate as `stored`).
  Tests first: a NULL-start NFL game through `select_events` and a full
  Odds-API.io run (shown raising `TypeError` before the fix), the writer's
  guard text, and a refused The Odds API write counted as ineligible.
  *Done when:* the new tests fail before and pass after, the characterization
  golden record is unchanged, Verify passes, F-93 and F-94 are marked `fixed`,
  and a new approved checkpoint gets a passing fresh independent review.

## Verify

- Verify passes, with Step 1's characterization tests unchanged except where
  the table of named changes says.
- After merge and push: the next scheduled `NHL Odds`, `NFL Odds-IO`, `NBA
  Odds` and `NFL Ingest` runs are green and store rows, and `data_freshness`
  (item 73) shows no stale odds feed.

## Evidence

### Step 1 - characterization tests (2026-12-01)

- `tests/test_game_odds_characterization.py` runs each CLI's `run()` (NFL The
  Odds API `us` and `--pinnacle`, NBA, NFL Odds-API.io, NHL) against a mocked
  provider host and records every stored column, the returned counts and each
  request's scope (path and params without `apiKey`) in
  `tests/fixtures/game_odds_characterization.json` (20.7 KB, no key). New
  fixture `the_odds_api_game_events.json` (synthetic, documented shape);
  Odds-API.io events reuse the existing NFL and NHL fixtures with dates moved.
  Future games are in 2030 and started ones in 2020, so no clock is patched.
- Patched seams only: `httpx.AsyncClient` transport, `SessionLocal` in the
  modules listed in `SESSION_MODULES`, the three repositories' game loaders,
  the odds writers through one `_record_writes` helper, and the keys. Steps 2
  to 4 re-point those two helpers; the golden file only changes for a named
  change.
- The golden record shows: reversed home teams flipped (NFL game 12, NBA 22);
  NFL and NHL skip the 2020 game; **NBA writes the started 2020 game**; **NFL
  Odds-API.io stores `bet365` rows** when the response carries an unrequested
  book (added to the named changes).
- Key-leak tests: NHL passes; NFL The Odds API and NBA fail (key in the
  traceback), NFL Odds-API.io fails (key in its warning log). Shown failing
  with `--runxfail`; marked `xfail(strict=True)` so they must be unmarked
  when Steps 3 and 4 fix them.
- All game-odds tests together: 223 passed, 3 xfailed.

### Step 2 - shared type, credit gate and writer (2026-12-01)

- `app/core/game_odds.py`: `GameMarket` (replaces `NflGameMarket` and
  `NhlGameMarket`, same nine fields) and `credit_gate` (moved from
  `ingest/nfl_odds.py`; `nba_odds` and `tennis_totals` now import it from core).
- `app/repositories/sport_game_odds.py`: `insert_snapshot(db, sport, game_id,
  provider, book, market, *, game_types, event_id=None, books=None)`. NHL's
  insert-select guard with `sport` and `game_types` as parameters; rejects an
  unknown provider, and a book outside `books` when given (NHL passes
  `NHL_ODDS_BOOKS`), before any SQL. The three `insert_game_odds_snapshot`
  functions are removed. Game types per sport match each loader: NFL `REG`,
  NBA `REG`/`PIN`/`PST`, NHL `REG`/`PST`.
- NBA skips a matched game whose stored start has passed (`started` count).
- Tests first: `test_sport_game_odds_repository.py` (10) and
  `test_game_odds_core.py` (2), shown failing with `ModuleNotFoundError`. The
  old writer tests in `test_nhl_odds_repository.py`, `test_nfl_repository.py`,
  `test_nfl_odds.py` and `test_nba_odds.py` are folded into them; ingest tests
  patch `sport_game_odds.insert_snapshot`.
- Characterization: only the write seam in `_record_writes` was re-pointed.
  NFL (both scopes), NFL Odds-API.io and NHL matched the Step 1 golden record
  unchanged (NHL byte-identical). The golden diff is NBA only: game 23's
  started-game row removed, counts `matched 3 -> 2`, `stored 5 -> 4`, new
  `started 1`.
- Full API suite: 6,824 passed, 3 xfailed (the key-leak tests).

### Step 3 - Odds-API.io runner (2026-12-01)

- `app/ingest/game_odds_io.py`: `nhl_odds_io.py`'s loop with the sport
  details moved behind `OddsApiIoSource` (`app/services/game_odds.py`; the
  spec's `GameOddsSource`, named per provider so Step 4 can add The Odds API's).
  A source gives the sport, Odds-API.io sport and league slugs, the requested
  books, the game types, the books the writer accepts, and `load_games`,
  `match`, `team_code`, `parse`. The runner counts `failed_at_events` when
  the discovery call fails. `event_start` moved to `app/core/game_odds.py`.
- `app/services/nhl/odds_source.py` and `app/services/nfl/odds_source.py`
  (NFL's `GAME_TYPES` now lives there; `ingest/nfl_odds.py` imports it).
- `nhl_odds_io.py` (242 to 60 lines) and `nfl_odds_io.py` (141 to 48) are
  wrappers keeping their names, flags, defaults and exit codes. NFL still exits
  1 only when discovery fails (it used to crash with a traceback there) and 0
  on a failed batch or at the floor.
- NHL first: all of `test_nhl_odds_io_ingest.py` passes with only its patch
  targets moved to the runner, and its golden record is byte-identical.
- NFL second: the golden diff was checked to be exactly the named changes:
  identical requests; the 3 unrequested `bet365` rows gone; the 3 kept rows
  equal column for column except `raw_json` gaining `event_id`; NHL-shaped
  counts. `test_nfl_odds_io_ingest.py` was rewritten for the runner
  (`batches` and the old `select_events` are gone) with tests for the
  conflicting-game rule and the exit codes.
- NFL Odds-API.io's key-leak test now passes and is no longer marked.
- Full API suite: 6,829 passed, 2 xfailed (NFL and NBA The Odds API leaks,
  Step 4).

### Step 4 - The Odds API runner (2026-12-01)

- `app/ingest/game_odds_the_odds_api.py`: `nfl_odds.py`'s run behind
  `TheOddsApiSource` (sport, sport key, game types, `load_games`, `match`;
  every sport shares The Odds API market parser). Its client helpers are now
  public (`BASE_URL`, `provider_key`, `remaining_requests`, `odds_params`,
  `bookmaker_sets`, `get`, `free_remaining`, `fetch_odds`), and every failed
  request raises `FetchFailure` with only a category (`http_500`,
  `network_error`, `invalid_json`), chained `from None`.
- Sources: `NflTheOddsApiSource` (beside `NflOddsIoSource`) and
  `app/services/nba/odds_source.py`.
- `nfl_odds.py` (131 to 45 lines) and `nba_odds.py` (91 to 48) are wrappers
  with unchanged flags, defaults and return shapes (NFL still reports
  `skipped` as unmatched plus started). A failed request still exits 1, now
  with the category logged instead of a traceback carrying the URL.
- NBA no longer imports `nfl_odds`' private helpers; `nfl_prop_odds.py` and
  `tennis_totals.py` import the public helpers from the runner (NFL's sport
  key from `NflTheOddsApiSource`).
- Existing tests kept and re-pointed to the runner's seams
  (`test_nfl_odds.py`, `test_nba_odds.py`, one patch target in
  `test_tennis_totals_ingest.py`); the kickoff-after-fetch test drives
  `runner._now` instead of patching `datetime`.
- Characterization: golden record unchanged for NFL (both scopes) and NBA.
  All four key-leak tests pass, so the expected-fail marks are removed.
- Full API suite: 6,831 passed, none expected to fail.

### Step 5 - Verify and docs (2026-12-01)

- `docs/commands.md`: a "Team-sport game odds share two runners" entry at the
  end of the Ingest section (what each runner does, the guarded writer, the
  safe error categories, how to add a sport, and the characterization test).
  `AGENTS.md` is unchanged: no command, flag or default moved.
- Verify, both halves on the final code: web verify passed (typecheck, 1,971
  tests in 131 files, build); API 6,831 passed. The worktree has no `.env`, so
  the API half ran with a dummy `DATABASE_URL`, as CI does.

### Step 6 - live dry runs (2026-12-02, owner chose the free ones only)

Run from the worktree at 00:41 UTC with the main checkout's `.env` copied in
(removed afterwards). Tennis (00:10) and NFL Odds-API.io (00:25) had already
used their slots in that hour, and no GitHub odds run was queued or running.
Both exited 0 and wrote nothing; 5 Odds-API.io requests in total.

| CLI | This dry run (new code) | Last scheduled run (old code) |
|---|---|---|
| `nhl_odds_io --dry-run` | 3 requests, 14 matched, 48 candidates (8 games with both books priced), 1,869 unmatched other-league events, 97 left | Run 46587742973 (12-01 06:05): 3 requests, 12 matched, 54 written, 1,838 unmatched, 94 left |
| `nfl_odds_io --dry-run` | 3 requests, 14 matched, **81 candidates**, 53 unmatched, 94 left | Run 46586856734 (12-01 05:58): 3 requests, 14 matched, **81 stored**, 15 unmatched, 1 not pending |

- NFL: same requests, same games and the same 81 rows. `unmatched` rose
  because other-league events (college games) are now counted instead of
  silently skipped, the named count change.
- NHL: same log line and count keys; the numbers follow the slate.
- The Odds API dry runs (`nfl_odds`, `nba_odds`, about 3 paid credits each)
  were skipped by the owner. The first scheduled `NFL Ingest`, `NFL Prop
  Odds` and `NBA Odds` runs after merge and push are their check: green,
  storing rows, and `data_freshness` shows no stale odds feed.

### Step 7 - repair of the first independent review (2026-12-02)

- The first fresh review (receipt for `5f8a8528`, `changes-requested`) found
  F-93 [P1]: `game_odds_io` compared a NULL NFL `start_utc` with a datetime and
  crashed the whole run (the pre-fix `nfl_odds_io` guarded it), and the new
  writer refused NULL-start games; and F-94 [P3]: The Odds API runner counted
  refused writes as `stored`.
- Owner's decision: keep storing odds for NFL games with no stored start.
- Repair: `_has_started` compares a stored start only when known (selection
  and pre-write); batches sort by stored start, else provider start; the
  writer's guard is `(g.start_utc IS NULL OR g.start_utc > statement_timestamp())`
  with `status = 'scheduled'` still required; The Odds API runner counts a
  refused write as `ineligible_at_write`. Docs and the named-change table say
  a game with no stored start counts as unstarted.
- Tests first, `tests/test_game_odds_runners.py`: 4 of 5 failed before the
  repair (two with the reviewer's `TypeError`, the guard text, the refused-write
  count); the fifth (a past provider start is still skipped) is a guard that
  already held. All pass after. Characterization golden file unchanged.
- Verify: web 1,971 tests and build; API 6,836 passed.
- F-93 and F-94 are `fixed` in the ledger, awaiting the next fresh review.

## Notes

- **Follow-up, out of this fix's scope:** `nfl_prop_odds.py` and
  `tennis_totals.py` still call `raise_for_status()` on The Odds API with the
  key in the URL, so a failed request there can print the key in a traceback.
  They can switch to `game_odds_the_odds_api.get` in a small separate fix.
- `nfl_prop_odds.py` imports `settings` without using it (true before this fix;
  left alone).

- Why NHL is the template: it has every guard the others lack, and moving it
  first proves the runner reproduces it exactly before NFL gains its checks.
- Soccer after this: item 22 makes markets three-way first; then soccer adds a
  `SoccerOddsSource` per league set and calls whichever runner its provider
  needs. Which provider covers the leagues wanted is an item 23 decision.
- Interview guide (if present): the multi-sport passage can mention one odds
  runner per provider with per-sport sources once this is merged, not before.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":22313,"specSha256":"6b755e4c618dfb620b6a102afb42f3803c2869888f8b44bb95ca3b9a8849313f","branch":"refs/heads/fix/shared-game-odds","head":"4cd693d1dfd8224b04482c748eb09e5563ac4ff8","baseRef":"refs/heads/master","baseCommit":"10bd8fb7b960fdecc839879aa9a60aa5242752d5","sourceTree":"0877561c389d55da8258cb5b61eb34b8c1831355","landing":"local-merge","absentOptional":[]} -->

## Findings

### shared-game-odds-pipeline/F-93 [P1] closed - The shared Odds-API.io runner crashes the whole NFL run on a matched game with no stored start time

**File:** api/app/ingest/game_odds_io.py:90; api/app/ingest/game_odds_io.py:149
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `select_events` evaluates `starts[match[0]] <= now` with the stored `start_utc`. NFL games can have a NULL `start_utc`: the column is nullable, `nflverse._schedule_start` returns None when the schedule row has no `gametime`, and `nfl.get_upcoming_games` does not filter on it (NBA's loader requires `start_utc IS NOT NULL`; NHL's filters on it). For a pending, future NFL event matched to such a game the comparison raises `TypeError`, which `run` does not catch (it catches only `FetchFailure`), so `nfl_odds_io` exits with a traceback and commits nothing for any game. Reproduced in-process: `game_odds_io.select_events(NflOddsIoSource(), [pending usa-nfl event KC v BUF], [game with start_utc None], now)` raises `TypeError: '<=' not supported between instances of 'NoneType' and 'datetime.datetime'`. The pre-fix `nfl_odds_io.select_events` guarded with `isinstance(start, datetime)` and stored those games. `_store_event`'s `min(match.provider_start, match.stored_start)` (:149) has the same hazard. Not in the spec's named-change table. Whether any current NFL row has a NULL start was not checked (no database access in review); TBD-time late-season games are the likely case.
**Suggested fix:** In `select_events`, treat a non-datetime stored start explicitly before comparing (for example count it as `no_start` and skip, matching what the shared writer's `g.start_utc > statement_timestamp()` guard would do anyway, or fall back to the provider start), and add a runner test with a NULL-start NFL game. Note for the owner: under the new guarded writer a NULL-start NFL game gets no rows from either provider, where the old NFL writers stored them; skipping with a count makes that visible.
**Resolution:** Owner's decision (2026-12-02): keep storing odds for NFL games with no stored start, as both NFL ingests did before. `game_odds_io.select_events` and the pre-write check now compare a stored start only when it is a datetime (`_has_started`); `SelectedEvent.stored_start` is `datetime | None`; batches sort by stored start, else provider start. The shared writer's guard is `(g.start_utc IS NULL OR g.start_utc > statement_timestamp())`, still requiring `status = 'scheduled'`. Tests written first in `tests/test_game_odds_runners.py` and seen failing with the reported `TypeError`: a NULL-start NFL game through `select_events` and through a full `game_odds_io.run` (now writes 3 rows, no failure), plus the writer's guard text. Characterization golden file unchanged. Verify: web 1,971 tests and build, API 6,836 passed. Awaiting re-review. Re-reviewed 2026-12-02 by a fresh independent subagent at `4cd693d1`: `game_odds_io.py:62-63` `_has_started` compares only a datetime; `select_events` (:95) and the pre-write check (:155) both use it, the batch sort (:201) falls back to the provider start, and `SelectedEvent.stored_start` is `datetime | None`. `sport_game_odds.py` guard is `(g.start_utc IS NULL OR g.start_utc > statement_timestamp())` with `status = 'scheduled'`, `game_type = ANY(:game_types)` and `sport` still required; NBA's loader requires a start and NHL's filters `start_utc > now`, so neither gains NULL-start writes. The The Odds API runner keeps its `isinstance(start, datetime)` check (:128), matching the pre-fix NFL behavior. No other comparison of a possibly-None stored start remains in the delta. The four tests in `tests/test_game_odds_runners.py` assert what is claimed and pass (123 game-odds tests passed in this review). No new defect found. Verdict: holds, closed.

### shared-game-odds-pipeline/F-94 [P3] closed - The Odds API runner counts writes the guarded insert refused as stored

**File:** api/app/ingest/game_odds_the_odds_api.py:135
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `sport_game_odds.insert_snapshot` now returns None when the game is no longer scheduled, of an allowed type or unstarted, but the The Odds API runner ignores the return value and adds 1 to `stored` for every parsed market. A game that starts between the fetch and the write, or an NFL game with a NULL `start_utc` (see F-93), is reported as stored though no row exists, so the `NFL Ingest` and `NBA Odds` logs overstate what was written. The Odds-API.io runner already splits this into `written` and `ineligible_at_write`.
**Suggested fix:** Count `stored` only when `insert_snapshot` returns an id and count the rest as `ineligible_at_write` (dry runs keep counting candidates). The NFL wrapper's returned keys can stay as they are; the characterization golden file changes only if a fixture row is refused.
**Resolution:** `game_odds_the_odds_api.run` counts `stored` only when `insert_snapshot` returns an id and adds the rest to `ineligible_at_write`; a dry run still counts every candidate as `stored`. Test written first and seen failing: `test_a_write_the_guard_refuses_is_not_counted_as_stored` (`tests/test_game_odds_runners.py`). The NFL wrapper's returned keys are unchanged. Awaiting re-review. Re-reviewed 2026-12-02 by a fresh independent subagent at `4cd693d1`: `game_odds_the_odds_api.py:134-139` adds to `stored` only when `insert_snapshot` returns an id, counts None as `ineligible_at_write` and skips the `stored` increment; a dry run never calls the writer and counts every candidate as `stored`. The runner's log line includes the new key; `nfl_odds.run` still returns `matched`, `skipped`, `stored`. `test_a_write_the_guard_refuses_is_not_counted_as_stored` drives a full NBA run with a refusing writer and asserts `stored == 0` and `ineligible_at_write == 3`; it passes. No new defect found. Verdict: holds, closed.

## Independent review

**Status:** passed
**Target commit:** 4cd693d1dfd8224b04482c748eb09e5563ac4ff8
**Base commit:** 10bd8fb7b960fdecc839879aa9a60aa5242752d5
**Base ref:** refs/heads/master
**Spec hash:** 6b755e4c618dfb620b6a102afb42f3803c2869888f8b44bb95ca3b9a8849313f
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-02T02:25:41Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-02T02:29:57Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `10bd8fb7b960fdecc839879aa9a60aa5242752d5..4cd693d1dfd8224b04482c748eb09e5563ac4ff8` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base refs/heads/master HEAD`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain=v1 --untracked-files=all`: pass (HEAD, base and spec hash match the request; only `review.md` differed)
- `npm --prefix web run verify` (typecheck, Vitest, build): pass
- `DATABASE_URL=<dummy> python -m pytest -q -p no:cacheprovider` from `api/`: pass, 6,836 passed
- Focused game-odds tests (`test_game_odds_runners`, `test_game_odds_characterization`, `test_sport_game_odds_repository`, `test_nfl_odds_io_ingest`, `test_nhl_odds_io_ingest`, `test_nfl_odds`, `test_nba_odds`): pass, 123 passed

### Evidence

- Whole delta read (8 commits, 36 files): `core/game_odds.py`, `repositories/sport_game_odds.py`, `services/game_odds.py` and the three `odds_source.py` files, both runners, the four wrappers, the `nfl_prop_odds` and `tennis_totals` import moves, removed per-sport writers, tests, fixtures and `docs/commands.md`.
- Behavior compared against the pre-fix `nfl_odds.py`, `nba_odds.py`, `nfl_odds_io.py` and the removed writers at `10bd8fb7`: every difference found is in the spec's named-change table (started-game skip for NBA, guarded writer with `statement_timestamp()`, NHL-shaped counts and event checks for NFL Odds-API.io, end-on-failed-batch, `event_id` in `raw_json`).
- Writer guard game types match each loader (NFL `REG`, NBA `REG`/`PIN`/`PST`, NHL `REG`/`PST`); `= ANY(:list)` string-array binding has repository precedent (`nfl.py:621`).
- Security: both runners reduce `httpx` failures to categories raised `from None`; wrappers log only the category; `configure_ingest_logging` caps `httpx`/`httpcore` at WARNING; the key-leak test checks logs and the formatted traceback for all four CLIs.
- Workflow command lines (`nba-odds.yml`, `nfl-ingest.yml`, `nfl-odds-io.yml`, `nfl-prop-odds.yml`, `nhl-odds.yml`) use the defaults or flags the wrappers still accept; exit-code handling matches the spec.
- F-93 and F-94 re-examined against the code at the target; both closed with evidence in the ledger.

### Findings

- F-93 [P1] closed: NULL-start NFL games no longer crash the Odds-API.io runner and stay eligible in the writer
- F-94 [P3] closed: The Odds API runner counts refused writes as `ineligible_at_write`
- F-95 [P3] open: `test_game_odds_characterization.py` types its run factories as `Any`

### Remaining risk

- The guarded `INSERT ... SELECT` (including `ANY(:game_types)` and the `start_utc IS NULL` branch) is asserted only as SQL text; no test or dry run in this fix wrote to Postgres, so the first scheduled `NFL Ingest`, `NBA Odds`, `NFL Odds-IO` and `NHL Odds` runs after merge are the first real writes through it.
- The Odds API dry runs (`nfl_odds`, `nba_odds`) were not run (paid credits; this review ran no ingest CLI).
- No lint command is configured.
- Known, out of scope per the spec: `nfl_prop_odds.py` and `tennis_totals.py` still call `raise_for_status()` with the key in the URL; F-56's tennis half (`tennis_totals` importing `odds_api` privates) remains.

## Try it now

- From `api/` (no network, no database): `python -m pytest tests/test_game_odds_characterization.py tests/test_game_odds_runners.py -q`.
  Expect every scenario to match the golden file (every stored column, count and request scope of the four
  game-odds commands), all four key-leak cases to pass, and the NULL-start NFL cases to pass.
- Optional, spends free Odds-API.io hourly requests and writes nothing: `python -m app.ingest.nhl_odds_io --dry-run`.
  Expect exit 0 and one `NHL Odds-API.io ingest:` line with `written` 0. Wrong: a traceback, `failed: 1`, or any
  line containing `apiKey`.
