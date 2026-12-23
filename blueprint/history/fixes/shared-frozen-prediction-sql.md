# Fix: Share the frozen-prediction SQL

**Type:** Fix
**Status:** verified
**Branch:** `fix/shared-frozen-prediction-sql`
**Fixes:** `F-51`

## The problem

The SQL that picks which frozen prop predictions are graded is written out in
five repositories, plus a sixth copy behind the NHL projection chart. A rule
change has to be made in each one by hand. These rows feed the checks that
decide whether a model is adopted.

Read side by side, the copies are two families, not one:

| | Family A | Family B |
|---|---|---|
| Readers | NBA, NHL, NHL projection chart, NFL v4 | NFL Rec Targets, NFL receptions volume |
| Weeks | any numbered week | 1 to 18 |
| Positions and odds types | all (the chart: standard only) | RB, WR, TE; named odds types |
| Coverage counts a prop as frozen when | any line with the same prop id has a pre-start frozen row (NFL v4: and the same market) | an eligible line with the same prop id, player, game and market has one |

F-51 suggested one builder for all of them. That would need a switch for each
row above, or would change what a model's coverage means, so this fix uses one
builder per family.

## The fix

1. **`app/repositories/frozen_props.py`** (new, strings only, no queries run):
   the frozen CTE and the coverage query for Family A. `sport`, the line filter
   and the prediction filter are required arguments with no defaults, so a
   caller cannot forget a market or model filter.
2. **`app/repositories/nfl_side_model_ranking.py`** (new): the eligible, frozen
   and coverage SQL for Family B. The market, odds-type and prediction-identity
   filters and the stat columns are required arguments.
3. Each reader keeps its public function, box-score joins, settlement and row
   mapping, and passes its own filters.

**Must not change**

- Any returned row, order or count, for any sport.
- NFL v4 still reads partial-game lines and marks them `unsettleable_segment`,
  while its coverage leaves them out.
- NFL v4 still drops the volume model's rows before picking the newest, and its
  coverage still requires the same market (39c).
- Model versions, bound parameters, and the public function names.

**Left alone:** `get_finished_weeks`. It is a few lines per sport, and NFL's
stricter rule is deliberate (F-52, `nfl-finished-week-rule.md`). F-54's repeated
game-type literals are also a separate fix.

## Build steps

- [x] **Step 1 - Family A.** Add the shared SQL and move NBA, NHL, the NHL chart
  and NFL v4 onto it.
  **Done when:** `tests/postgres/test_frozen_rankings.py` and the existing
  repository tests pass unedited. If a test only pins SQL wording that had to
  move, it is shown for approval rather than quietly changed.
- [x] **Step 2 - Family B.** Add the NFL side-model SQL and move targets and
  volume onto it.
  **Done when:** the same tests pass unedited, and the frozen and coverage SQL
  is written once per family.
- [x] **Step 3 - Prove nothing moved.** Run the old and new readers side by side
  and break the new SQL on purpose.
  **Done when:** old and new return identical results for all six readers on
  season 2026, in one read-only transaction on the shared database, printing row
  counts and match or mismatch only (no win rates or verdicts); and every
  injected fault is caught or shown to be redundant.

## Build notes

- **Approved test edit:** `test_nba_repository.py`'s coverage test pins
  `p.generated_at < g.start_utc`, while the NHL one pins `fg.start_utc`. One
  shared query cannot satisfy both, so the NBA assertion now reads `fg`.
- **NFL v4 week rule:** v4's old frozen query had no `g.week IS NOT NULL`; the
  shared one does. No NFL, NBA or NHL `REG` game in the database has a null week,
  so no row changes today. Such a row would have had no grading period.
- **Old against new:** identical for all five graders and their coverage on season
  2026, and for all 780 NHL players with predictions. It ran as several read-only
  transactions, not one, because the volume coverage query takes about 45
  seconds, old and new alike.
- **Faults:** 127 injected. Six survive, each repeating a filter or order that
  another part of the same query already fixes.

## Verify

- The Verify command in `AGENTS.md`, plus `pytest tests/postgres` with a local
  `TEST_DATABASE_URL`.
- No migration, API, web or model-version change.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":4325,"specSha256":"a31a30c51f78df09e86eb7e9f64105fed0a01670be810ebdc46eaf1d9ad53584","branch":"refs/heads/fix/shared-frozen-prediction-sql","head":"b5e8b40ff2a38c7029d678defa90ef0717674431","baseRef":"refs/heads/master","baseCommit":"8d11613f428bf477038eaf7292d456da86db3342","sourceTree":"ba59ec3e8514a57762d9002e5bcbd66510c1b6d9","landing":"pull-request","absentOptional":[]} -->
