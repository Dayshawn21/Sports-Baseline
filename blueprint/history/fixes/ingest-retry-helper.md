# Fix: Shared 429 retry helper for ingest

**Type:** Fix
**Status:** verified
**Branch:** fix/ingest-retry-helper
**Fixes:** F-58

## The problem

Four ingest scripts hand-roll their own 429 retry loops instead of using tenacity,
which the coding standard asks for (six other ingest files already do). Each has
its own attempt count, Retry-After parsing and backoff:

| File | Attempts | Retry-After | Backoff | Provider rules |
|---|---|---|---|---|
| `app/ingest/livetennis.py:156-200` (`_get`) | 3 | integer seconds only | `2 * attempt` | daily quota stops all calls; 403 tier block and other 4xx are fatal |
| `app/ingest/prizepicks.py:47-125` (`_fetch_leagues`, projections) | 5 | float seconds, clamped 1-120s | `5 * 2^(n-1)`, cap 120s | leagues raise `PrizePicksRateLimited` after the budget |
| `app/ingest/nhl_context.py:36-130` (`EspnContextFetcher`) | 3 | seconds or aware HTTP date | `2^attempt` when no header | run-wide cooldown; long or invalid Retry-After blocks later calls; 90s deadline |
| `app/ingest/player_stats.py:144-165` (`_fetch_one`, sync `requests`) | 3 | ignored | `10 * (attempt + 1)` | 404 and non-200 return `None` |

There are three Retry-After parsers that disagree (HTTP dates are honored only by
NHL; `Retry-After: 0` spins only where PrizePicks guards it).

## The fix

Add `app/ingest/http_retry.py` beside `log_config.py`:

- `retry_after_seconds(header, now)` - one parser for delta-seconds and aware
  HTTP dates, raising on invalid input (moved from `nhl_context`, which keeps a
  re-export or its own import).
- A tenacity wait strategy that uses the response's Retry-After, clamped to a
  caller's min and max, and falls back to the caller's exponential backoff.
- Usable from both `AsyncRetrying` and sync `Retrying`.

Each script keeps its own attempt count, clamps and backoff as constants, and its
provider rules stay as `retry_if_*` / `stop` predicates or plain raises outside
the retried block:

- **livetennis:** daily-quota, `TierBlocked` and `FatalStatus` are never retried;
  a known daily-quota block still short-circuits before any request.
- **prizepicks:** leagues still raise `PrizePicksRateLimited` after the budget;
  `Retry-After: 0` still waits at least 1s.
- **nhl_context:** cooldown and `blocked` state carried across calls stay, as do
  `FetchFailure` category strings and the 90s deadline. Only the loop and
  parser move to the shared helper.
- **player_stats:** stays synchronous; now honors Retry-After.

Must not change: total attempt counts, which statuses are fatal, error types and
messages callers catch, or log text that workflows grep. No new dependency:
tenacity 9.0.0 is already pinned in `requirements-api.txt`.

## Build steps

1. [x] **Helper, test first.** Write `tests/test_http_retry.py` for the parser
   (seconds, HTTP date, naive date, garbage, `0`) and the wait strategy
   (header wins, clamp low and high, fallback backoff), show it failing, then
   add `app/ingest/http_retry.py`.
   *Done when:* the new tests pass.
2. [x] **livetennis and prizepicks.** Replace both loops with the helper.
   *Done when:* `test_livetennis_quota.py`, `test_prizepicks_tennis_rate_limit.py`
   and the other prizepicks tests pass unchanged, plus a test that a
   PrizePicks HTTP-date Retry-After is honored.
3. [x] **nhl_context and player_stats.** Replace both loops with the helper.
   *Done when:* `test_nhl_context_ingest.py` passes unchanged and a new test
   shows `_fetch_one` waits the Retry-After value on 429 and still gives up
   after 3 attempts.

## Deliberate behavior changes

- Every script now reads Retry-After as delta-seconds (including fractions) or an
  aware HTTP date. PrizePicks used to ignore dates; livetennis took integers only.
- PrizePicks' four `retry_after_seconds` tests in `test_prizepicks_nfl.py` now
  exercise `RATE_LIMIT_WAIT`; the old function is gone, and a date header is now
  honored instead of falling back.
- `player_stats` no longer sleeps after its final 429, and caps a provider wait at 60s.
- ESPN NHL treats `Retry-After: 0` like no header (1s, then 2s backoff) instead of
  retrying at once.
- Retry log lines share one format: `<label>: HTTP 429, retrying in 12s (attempt 2/5)`.
  No workflow greps the old text.

## Verify

- Verify command from the repo root: `npm --prefix web run verify && cd api && python -m pytest`.
- `grep -n "for attempt in range" app/ingest/{livetennis,prizepicks,nhl_context,player_stats}.py`
  returns nothing.
- No live provider runs: every check uses mocked transports, so no quota is spent.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":4551,"specSha256":"1b98b7cccf44a0245bc46b6d54f07e6136106653caf8a8865f52319fae0c06c9","branch":"refs/heads/fix/ingest-retry-helper","head":"4758f9f49ff4f84727201b6faef417bc66e00392","baseRef":"refs/heads/master","baseCommit":"4758f9f49ff4f84727201b6faef417bc66e00392","sourceTree":"c79a4a2ca116f174516efa0b5a09bd3b5e04dead","landing":"local-merge","absentOptional":[]} -->

## Findings

### ingest-retry-helper/F-43 [P2] closed - Prop board caches key the default date and the same explicit date separately, so returning to today rebuilds the board

