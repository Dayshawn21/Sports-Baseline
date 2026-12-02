# Fix: Soccer run store gate tests and command order

**Type:** Fix
**Status:** verified - both steps done; Verify passed 2026-12-02 (1,971 web, 6,929 API tests)
**Branch:** `fix/soccer-run-store-gate-tests-and-command-order`
**Fixes:** F-98, F-99

## The problem

Two P3 findings from 23b's independent review (`blueprint/context/findings.md`):

- **F-98.** `espn_soccer.run()` writes only when the run is real and no league
  failed (`if not dry_run and not result.failed: await store_season(...)`).
  That is 23b's safety rule: a missing league could hold week 1, so a partial
  season must never be stored. No test drives `run()` past the fetch, so
  dropping or inverting the condition, or storing on a dry run, would still
  pass the suite.
- **F-99.** The soccer ingest line sits between `NHL schedule + box scores`
  and `NHL props` in `AGENTS.md` and `docs/commands.md`, splitting the NHL
  group in both sport-grouped lists.

## The fix

- **F-98:** tests only, no product change. In `api/tests/test_espn_soccer.py`,
  drive `run()` with `fetch_season` and `store_season` monkeypatched (no
  network, no database) and assert: a real run with no failed league stores
  the fetched games once; a real run with a failed league stores nothing; a
  dry run never stores, with or without a failure.
- **F-99:** move the soccer entry, unchanged, to after the last NHL command
  in each file (`AGENTS.md`: after the NHL projection backtest entry;
  `docs/commands.md`: after the last NHL entry).

Must not break: the ingest's behavior, the other Ingest entries' text and
order.

## Build steps

- [x] **Step 1 - Store-gate tests (F-98).** Add the tests above; show that
  they fail when the gate is inverted, then pass on the real code. *Done
  when:* the new tests pass and the mutation run failed them; F-98 marked
  `fixed` with a Resolution.
- [x] **Step 2 - Command order (F-99).** Move the two entries. *Done when:*
  in both files every NHL line is contiguous and the soccer entry follows
  them, with `git diff` showing a pure move; F-99 marked `fixed`.

## Verify

`npm --prefix web run verify && cd api && python -m pytest` (the API half with
CI's dummy `DATABASE_URL`, since this worktree has no `api/app/.env`).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":2226,"specSha256":"b5492335db8c341ef74dd26eba4b43e30ff4b6d6c421d508e4a408c10ea83d1a","branch":"refs/heads/fix/soccer-run-store-gate-tests-and-command-order","head":"a1e8b0f01848a5c6984139c54ec967d1e9891e73","baseRef":"refs/heads/master","baseCommit":"a1e8b0f01848a5c6984139c54ec967d1e9891e73","sourceTree":"f7274e0ea141ac0428ad3e9578db40e6a000f618","landing":"local-merge","absentOptional":[]} -->
