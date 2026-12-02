# Fix: Key-safe The Odds API failures in NFL prop odds and tennis totals

**Type:** Fix
**Status:** verified
**Branch:** `fix/odds-key-safe-props-totals` (cut from `fix/shared-game-odds`, rebased onto `master` after it landed as `83ddf09b`)

## The problem

The Odds API takes its key as the `apiKey` query parameter, and an
`httpx.HTTPStatusError` message carries the full request URL. The shared game
odds fix (`fix/shared-game-odds`) made every request in the four team-sport
game-odds ingests key-safe through `game_odds_the_odds_api.get`, and left two
ingests as a named follow-up:

| Ingest | Request | What a failure exposes today |
|---|---|---|
| `nfl_prop_odds.py` | free `/events` listing | uncaught `HTTPStatusError`: the traceback prints the URL with the key (GitHub Actions log) |
| `nfl_prop_odds.py` | paid `/events/{id}/odds` | caught, but logged with `%s` of the exception: the log line carries the URL and key |
| `tennis_totals.py` | `/sports`, `/events`, `/odds` | HTTP and network errors already reduced to `HTTP <code>` or the exception class name; a non-JSON body escapes as an uncaught `ValueError` |

## The fix

Both ingests call `game_odds_the_odds_api.get`, which turns every failure into
`FetchFailure` naming only a category (`http_500`, `network_error`,
`invalid_json`), chained `from None`.

- `nfl_prop_odds._get` stays as the NFL path wrapper (keeps the tests' patch
  target) and delegates to the shared `get`. A failed `/events` listing raises
  `FetchFailure`; `_main` logs the category and exits 1, as `nfl_odds` does. A
  failed paid event request is logged by category, counted in `failed`, never
  retried, as before.
- `tennis_totals` drops its own `_get` and `_failure`; a failed `/sports`
  listing still fails the run with a `RuntimeError` naming only the category, a
  failed `/events` listing still skips that key, a failed `/odds` call still
  skips that key.

**Named changes:** failure text reads the shared category (`http_422`) instead
of `HTTP 422`; a non-JSON tennis body is handled like any other failed request
(`invalid_json`) instead of escaping. Two tennis assertions and one NFL fake
(`raise FetchFailure` in place of `httpx.ConnectError`) follow that.

**Must not break:** each CLI's flags and defaults, credit floors
(`--min-credits` 50 NFL props, 150 tennis), `--confirm-spend` gating, request
paths and parameters, no retry of a paid request, exit codes (a failed request
still exits non-zero).

## Build steps

- [x] **Step 1 - Failing key-leak tests.** For each ingest, parametrized over
  its requests: one provider request returns HTTP 500 through an httpx
  `MockTransport`, the run function runs, and a fake key appears in neither
  the captured log text nor any raised exception's formatted traceback.
  *Done when:* the new tests fail before the fix, the failing run recorded.
- [x] **Step 2 - Switch both ingests to the shared `get`.**
  *Done when:* the new tests pass, `test_nfl_prop_odds*.py` and
  `test_tennis_totals*.py` pass.
- [x] **Step 3 - Verify.** `npm --prefix web run verify && cd api && python -m pytest`.

## Verify

- Verify command passes.
- After merge and push: the next scheduled `NFL Prop Odds` and tennis totals
  runs are green; a failed request's log line names only a category.

## Evidence

- **Step 1, before the fix** (`pytest tests/test_nfl_prop_odds_ingest.py
  tests/test_tennis_totals_ingest.py -k never_exposes`): 2 failed, 3 passed.
  - NFL `/events` 500: the uncaught `HTTPStatusError` traceback printed the URL
    with `apiKey=SECRET-KEY-123`.
  - NFL `/events/e1/odds` 500: the warning `event e1 failed without retry:
    Server error '500 ...' for url '...?apiKey=SECRET-KEY-123&...'` carried
    the key.
  - Tennis `/sports`, `/events`, `/odds` 500: already passed. Its `_failure`
    helper reduced HTTP errors to `HTTP <code>` and network errors to the class
    name, so tennis had no key leak; the brief's "both fail before" held for
    NFL only. The tennis tests stay as a regression guard, and tennis still moves
    to the shared `get` so one helper owns the rule (and a non-JSON body no
    longer escapes as an uncaught `ValueError`).
- **Step 2, after the fix:** the five new cases pass; `test_nfl_prop_odds.py`,
  `test_nfl_prop_odds_ingest.py`, `test_tennis_totals.py`,
  `test_tennis_totals_ingest.py` and `test_game_odds_characterization.py`:
  57 passed.
- **Step 3, Verify** (dummy `DATABASE_URL`, as CI): web verify passed
  (typecheck, tests, build); API 6,836 passed.
- **Mutation check on the tennis tests** (asked by the reviewing session):
  on the pre-fix `tennis_totals.py` with only `_failure` changed to
  `return str(exc)`, all three tennis cases failed with the key in the log line
  or the `RuntimeError`. The tests reach every failure path; tennis simply had
  no leak. The owner chose to keep the tennis switch for consistency.
- **Verify after the rebase onto `83ddf09b`** (2026-12-02): web 131 files,
  1,971 tests passed and the build passed; API 6,841 passed.

## Notes

- `nfl_prop_odds.py` imports `settings` without using it in code, but tests
  patch `nfl_prop_odds.settings`; left alone.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":5242,"specSha256":"d0fb98fd38e77c82252818023720544e018863ae9b2935bf8e138052182e0d82","branch":"refs/heads/fix/odds-key-safe-props-totals","head":"abf5777ce7501156b578845b7e18ba0554a84dc4","baseRef":"refs/heads/master","baseCommit":"83ddf09bae646a5cbc6b77a7633ba084dbb477ef","sourceTree":"ae9a26b8583b8ae96ae61d82e0162a30011d7720","landing":"local-merge","absentOptional":[]} -->

## Try it now

- From `api/` (no network, no database): `python -m pytest tests/test_nfl_prop_odds_ingest.py tests/test_tennis_totals_ingest.py -q`.
  Expect every case to pass, including the five `test_a_failed_request_never_exposes_the_key` cases (two NFL, three tennis).
  Wrong: any failure, or `SECRET-KEY-123` in a failure message.
- Not runnable without spending: both CLIs call The Odds API (`nfl_prop_odds` spends only with `--confirm-spend`; `tennis_totals` spends on every run, dry run included). The first scheduled `NFL Prop Odds` and tennis totals runs after push are the live check: green, and no log line contains `apiKey`.
