# Fix: Odds-API.io daily request limit

**Type:** Fix
**Status:** verified
**Branch:** `fix/odds-api-io-daily-request-limit`

## The problem

The 23a soccer spec records that from 2027-01-05 the Odds-API.io free plan is
100 requests a **day**, shared by tennis, NFL and NHL. The quota rule was built
for 100 an **hour**.

**The date is not confirmed.** 23a cites no source. On 2026-12-21 the provider's
docs still said existing free keys get 100 an hour and 500 a day. Owner: look
for a notice by email or in the provider dashboard. This fix is safe either way.

What a daily window changes:

- **The balance check still works.** `remaining_requests` accepts 0 to 100, so a
  daily balance reads correctly, assuming the provider reports it in the same
  `x-ratelimit-remaining` header.
- **The reserve is too small.** NFL and NHL stop at 20 requests left, meant to
  protect tennis until the next hour. Under a daily window it must last until
  the daily reset, and one busy tennis run can use 11.
- **Tennis is hurt first.** Its odds count as stale after 6 hours
  (`STALE_ODDS_HOURS`). The freshness check allows NFL odds 20 hours and NHL
  odds 28 hours.
- **Comments and docs say "hourly"** in the places listed in step 2.

### Expected use

Requests per run come from Actions logs: recent NFL and NHL runs, and 21 tennis
runs from 2026-10-21 to 2026-11-08 (0 to 10 odds batches, about 3.3 on average,
plus one `/events` call).

| Job | Requests a run | Scheduled runs a day | Most runs seen a day, Dec 14-21 |
|---|---|---|---|
| NFL | 3-4 | 8 | 4 |
| NHL | 3 | 8 | 5 |
| Tennis | about 4, up to 11 | 6 | 4 |

- At the most runs seen, with every tennis run at its busiest: about 75 a day.
- With every scheduled run and typical tennis: about 74 to 82 a day.
- With every scheduled run and every tennis run at its busiest: about 122 a day.

GitHub skips many scheduled runs, so 100 a day should normally be enough. The
reserve covers the days when it is not.

## The fix

- Raise the NFL and NHL reserve from 20 to 40, as one shared constant in
  `api/app/core/odds_api_io_quota.py`. 40 covers three of the busiest tennis runs
  seen (33 requests).
- Make the quota names and wording independent of the window length.
- Write down how to tell which window applies, and what to do if 100 a day
  proves too tight.

**No effect while the limit is hourly:** recent NFL and NHL runs ended with 93 to
97 requests left, far above 40.

**Accepted tradeoff:** on a busy day under a daily limit, late NFL and NHL runs
stop early. NHL then exits 75, so its job shows as failed; NFL logs
`stopped_at_floor` and passes. Every run still spends its one `/events` request,
because that call is what reads the balance.

**Must not change:**

- The tennis floor (5), and the rule that an unknown balance, or one above 100,
  stops further requests.
- The `--min-requests-remaining` flag and the exit codes.
- `DEFAULT_MIN_REQUESTS_REMAINING` in `nfl_odds.py`, which guards The Odds API.
- Cron schedules, bookmakers, stored rows and staleness thresholds.

**Out of scope:** a paid plan, a stored request ledger, and any live provider
call. Dry runs spend quota too.

## Build steps

- [x] **Step 1 - Raise the shared reserve.** Test first: with 40 left after
  `/events`, the NFL and NHL default runs send no `/odds/multi` request; with 41
  left they send one. Show the 40 case failing on the current code. Then add the
  shared constant, use it as the default in `nfl_odds_io.py` and `nhl_odds_io.py`,
  and rename `HOURLY_ALLOWANCE` to `REQUEST_ALLOWANCE` with its tests.
  *Done when:* the new tests fail before the change and pass after it, the
  existing quota, NFL, NHL and tennis inventory tests pass, and no
  `HOURLY_ALLOWANCE` reference remains.
- [x] **Step 2 - Correct the wording and add the January check.** Replace
  "hourly" where it describes this quota in `odds_api_io_quota.py`,
  `game_odds_io.py`, `nfl_odds_io.py`, `nhl_odds_io.py`, `odds_api.py`, the
  comments in `nfl-odds-io.yml` and `nhl-odds.yml`, `docs/commands.md`,
  `docs/nhl-odds.md` and `docs/tennis-actions.md`. Add to `docs/commands.md`:
  - **Which window applies:** tennis runs log `limit` and `reset` after
    `/events`. A reset more than an hour away means a daily window.
  - **If 100 a day is too tight** (repeated floor stops or `http_429`): move NFL
    and NHL to every 6 hours. That caps them at about 28 a day and leaves 72 for
    tennis, enough for six runs of 11. It also means fewer line-movement
    snapshots, so it needs its own yes.

  *Done when:* a search finds no text calling this quota hourly outside
  `blueprint/history/` and dated evidence, and the workflow diffs change comments
  only.

## Verify

- `npm --prefix web run verify && cd api && python -m pytest`, API venv active.
- No provider request and no database write is needed.
- **Before 5 January:** merge and push, each with its own yes. The scheduled jobs
  run from `master`.
- **On or after 5 January:** read `limit` and `reset` in the first tennis odds
  log that found upcoming matches, then check that day's NFL and NHL runs for
  `stopped_at_floor` or `http_429`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":5133,"specSha256":"174dc6a3eb7a1001b12f36be9ce4fdd4df110437804b04c5c76fd7660f8e9cff","branch":"refs/heads/fix/odds-api-io-daily-request-limit","head":"d4433959d0319743545de48bf19646f3bc6c7788","baseRef":"refs/heads/master","baseCommit":"d4433959d0319743545de48bf19646f3bc6c7788","sourceTree":"9a6b6cbc9ed9fb987af29707c805489a31766382","landing":"local-merge","absentOptional":[]} -->

## Try it now

No network and no database. From `api/` with the venv active:

```powershell
python -m pytest -q tests/test_nfl_odds_io_ingest.py tests/test_nhl_odds_io_ingest.py -k "floor or quota"
```

Expect every selected test to pass: with 40 requests left the NFL and NHL runs send no odds request, with 41 left they send one. Do not try the ingests themselves; dry runs spend shared quota.
