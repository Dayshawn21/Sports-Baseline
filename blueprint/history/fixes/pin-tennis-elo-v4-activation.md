# Fix: Pin tennis ELO v4 activation

**Type:** Fix
**Status:** verified
**Branch:** fix/pin-tennis-elo-v4-activation
**Fixes:** F-96

## The problem

The tennis ELO shadow experiment v4 was activated on 2026-12-02
(`api/app/ingest/data/tennis_elo_experiment.json`, `activated_at`
`2026-12-02T04:19:55.636598+00:00`). Its config hash
(`ExperimentConfig.sha256`, `f75f2833...ed1c`) is what the freeze's continuity
check and every stored pair key on, and its first eligible UTC day is
2026-12-03. Both are derived from `activated_at` and `SPEC_APPROVED_ON`
(`api/app/services/tennis/elo_comparison.py:90-105`).

The committed-pin tests in `api/tests/test_tennis_elo_comparison_ingest.py`
checked only the runtime pins, the identity contract and `RULE_SHA256`. An
accidental edit to `activated_at` or `SPEC_APPROVED_ON` would change the stored
experiment hash with every test still green. v3 had this guard; v4 did not
(F-96, found by the v4 activation's independent review).

## The fix

Add one test beside the existing v4 pins that loads the committed record and
asserts its `sha256` equals the full v4 activation hash and its `eligible_from`
is `date(2026, 12, 3)`. Test-only: no product code, data file, migration or
workflow changes, and the experiment record itself is untouched.

## Build steps

- [x] **1. Pin the v4 activation hash and first eligible day.** Add
  `V4_ACTIVATION_SHA256` and
  `test_committed_v4_activation_hash_and_first_eligible_day_are_unchanged` to
  `api/tests/test_tennis_elo_comparison_ingest.py`.
  **Done when:** the test passes against the committed record, and an edited
  `activated_at` produces a different hash (so the test would fail).

## Verify

- `pytest tests/test_tennis_elo_comparison_ingest.py` from `api/` (with a dummy
  `DATABASE_URL`, since no test connects).
- Recompute `ExperimentConfig.sha256` with `activated_at` moved by one second
  and by one day: both must differ from the pinned hash, and the one-day move
  must shift `eligible_from`.
- The full Verify command from `AGENTS.md`.

## Testing

Evidence gathered on 2026-12-02 while the step was built (commit `a2e11c71`):

- `pytest tests/test_tennis_elo_comparison_ingest.py -q`: 27 passed.
- Moving `activated_at` to `2026-12-02T04:19:56+00:00` gave hash `5b7c4188...`
  (eligible day still 2026-12-03); moving it to `2026-12-03T00:00:01+00:00` gave
  `3992523550c4...` and eligible day 2026-12-04. Both differ from `f75f2833...`.
- Verify (`npm --prefix web run verify` then `python -m pytest` from `api/`):
  exit 0, 6,873 API tests passed.
- `/audit current` (all four lenses) at `a2e11c71`: no new findings; F-96 moved
  to `closed`.
- `/complete` final Verify on `a2e11c71` plus the spec and ledger edits: exit 0,
  6,873 API tests passed.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":2754,"specSha256":"fce5a198341af541b21b273d3bc40bf53b792abafd699937079c491d43e3102c","branch":"refs/heads/fix/pin-tennis-elo-v4-activation","head":"a2e11c71fa18b07827dc1145bab28c44a34c5fcc","baseRef":"refs/heads/master","baseCommit":"fb06bbe3e2ce0b88abcc57683dfd95ca50fa827a","sourceTree":"8f968235cba9665578fb815f4c7a77ad17826e8f","landing":"local-merge","absentOptional":[]} -->

## Findings

### pin-tennis-elo-v4-activation/F-96 [P3] closed - No test pins the committed v4 activation's config hash and first eligible day

**File:** api/app/ingest/data/tennis_elo_experiment.json:12; api/tests/test_tennis_elo_comparison_ingest.py:217-229
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The activation sets `activated_at` to `2026-12-02T04:19:55.636598+00:00`, which the reviewer recomputed to config hash `f75f2833...ed1c` and first eligible UTC day 2026-12-03, matching the spec. The committed-pin tests check only the runtime pins, the identity contract and `RULE_SHA256`; none asserts the committed `ExperimentConfig.sha256` or `eligible_from`. v3 had that guard (`test_committed_v3_hashes_are_unchanged_while_the_identity_contract_is_dormant`, per `blueprint/history/fixes/tennis-elo-identity-amendments.md` Step 3b), so a later accidental edit to `activated_at` or `SPEC_APPROVED_ON` would now change the stored experiment hash with every test still green. Data change only; no behavior is wrong today.
**Suggested fix:** Add one assertion beside `test_committed_v4_pins_the_identity_contract_and_starts_with_no_amendments` that the committed record's `sha256` equals the full v4 activation hash and `eligible_from == date(2026, 12, 3)`. No current requirement is lost.
**Resolution:** 2026-12-02 on `fix/pin-tennis-elo-v4-activation`: added `test_committed_v4_activation_hash_and_first_eligible_day_are_unchanged` in `api/tests/test_tennis_elo_comparison_ingest.py`, pinning `ExperimentConfig.sha256 == f75f2833...ed1c` (full hash in `V4_ACTIVATION_SHA256`) and `eligible_from == date(2026, 12, 3)`. Checked that moving `activated_at` by one second changes the hash, and moving it a day changes both. Awaiting re-review.
Closed 2026-12-02 by /audit (scope: current; lenses: quality, security, performance, tests) at `a2e11c71`: `ExperimentConfig.sha256` digests the pins, `activated_at` and `SPEC_APPROVED_ON` (`app/services/tennis/elo_comparison.py:102-105`), and `eligible_from` derives from the same two (`:90-93`), so the new test fails on an edit to either. It reads only the committed JSON (no DB, no clock), and the full suite passed (6,873). No new defect introduced.