**File:** api/app/services/nba/prop_board_cache.py:41; api/app/services/nhl/prop_board_cache.py:38
**Found:** 2026-11-13 by /audit (scope: NBA and NHL prop pages; lens: performance)
**Why it matters:**
- `_BOARDS.get((requested, today), ...)` keys on the raw request, so `/nba/props` and `/nba/props?date=2026-11-13` are two builds of one body. Measured on production: default warm at 0.18 s while explicit today took 1.14 s (NBA) and 0.52 s (NHL) on first hit.
- The previous/next date links always carry an explicit date, so stepping away and back to today pays a cold build. The web query keys (`['nba', 'prop-board', null]` vs the date) also miss each other, so the client refetches too.
**Suggested fix:** resolve the requested date to the board date first (one `get_game_dates` read, or a short memo of it) and key the cache on the resolved date. Optionally seed the dated web query key from the default response.
**Resolution:** Fixed on `fix/prop-board-cache` (2026-11-13): both board caches key on the resolved date, and the default date is memoized per `today` for 5 minutes. Unit-tested; not yet re-reviewed or measured on production. Re-reviewed 2026-12-07 by /audit (scope: `serial_build_cache.py` and both `prop_board_cache.py`; lens: performance): both caches key `_BOARDS` on `(resolved date, today)` and memoize the default date per `today` in `_DEFAULT_DATES`, so the default and the explicit date share one entry; no new defect. Production 2026-12-07 23:5x UTC, after a cold default request: the explicit date was warm at 0.25 s (NBA) and 0.19 s (NHL), against 1.14 s and 0.52 s when found. Closed.

### ingest-retry-helper/F-44 [P2] closed - Every prop board date is rebuilt on request each 5 minutes, and the first visitor pays 1-2 s

**File:** api/app/services/nba/prop_board_cache.py:19; api/app/services/nhl/prop_board_cache.py:18; api/app/services/serial_build_cache.py:46
**Found:** 2026-11-13 by /audit (scope: NBA and NHL prop pages; lens: performance)
**Why it matters:**
- `SerialBuildCache` drops an entry at its 5-minute TTL and rebuilds inside the request. Uncached dates on production: NBA 0.99 s and 1.95 s TTFB, NHL 1.03 s, against 0.15-0.3 s warm. The NBA build runs eight sequential reads (`prop_board.py:23-36`).
- Builds share one lock, so a cold NBA board also queues any other date's request behind it. This is the most likely source of the "a little slow" loads, since it hits whoever arrives first after each expiry.
**Suggested fix:** serve the stale body while one background rebuild runs (stale-while-revalidate) in `SerialBuildCache`, so only a process's very first request waits. A longer TTL is a cheaper partial fix, since lines ingest on a schedule rather than continuously.
**Resolution:** Fixed on `fix/prop-board-cache` (2026-11-13): `SerialBuildCache` gained an opt-in `max_stale_seconds`. Both board caches serve an expired body for up to 30 minutes while one background rebuild runs on its own session. A process's first build, and any after 30 idle minutes, still runs inline. Unit-tested; not yet re-reviewed or measured on production. Re-reviewed 2026-12-07 by /audit (same scope and lens): an expired value inside the 30-minute window is returned at once and one background task per key rebuilds it on its own `SessionLocal` session; a failed rebuild keeps the stale body and waits out the failure TTL; a cached failure is never served stale; `test_serial_build_cache.py` and both board-cache tests pass (18). No new defect. Not shown on production: the post-expiry timing (2026-12-08 00:02 UTC) was dominated by the client network (Google `generate_204` took 1.45 s), so it neither confirms nor refutes the stale serve. Residual by design: refreshes still share the one build lock with cold builds of other dates, kept for the 512 MB memory limit. Closed.

### ingest-retry-helper/F-106 [P3] closed - From 1 July 2027 every MLS run exits 1, not only a run without `--season`

**File:** api/app/ingest/espn_soccer.py:268; docs/commands.md:292
**Found:** 2026-12-03 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `run` always evaluates `group.current_season(today)` for its upper bound, and `current_mls_season` raises from 1 July 2027. So an explicit backfill or re-run such as `--group mls --season 2025` (dry run included) also exits 1 from that date, not just the default daily run. `docs/commands.md` says "From 1 July 2027 an MLS run without `--season` exits 1", which implies an explicit season still works. The spec only requires the daily step to fail loudly, so the behavior is acceptable; the documentation is what is wrong, and it will be read exactly when someone tries to repair or re-load MLS data in that window.
**Suggested fix:** Either reword the docs line to "every MLS run exits 1 from 1 July 2027", or, if explicit past seasons should keep working, bound an explicit `--season` by `LAST_MLS_SEASON` instead of calling `current_season` when the season is already closed. The docs change loses no current requirement.
**Resolution:** Fixed 2026-12-02 on `fix/mls-july-2027-docs-wording`: `docs/commands.md` now says every MLS run exits 1 from 1 July 2027, an explicit `--season` and a dry run included. Behavior unchanged (the spec only requires the daily step to fail loudly). Closed 2026-12-03 by /audit (scope: docs/commands.md, api/app/ingest/espn_soccer.py, api/app/core/soccer_season.py; lenses: all) at `47be7185`: the docs line now matches the code. `run` checks `season > group.current_season(today)` for every call, and `current_mls_season` raises from 1 July 2027, so `run(2025, dry_run=True, today=2027-07-01, group=MLS)` raises ValueError before any network call and `_main` exits 1. `AGENTS.md` and the `soccer-ingest.yml` comment agree. The repair is docs only and introduced no new defect.

## Try it now

Skipped: no safe direct observation. Every retry path needs a provider to throttle, and a live livetennis, PrizePicks, ESPN or TennisAbstract run spends quota or hits a real site; mocked-transport tests cover each path instead.
