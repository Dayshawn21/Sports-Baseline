# Fix: Candidate tennis ELO blocked by two renumbered WTA players (BJK Cup play-offs); close shadow v3, start v4

**Type:** Fix
**Status:** verified - all steps built; v4 activated 2026-12-02; post-push runs pending
**Branch:** `fix/tennis-elo-v4-bjk-aliases`

## The problem

The `Daily Candidate Tennis ELO` job in `tennis-box-scores.yml` has failed on
every scheduled run from 2026-11-21 through 2026-11-29 (first failure run
44932143460, latest 46298051365; last success 44797197688 on 11-20), always in
`Refresh isolated candidate ratings`. The step exits 1 by design:

```
Tracked candidates: 1629; unmapped provider players: 1100; ambiguous provider players: 4; identity conflicts: 2
BLOCKED identity: local 2794 has multiple provider IDs: [('WTA', '221369'), ('WTA', '323018')]
BLOCKED identity: local 65784 has multiple provider IDs: [('WTA', '266644'), ('WTA', '267382')]
BLOCKED, 0 inserted
```

The 11-21 run had the first conflict only; the second joined on a later day.
The registry digest (`7b320922...`) is the same on the last success and every
failure, and no ELO code changed: **the cause is provider data**, not code, the
cache or the environment. A local dry run (`python -m app.ingest.tennis_elo`,
2026-11-29, fresh download) reproduces both conflicts exactly.

TennisMyLife gave two WTA players new IDs on their 2026 Billie Jean King Cup
play-off rows (`2026_wta.csv`, tourney dates 2026-11-20 and 11-21). This is the
third time the provider has renumbered WTA players (see
`blueprint/history/fixes/tennis-elo-wta-identities.md` and
`tennis-elo-wta-revathi.md`).

| Local player | Old ID (canonical) | New ID (alias) | Evidence |
|---|---|---|---|
| 2794 Lisa Zaar (SWE, local birth 2000-06-30) | `221369`: Rabat 2026-05-18 R32 win over Bouzas Maneiro; age 26.0 (one decimal), implied birth 2000-05-18 +/- 18 d | `323018`: BJK Cup play-offs Poland vs Sweden 2026-11-21, win over Kubka; age 26.560, implied birth 2000-04-30 | Exact name, same country, never in the same event, ages consistent within the old ID's rounding |
| 65784 Nauhany Vitoria Leme Da Silva (BRA, local birth 2010-04-18) | `266644`: Sao Paulo 2025-09-08 (R32, R16), BJK Cup play-offs 2025-11-14 (2 RR), Sao Paulo 2026-09-15 (R32, R16); implied birth 2010-03-13/14 | `267382`: BJK Cup play-offs Canada vs Brazil 2026-11-20/21, wins over Andreescu and Mercier; implied birth 2010-03-13 | Exact name, same country, implied birth spread 1 d, never in the same event; local birth date disagrees with provider, recorded not corrected |

Each blocked UTC day has no candidate snapshot and cannot be backfilled. v3's
read-only counts (`python -m app.backtest.tennis_elo --count`, 2026-11-29,
outcomes not inspected):

| Group | Frozen | Mature | Mature days | Candidate available / eligible attempts |
|---|---|---|---|---|
| ATP | 19 | 19 | 10 | 19 / 20 |
| WTA | 10 | 10 | 7 | 10 / 10 |
| ATP_CHALLENGER | 164 | 164 | 15 | 164 / 242 |

## The fix

The documented remedy is the deferred Step 5 of
`blueprint/history/fixes/tennis-elo-identity-amendments.md`, whose
dormant-then-switch timing the owner approved on 2026-11-06: when the next
renumbering forces v3 closed, open v4 with the alias folded into the base and
the identity contract pinned, so later verified aliases go into the
amendments file and no longer restart the experiment.

**Part A - alias rows** in `api/app/ingest/data/tennis_elo_identities.csv`:
`WTA,323018,221369,verified,...` and `WTA,267382,266644,verified,...`. The
older ID is canonical, as in every earlier fix.

**Part B - close `tennis-elo-source-v3`, open `tennis-elo-source-v4`**

| Pin | v3 | v4 |
|---|---|---|
| Experiment | `tennis-elo-source-v3` | `tennis-elo-source-v4` |
| Identity normalization | `tennis-elo-identities-v3` | `tennis-elo-identities-v4` (base with both aliases) |
| Identity contract | none (bytes pin) | `tennis-elo-identity-contract-v1` |
| Coefficients, gates, incumbent versions | as pinned | unchanged; re-pinned from the runtime |
| Rule | 41b table | identical except `experiment` and the new `identity` entry |
| `SPEC_APPROVED_ON` | 2026-11-06 | the date the owner approves this spec |
| Activation | 2026-11-06T19:56:33Z | `null` until a separately reviewed timestamp |

v3 closes as stopped, no verdict. Its rows stay unchanged, are never scored,
and are never pooled with v4.

