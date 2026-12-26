# Fix: Candidate tennis ELO skips Challenger-labelled players; close shadow v4, start v5

**Type:** Fix
**Status:** merged 2026-12-26 (#101); migration `0062` applied the same day. Archived with step 6 open: activation waits until 76a is live and needs a separate yes. 76a re-pinned v5 to `logit-v1` for ATP and WTA.
**Branch:** `fix/tennis-elo-v5-challenger-links`

## The problem

`map_players` (`api/app/ingest/tennis_elo.py`) links TennisMyLife players to
local `players` rows. It looks names up under `ATP` or `WTA` only, and drops
any resolved row whose `players.tour` is not the same label. Men whose row is
labelled `CHALLENGER` can therefore never get a candidate rating, although their
Challenger results are already in the replay.

Read-only evidence, 2026-12-25 (no outcomes or losses read):

| `players.tour` | Players | Ever had a candidate rating |
|---|---|---|
| ATP | 1,417 | 1,019 |
| WTA | 1,313 | 639 |
| CHALLENGER | 612 | 0 |

- v4 `ATP_CHALLENGER`: 34 of 75 eligible matches had a candidate (45%). The
  rule needs 90%.
- 39 of the 41 misses include a Challenger-labelled player. The other two are
  James Kent Trotter: his matches sit on local 108300, but the provider name
  "James Trotter" links to a second row, 275.
- `ATP` is exposed too: 279 of 4,652 main-draw ATP matches in 2026 include a
  Challenger-labelled player.
- v4 cannot realistically recover. Misses stay in the denominator, and 300
  available of 341 eligible is 88%.
- An identity amendment cannot fix it: overrides pass the same label check, and
  a linking change is outside the contract.

In-memory replay on the reviewed 2026-10-20 cache with the change below: linked
players 1,594 to 1,984, 0 conflicts, 0 existing links lost, 23 of the 24 affected
players linked (all but Trotter). Coverage would have been about 73 of 75 (97%).

## The fix

**Part A - linking.** In `map_players` only:

- The `ATP` namespace accepts local rows labelled `ATP` or `CHALLENGER`, both in
  the name lookup and in the override target check. `WTA` stays `WTA` only.
- Look a name up under both labels. Two different local rows for one provider
  ID stay a conflict, so the refresh still fails closed.
- Leave `resolve_name` alone: the box-score ingest shares it.

**Part B - Trotter override.** Add
`ATP,T0BW,108300,verified,<evidence>` to `tennis_elo_local_overrides.csv`. Evidence:
108300 carries `livetennis_id` 479 and 49 matches through 2026-12-19; its birth
date 1999-07-29 and country JPN match the provider. Row 275 has 8 matches.

**Part C - close `tennis-elo-source-v4`, open `tennis-elo-source-v5`**

| Pin | v4 | v5 |
|---|---|---|
| Experiment | `tennis-elo-source-v4` | `tennis-elo-source-v5` |
| Identity normalization | `tennis-elo-identities-v4` | `tennis-elo-identities-v5` (new linking and overrides) |
| Identity contract | contract v1 | unchanged |
| Rating method and `SOURCE` | `tennismylife-elo-v1` | unchanged |
| Coefficients, gates, incumbent versions | as pinned | re-pinned from the runtime, expected unchanged |
| Rule | 41b table plus `identity` | identical except `experiment` |
| `SPEC_APPROVED_ON` | 2026-11-29 | the date the owner approves this spec |
| Activation | 2026-12-02T04:19:55Z | `null` until a separately reviewed timestamp |

The 300-match, 14-day, 90% coverage, margin and standard-error floors do not
move. v4 closes as stopped, no verdict. Its rows are never scored or pooled.
All three groups restart together, because one config hash covers them. Counts
given up: Challenger 34 matches, ATP 8, WTA 0.

**Must not break**

- Stored v1, v3 and v4 rows: no updates, deletes, scoring or viewed outcomes.
- Production ELO (`player_elo`), the ensemble, picks and served predictions.
- `players.tour` values, the box-score ingest, and registry rules.
- Stored rosters' original downloads.

## Release order

**Land after `fix/split-tennis-players`** (another session, awaiting review).
It re-points name spellings and plans a merge of the duplicate rows, and one of
them is overridden here. `ATP D0LJ` (Diego Dedura) targets local 138604, but that
branch keeps the spelling held by local 419. Once the rows merge, the pinned
target is stale, and correcting a base override closes the experiment again.
The same merge could also block v4's refresh. The Burillo, Bulgaru and
Rakotomanga Rajaonah overrides already target the row whose spelling it keeps.

**Never merge Step 1 without Step 3.** v4's pins do not hash the linking code, so
on `master` alone it would change v4's roster mid-experiment with every pin
still passing. That is the silent change the pre-registration forbids.

## Build steps

- [x] **Step 1 - Linking (Part A).** Failing tests first, in
  `tests/test_tennis_elo_ingest.py`: a Challenger-labelled man links from the
  `ATP` namespace; an override may target him; a WTA provider never links to a
  Challenger row; one name held by an ATP row and a different Challenger row is
  a conflict; existing ATP and WTA links are unchanged.
  *Done when:* the new tests fail before the change and pass after it.

- [x] **Step 2 - Overrides (Part B), after the row merge.** Add Trotter and
  recheck every override target against the merged `players` rows: it exists,
  and it holds the `livetennis_id` and the upcoming matches.
  *Done when:* the registry tests pass, and a fresh local dry run
  (`python -m app.ingest.tennis_elo`, needs a yes for the download) shows 0
  ambiguous and 0 conflicts, with the linked count recorded here.

- [x] **Step 3 - Pin v5.** `EXPERIMENT`, `IDENTITY_VERSION`, `SPEC_APPROVED_ON`;
  migration `0062` (the check admits v1 to v5; downgrade refuses with v5 rows)
  with `tests/test_migration_0062.py`; `tennis_elo_experiment.json` rewritten from
  `runtime_pins` with `activated_at: null`; the data README's linking rule and
  experiment history; tests that hardcode v4. Take the next free migration
  number if `0062` is used by then.
  *Done when:* pytest passes, including the committed-pins guard.

- [x] **Step 4 - Verify and measure.** Run Verify, then a read-only count of how
  many past v4-eligible matches would have had both ratings under the new links.
  *Done when:* Verify passes and Challenger is at least 90%. If it is lower,
  stop and explain the rest before activating.

- [ ] **Step 5 - Apply the migration (owner, shared Neon, separate yes).**
  *Done when:* the check admits v5 and stored row counts are unchanged.

- [ ] **Step 6 - Activate v5 (owner, separate yes).** Record a reviewed
  `activated_at` and pin its hash and first eligible day in a test, as F-96
  required. Push outside 11:00 to 13:30 UTC, because the cache key changes.
  *Done when:* the next scheduled refresh and freeze are green under v5.

## Out of scope

- Correcting `players.tour` labels. Other queries read them.
- The box-score ingest uses the same `ATP`-only name lookup, so it probably
  misses these players too. Not measured; it needs its own fix.
- Scoring anything, and 41c.

## For the owner to decide

1. **Restart all three groups?** Recommended. v5 cannot leave ATP and WTA on v4.
2. **Wait for the row merge?** Recommended, even if v5 then starts after the
   January ATP events begin.

Pace for planning: v4 saw 75 eligible Challenger matches over about two weeks
in December, so 300 takes roughly two months at that rate, less in season.

## Verify

- The `Verify` command from `AGENTS.md`.
- After activation: `Daily Candidate Tennis ELO` reports 0 conflicts, and
  `python -m app.backtest.tennis_elo --count` shows Challenger coverage at 90%
  or better in its first two weeks.

## Evidence

### Step 1 (2026-12-25)

- Three new tests failed on the old code. A WTA guard already passed, and a
  fifth test covers an exact name winning over an alias.
- Old and new code on the reviewed 2026-10-20 cache with current `players`
  rows: 1,594 to 1,984 linked, 0 conflicts, 0 existing links changed or lost.
- Verify's parts all passed: web verify, `ruff check`, and pytest with 7,531
  passed and 424 skipped (`tests/postgres` skips without a database).

### Step 2 (2026-12-26)

- The player row merge landed first (#99, Neon 05:06 UTC). It kept local 138604
  for Diego Dedura, so every existing override target is still valid.
- A fresh download first blocked the refresh on two split players that only the
  wider linking reaches. `master`'s code has 0 conflicts on the same files, so v4
  is not affected. Two overrides beyond the approved Trotter one resolve them
  under the registry's existing rule:
  - `ATP B0GI` Binda to 465 (`livetennis_id` 656, 19 of 22 matches). Its local
    birth date is 34 days off the provider's, recorded, not corrected.
  - `ATP B0V0` Belozertsev to 64337 (`livetennis_id` 934, 9 of 10 matches, exact
    birth date).
- Dry run after that: 2,063 linked against 1,657 on `master`, 0 ambiguous, 0
  conflicts, 0 inserted. The download went to a scratch cache.
- A new spelling fork among these players can block a later day. After
  activation, the fix is an `override` amendment, not a new experiment.

### Step 3 (2026-12-26)

- Pins that moved from v4: `experiment_version` and `identity_sha256`
  (`d02a8b17...5675`) only. `RULE_SHA256` is `e6cb11c1...73cd`.
- `SPEC_APPROVED_ON` is 2026-12-26 (UTC day of the owner's approval), so the fixed
  clock in the comparison tests moved 30 days, as it did for v4.

### Step 4 (2026-12-26)

- v4's eligible matches replayed on the new links, no outcomes read: Challenger 75
  of 75 (34 under v4), ATP 8 of 8. This counts a player as rated if the source
  has an earlier result by tournament date, so live coverage may be lower.
- Verify's parts pass: web verify with 2,163 tests, `ruff check`, and pytest in
  parallel parts with 7,688 passed and 432 skipped (`tests/postgres` needs a
  database).