Not in this fix: the amendments spec's context-only sensitivity line (G1 and G2
excluding pairs touched by an amendment). With an empty amendments file it
excludes nothing, so it can follow before the first amendment; it is listed in
Notes for the owner to decide.

**Must not break**

- Stored v1, v2 and v3 comparison, freeze-cycle and snapshot rows: no updates,
  deletes or rescoring; v3 outcomes and losses not viewed.
- Registry rules in `app/core/tennis_elo.py` (no chains, no duplicates,
  canonical never an alias, one local player per override).
- Production ELO (`player_elo`), the ensemble, served predictions.
- No stored roster's original downloads replaced.

## Build steps

- [x] **Step 1 - Alias rows.** Add the two verified rows with the evidence above.
  *Done when:* the registry loads with 66 aliases and `pytest
  tests/test_tennis_elo_identities.py` passes, including a test that maps the
  four provider IDs through the committed registry to one key each.

- [x] **Step 2 - Pin v4 (code, tests, migration file).**
  `EXPERIMENT`, `IDENTITY_VERSION`, `SPEC_APPROVED_ON`, `RULE["identity"]`;
  migration `0058` after Ask retrieval's `0057_doc_chunks` (constraint admits v1 to v4; downgrade refuses with v4
  rows) with `tests/test_migration_0058.py`; `tennis_elo_experiment.json`
  rewritten from `runtime_pins` with `identity_contract` and
  `activated_at: null`; README experiment history; tests that hardcoded v3.
  *Done when:* pytest passes, including the committed-pins guard.

- [x] **Step 3 - Verify.** `npm --prefix web run verify && cd api && python -m pytest`.

- [x] **Step 4 - Apply migration 0058 (owner, shared Neon, separate yes).**
  *Done when:* the constraint admits v4 and v1 to v3 row counts are unchanged.

- [x] **Step 5 - Activate v4 (post-push run pending) (owner, separate yes).** Record a reviewed
  `activated_at`; push before the next 11:00 UTC candidate refresh (and
  outside 11:00 to 13:30 UTC, since the cache key changes).
  *Done when:* the next scheduled candidate refresh and freeze are green.

## Verify

- Verify command passes.
- After push and activation: `Daily Candidate Tennis ELO` reports
  `identity conflicts: 0` and stores ratings; `Tennis Predictions and Shadow
  Freeze` stays green under the v4 config hash.

## Evidence

- Local dry run after Steps 1 and 2 (2026-11-29): `tennis-elo-identities-v4
  57b899e7...`, 66 aliases, 0 amendments in effect; `Tracked candidates: 1631;
  ambiguous provider players: 0; identity conflicts: 0`; `DRY RUN, 0 inserted`.
- v4 `RULE_SHA256` `99029698...22d9`, pinned by
  `test_committed_v4_pins_the_identity_contract_and_starts_with_no_amendments`.
- Verify passed: web verify (typecheck, tests, build) and API 6,687 passed.
- Merging and pushing with `activated_at: null` unblocks the daily refresh on
  its own; the scheduled freeze skips while v4 is inactive, so migration 0058
  is needed only before activation.

### Step 4 - migration applied (2026-11-30, owner-approved)

- The v4 migration was first numbered `0057`, but `0057_doc_chunks` from
  `feature/ask-retrieval` was already applied to Neon, so alembic reported
  `0057 (head)` while the constraint still admitted only v1 to v3. Renumbered
  to `0058` (`down_revision` `0057`), owner's choice.
- Applied from a combined folder (the Ask branch's migrations plus `0058`):
  single head `0058`; offline SQL was only the constraint swap and the version
  update. Neon moved `0057 -> 0058`.
- `ck_elo_cycle_experiment` now admits v1 to v4. Freeze cycles unchanged: v1 6,
  v3 32. Comparisons 245.
- Until `feature/ask-retrieval` merges, master's chain lacks `0057`, so alembic
  run from master alone cannot resolve Neon's revision.

### Step 5 - activation recorded (2026-12-02, owner-approved)

- Before activating: Steps 1 to 4 were already on `origin/master`
  (`4a6de538`, `6bb01ec6`, `e1ab27ef`), and the 2026-11-30 `Tennis Box
  Scores and Candidate ELO` run on v4 code (`3b28c3dc`) was green in both
  jobs, so the daily refresh is unblocked.
- `activated_at` `2026-12-02T04:19:55.636598+00:00`, recorded from the UTC
  clock on the owner's yes; config hash `f75f2833...ed1c`; first eligible
  UTC day 2026-12-03. README experiment history updated.
- `pytest -k "tennis_elo or elo_comparison or migration_0058"`: 385 passed,
  including the committed-pins runtime guard. Verify: web 1,971 tests and
  build passed; API 6,872 passed.
- Pending after push: the push must land before 2026-12-02 11:00 UTC and
  outside 11:00 to 13:30 UTC. Then the next `Daily Candidate Tennis ELO`
  and `Tennis Predictions and Shadow Freeze` runs must be green under the v4
  config hash.

## Notes

- `SPEC_APPROVED_ON` is set to 2026-11-29 on the branch; change it if the
  owner approves on a later day.
- Pending owner decision: the amendments spec's sensitivity line, before the
  first amendment is appended.
- Interview guide (if present): the 41b passage gains the move from pinning
  registry bytes to pinning an identity contract.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9502,"specSha256":"793fb7071d55be3523c9b709bb2ab18efd1e720bc192403bb055a2cfb1d3c63f","branch":"refs/heads/fix/tennis-elo-v4-bjk-aliases","head":"f4272c2765ee7b5b6e20a732ed19506efde5dca2","baseRef":"refs/heads/master","baseCommit":"2928d38b48c62bb6d70e2be1bd8739d8ecb30962","sourceTree":"51bc068c26d948b12cb51b13fb53a2391e096a78","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** f4272c2765ee7b5b6e20a732ed19506efde5dca2
**Base commit:** 2928d38b48c62bb6d70e2be1bd8739d8ecb30962
**Base ref:** refs/remotes/origin/master
**Spec hash:** 793fb7071d55be3523c9b709bb2ab18efd1e720bc192403bb055a2cfb1d3c63f
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-02T04:26:54Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-02T04:30:22Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

## Handoff

Review the active spec and the complete `2928d38b48c62bb6d70e2be1bd8739d8ecb30962..f4272c2765ee7b5b6e20a732ed19506efde5dca2` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

## Commands

- `git rev-parse HEAD`, `git merge-base refs/remotes/origin/master HEAD`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain -uall`: pass (HEAD, base and spec hash match the request; only `blueprint/context/review.md` differed before this review)
- `npm --prefix web run verify` (tsc -b, vitest run, vite build): pass
- `cd api && DATABASE_URL=postgresql://localhost/ci <api venv python> -m pytest -q -p no:cacheprovider`: pass (6,872 passed)
- `cd api && ... -m pytest -q -p no:cacheprovider -k "tennis_elo or elo_comparison or migration_0058"`: pass (385 passed, including `test_committed_experiment_pins_match_the_runtime_the_scheduled_freeze_checks`)
- Read-only Python recomputation of `ExperimentConfig.from_record(<committed json>)` and `resolve_for_day` for 2026-12-02 and 2026-12-03 (no network, no database): pass

## Evidence

- Delta is three files: `api/app/ingest/data/tennis_elo_experiment.json` (`activated_at` null to `2026-12-02T04:19:55.636598+00:00`), `api/app/ingest/data/README.md` (v4 history row), and the spec (Step 5 checked, evidence section).
- The timestamp is timezone-aware ISO-8601 and parses through both readers: `ExperimentConfig.from_record` (`api/app/services/tennis/elo_comparison.py:67-87`) and `resolve_for_day` (`api/app/ingest/tennis_elo.py:175-181`).
- Recomputed config hash `f75f283334632df0d77d4bddd286a1c4ee0a710cd7b8e35bb5e25d2ee7eeed1c` matches the spec's `f75f2833...ed1c`; `eligible_from` = max(`SPEC_APPROVED_ON` 2026-11-29, 2026-12-02) + 1 day = 2026-12-03, matching the spec and README.
- Only `activated_at` changed in the JSON; the pins (`identity_sha256` 57b899e7..., coefficient, gate, model versions, `identity_contract`) still equal `runtime_pins`, so `check_runtime` passes. The amendments file is absent, so resolution is identical before and after activation.
- `tennis_elo_comparison --scheduled` writes only on or after `eligible_from` (`api/app/ingest/tennis_elo_comparison.py:110,120`), so a 2026-12-02 freeze still skips; comparison rows enforce a full UTC day after activation (`api/app/repositories/tennis_elo_comparison.py:169-175`).
- Both workflow cache keys (`tennis-box-scores.yml:86`, `tennis-predictions.yml:97`) do not hash `tennis_elo_experiment.json`, so this activation commit alone does not change the daily ELO cache key.
- Security: no secrets, auth surface or input trust boundary in the delta. Performance: no runtime work added.
- Matches the activation pattern of `blueprint/history/fixes/tennis-elo-wta-revathi.md` Step 5 (reviewed timestamp, post-push run pending).

## Findings

- F-96 [P3] open: no test pins the committed v4 activation's config hash and first eligible day (v3 had such a guard). Non-blocking.

## Remaining risk

- The Step 5 done-when (next scheduled `Daily Candidate Tennis ELO` and `Tennis Predictions and Shadow Freeze` runs green under config hash `f75f2833...ed1c`) can only be shown after push; not verified here. The spec status `verified` anticipates that pending run, as in the v3 precedent.
- Push timing: the spec asks for the push before 2026-12-02 11:00 UTC and outside 11:00 to 13:30 UTC. This commit does not change either cache key, so a late push loses no candidate day, but the first eligible day stays 2026-12-03 regardless.
- The spec note "change `SPEC_APPROVED_ON` if the owner approves on a later day" is now stale: `SPEC_APPROVED_ON` is part of the activated config hash, so changing it now would change the hash. Not a code defect.
- GitHub Actions runner behavior, Neon state and the live provider download were not exercised (no network or database actions in this review).
