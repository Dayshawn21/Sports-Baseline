# Fix: Tennis sim tiebreaks

**Type:** Fix
**Status:** closed 2026-12-31 after step 4. The exact tiebreak is available but off by default. Step 5 moved to
`docs/tennis-match-length-plan.md` (owner's decision D1).
**Branch:** fix/tennis-sim-tiebreaks

Step 2 of the combined tennis plan (2026-12-31). It corrects tiebreaks in the
48c match simulation, finds out why its solved hold rates look wrong, and only
then stores a new shadow version, `props-v5`. Nothing shown to users changes.

## The problem

**Tiebreaks are wrong in two ways.**

- `_play_set` in `api/app/core/tennis_match_sim.py` awards the tiebreak as one
  game and adds nothing to `points_won` or `points_lost`. Aces and double
  faults are drawn from those points, so none can land in a tiebreak.
- The tiebreak winner is drawn with `hold_a / (hold_a + hold_b)`. That is not
  a tiebreak probability. With holds of 0.88 and 0.74 it gives 54%; playing the
  points out gives 63%. `_final_scores` in `api/app/core/tennis_first_set.py`
  uses the same shortcut, so the hold solver shares the error.

**Solved holds look wrong, and that is probably the larger error.** 48c
recorded ATP holds solving to 0.92 to 0.99 against a typical 0.80, and WTA
holds to 0.52 to 0.80. Its level check (523 matches) then found WTA with too
many games (+0.63) and breaks (+0.84), and ATP with too few breaks (-0.31) and
too many tiebreaks (+0.10). The cause is not known.

**The tiebreak fix will not improve every average.** It adds about 0.2 aces per
ATP player-match and 0.07 per WTA one, and aces already run high (+0.16 and
+0.77). A higher ace bias after the fix is expected and is not a reason to
undo it.

## The fix

- Play a 7-point tiebreak exactly, from the same serve-point probabilities as
  regular games, and count its serve points once.
- Use one tiebreak rule in both the solver and the simulation, so a solved
  match still reproduces its win chance and total.
- Make the rule opt-in: `hold-ratio` (the default, today's behavior) or
  `exact`. Only `props-v5` passes `exact`.

**Must not change:**

- `props-v3`, which users see. `prop_projection.py` reads
  `first_set_distribution`, so that function keeps the old shortcut.
- `props-v4`, which keeps accruing. Its draws stay identical for the same seed,
  so the order of random calls under `hold-ratio` cannot move.
- `SET_EFFECT_SD`, the ace and double-fault shapes, the solver limits and
  `LEVEL_THRESHOLDS`. Nothing is tuned here.

**Out of scope:** refitting the set effect (plan step 4), any fresh-match
verdict (step 5), the match page (steps 3 and 6), and 10-point deciding-set
tiebreaks. Slam deciding sets stay modeled as 7-point, a known limitation: the
stored match data does not say which format applies.

## Build steps

- [x] **1. Exact tiebreak, tests first.** Add `api/app/core/tennis_tiebreak.py`:
  a table of how a tiebreak can end (winner, plus each player's serve points
  won and lost) for a given first server, and the win probability it implies.
  Service goes one point, then two each. From 6-6, each pair of points has one
  serve by each player, so the win probability has a closed form. Keep enough
  pairs that the mass folded onto the last one is under 1e-6 at the 0.99 hold
  ceiling; service games' 30 cycles are not enough there.
  Move `serve_point_prob` here so the chain can use it without an import cycle.
  *Done when* tests written first pass for: probabilities summing to 1, equal
  players at 50%, swapped players mirroring, either first server giving the same
  win probability, a 7-0 finish with 3 and 4 serve points, play past 6-6, and
  agreement with a point-by-point count.

- [x] **2. Use it in the chain and the simulation.** Pass the rule through
  `match_distribution`, `mixed_match_distribution`, `solve_holds` and
  `simulate_match`. Before editing, freeze `props-v3` first-set and `props-v4`
  simulation outputs at fixed inputs and seeds as regression tests.
  *Done when:*
  - The frozen v3 and v4 values are unchanged.
  - Under `exact`, a scripted 7-6 set adds its tiebreak points once, adds no
    break, and gives the next set's first serve to the right player.
  - A set without a tiebreak has the same points under both rules.
  - Simulated win, set-count and total-games shares match the exact chain
    within 4 Monte Carlo standard errors, over several hold pairs and both
    match lengths.
  - Solved holds reproduce the win chance and total within the solver tolerance
    unless the solve is clamped.
  - Time per match is under twice today's (about 0.8 s best-of-3).

- [x] **3. Compare both rules on the 523 matches.** Extend
  `python -m app.backtest.tennis_match_sim --level` to run both rules in the
  same run. Rolling stats have moved since October, so 48c's printed numbers are
  not a valid "before". Report bias by stat and tour for each rule, and the
  same split for matches with and without a tiebreak. Also rerun `--sets` under
  `exact` with the current set effect.
  *Done when* both tables are recorded below. If the largest `--sets` gap
  exceeds 48c's accepted 0.025, record it for plan step 4; do not refit.

- [x] **4. Diagnose the holds, read-only.** Add `--holds` to the same command,
  under the rule fixed below.
  *Done when* the table and the finding, including "no single cause", are
  recorded below. **Stop here for the owner's decision.**

- [ ] **5. Moved, not built: store `props-v5` as a shadow.** Only after step 4's decision. Add the
  version beside v3 and v4 in `prop_snapshots.py`, built from the same load of
  inputs and the same seed, with the tiebreak rule in `projection_inputs`.
  Its `sim_level_unverified` list is v4's eight pairs plus any new pair that
  fails step 3. These matches have been read before, so they may add a flag but
  never clear one.
  *Done when* tests show three rows per eligible line, v3 and v4 rows
  unchanged, and the page, picks, grading and adoption defaults still on
  `props-v3`; a `--dry-run` prints all three counts and the added run time; and
  `docs/commands.md` describes v5.

## Hold diagnosis rule

Fixed before the run. It uses the same 523 matches as step 3, for diagnosis
only, and reads no 2023 to 2025 holdout or PrizePicks line outcome.

**Played hold rate:** 1 minus breaks over service games, by tour, from matches
where both players have a joined box score. A tiebreak is not a service game.

**Report by tour:** mean solved hold, mean played hold, share clamped, and bias
in total games, sets, breaks and tiebreaks.

Each variant starts from `exact` and changes one thing:

| Variant | Change | Question |
|---|---|---|
| Base | none | How far are solved holds from played ones? |
| Even price | treat the total line as 50/50 | Does the over price distort the target? |
| No set effect | effect sd 0 | Does the set effect push holds away? |
| Unclamped | leave out clamped matches | Do solver limits drive the average? |
| Played level | set the tour's average hold to the played rate; solve only the win chance | With correct holds, does the simulation produce the right match length? |

**Reading it:**

- A variant from the middle three is the **cause** for a tour if it closes at
  least half the gap between solved and played holds, and leaves the
  total-games bias no further from zero than Base.
- **Played level** says where to look otherwise. If total games then land within
  0.25 of played, the book-total target is the problem. If not, the simulated
  match structure is.
- If solved and played holds already agree within 0.02, the holds are not the
  problem for that tour.
- Two causes, or none, is a valid finding. Do not add variants after seeing the
  table.

**Owner's decision after step 4:** store `props-v5` with the tiebreak fix alone,
or first spec a hold correction so v5 starts with both. A correction is its own
spec, not an extra step here. Recommendation: fix a clear cause first, because
each change after v5 starts needs a new version and a new sample.

## Verify

- Targeted: `pytest tests/test_tennis_tiebreak.py tests/test_tennis_match_chain.py
  tests/test_tennis_match_sim.py tests/test_tennis_hold_solver.py
  tests/test_prop_sim.py tests/test_tennis_first_set.py`
- The full Verify command in `AGENTS.md`.
- `--level`, `--sets` and `--holds` only read the database. No step spends paid
  quota.
- After merge, the scheduled snapshot jobs start writing `props-v5` rows. That
  is the first production write, so landing step 5 needs its own yes.

## Decision to confirm

**Keep `props-v4` running beside v5?** Recommended: yes. It keeps v4's sample
intact and lets both be compared on the same lines, for about 30 more seconds
per snapshot run. Stopping v4 would be simpler but ends its sample.

## Results

- **Step 1 (2026-12-31):** the exact tiebreak matches a point-by-point count at
  five hold pairs for both first servers. Holds of 0.88 and 0.74 give 63.3%.
  Two 0.99 holds return to level 72.6% of the time after 6-6, so 45 pairs are
  kept. A win probability takes about 45 microseconds and a full table 2.5 ms.
  Nothing uses the new rule yet.
- **Step 2 (2026-12-31):** `tiebreak="exact"` is available in the chain, the
  solver and the simulation; nothing passes it yet. The frozen v3 and v4 values,
  recorded before the edit, are unchanged.
  - **Solver limits are common.** On a grid of made-up prices (even over price,
    not real matches), many solves stop at the 0.55 or 0.95 average-hold limit
    under both rules. The exact rule makes best-of-5 worse: a 0.55 or 0.65
    favorite with a 39.5 or 41.5 line solved under the shortcut and now stops
    at 0.95.
  - **The solver's rising-total assumption fails under `exact`.** With the win
    chance fixed, the over price can fall as the hold level rises: by up to
    0.025 for a 0.68 favorite in best-of-5, and 0.020 at 23.5 in best-of-3. The
    shortcut drops by at most 0.003. The solver can then stop at a limit when an
    answer exists inside the range. It still reports `clamped`, so no solve is
    silently wrong. The solver is unchanged here.
  - **Likely reason:** at high holds the exact tiebreak favors the stronger
    server, and the set effect, fitted under the shortcut, adds to that, so
    matches end in fewer sets. Without the set effect the one case checked
    (0.68, best-of-5, 38.5) rises throughout.
  - **For steps 3 and 4:** report the clamped share under each rule, split by
    format. `props-v5` should not start until this is settled.
  - **Time.** Solve plus simulation took 1.12 to 1.39 times the old time on six
    prices, for example 430 to 498 ms at 0.68 and 22.5. A solve that stops early
    at a limit is quicker, so the fixed 0.1 s for tiebreak tables weighs more:
    one took 278 ms against 130 ms (2.14 times).
- **Step 3 (2026-12-31):** both rules on the same 523 matches (300 ATP, 223 WTA,
  all best-of-3; 23 unfinished left out). Bias is model minus actual:

  | Stat | Tour | Actual | Ratio | Exact | Stop | Exact verdict |
  |---|---|---:|---:|---:|---:|---|
  | total_games | ATP | 24.50 | -0.07 | -0.15 | 0.25 | ok |
  | total_games | WTA | 21.96 | +0.65 | +0.66 | 0.25 | unverified |
  | total_games_won | ATP | 12.25 | -0.03 | -0.07 | 0.25 | ok |
  | total_games_won | WTA | 10.98 | +0.32 | +0.33 | 0.25 | unverified |
  | 1st_set_total_games | ATP | 10.17 | +0.15 | +0.32 | 0.25 | unverified, new |
  | 1st_set_total_games | WTA | 9.39 | +0.04 | +0.06 | 0.25 | ok |
  | 1st_set_total_games_won | ATP | 5.08 | +0.07 | +0.16 | 0.25 | ok |
  | 1st_set_total_games_won | WTA | 4.70 | +0.02 | +0.03 | 0.25 | ok |
  | aces | ATP | 7.60 | +0.26 | +0.60 | 0.50 | unverified, new |
  | aces | WTA | 2.63 | +0.80 | +0.86 | 0.50 | unverified |
  | double_faults | ATP | 1.95 | +0.28 | +0.37 | 0.50 | ok |
  | double_faults | WTA | 3.52 | +0.19 | +0.26 | 0.50 | ok |
  | break_points_won | ATP | 1.97 | -0.29 | -0.48 | 0.25 | unverified |
  | break_points_won | WTA | 3.82 | +0.84 | +0.76 | 0.25 | unverified |
  | total_sets | ATP | 2.42 | -0.06 | -0.10 | 0.05 | unverified |
  | total_sets | WTA | 2.34 | +0.05 | +0.05 | 0.05 | flag stays |
  | total_tie_breaks | ATP | 0.55 | +0.10 | +0.18 | 0.05 | unverified |
  | total_tie_breaks | WTA | 0.26 | +0.01 | +0.02 | 0.05 | ok |
  | fantasy_score | ATP | 12.95 | -0.10 | +0.03 | 1.50 | ok |
  | fantasy_score | WTA | 9.70 | +0.19 | +0.19 | 1.50 | ok |

  - **New flags for v5:** `1st_set_total_games` and `aces`, both ATP. WTA
    `total_sets` moved just under its stop, but a repeat read clears nothing.
  - **Clamped solves:**

    | Tour | Matches | Ratio | Exact | Exact only |
    |---|---:|---:|---:|---:|
    | ATP | 300 | 26 (8.7%) | 53 (17.7%) | 35 |
    | WTA | 223 | 181 (81.2%) | 182 (81.6%) | 1 |

    A one-off read of the same prices shows where. Every clamped WTA solve sits
    at the 0.55 floor: the book expects fewer games than the model can produce
    there. ATP solves at the 0.95 ceiling rise from 3 to 37. The mean solved
    level is 0.859 to 0.876 for ATP and 0.582 to 0.588 for WTA.
  - **Step 2's missed-answer weakness did not show up here.** For every clamped
    solve, 17 hold levels from 0.55 to 0.95 were tried and none bracketed the
    book's over price. It is still untested on real best-of-5 prices, because
    no best-of-5 match is in the sample.
  - **With and without a tiebreak** (grouping by a result, so no verdict; the
    model's mean covers both cases, so large opposite gaps are expected):

    | Stat | Tour | With: ratio | With: exact | Without: ratio | Without: exact |
    |---|---|---:|---:|---:|---:|
    | total_games | ATP | -3.00 | -3.08 | +2.33 | +2.25 |
    | total_games | WTA | -5.05 | -5.02 | +2.29 | +2.30 |
    | total_games_won | ATP | -1.50 | -1.54 | +1.17 | +1.13 |
    | total_games_won | WTA | -2.52 | -2.51 | +1.15 | +1.15 |
    | 1st_set_total_games | ATP | -0.79 | -0.59 | +0.92 | +1.07 |
    | 1st_set_total_games | WTA | -1.62 | -1.59 | +0.52 | +0.54 |
    | 1st_set_total_games_won | ATP | -0.39 | -0.30 | +0.46 | +0.54 |
    | 1st_set_total_games_won | WTA | -0.81 | -0.80 | +0.26 | +0.27 |
    | aces | ATP | -0.96 | -0.58 | +1.25 | +1.56 |
    | aces | WTA | +0.22 | +0.30 | +0.97 | +1.03 |
    | double_faults | ATP | +0.08 | +0.17 | +0.45 | +0.54 |
    | double_faults | WTA | -0.62 | -0.55 | +0.44 | +0.51 |
    | break_points_won | ATP | -0.09 | -0.29 | -0.44 | -0.63 |
    | break_points_won | WTA | +0.39 | +0.32 | +0.97 | +0.89 |
    | total_sets | ATP | -0.13 | -0.18 | +0.00 | -0.04 |
    | total_sets | WTA | -0.13 | -0.13 | +0.10 | +0.10 |
    | total_tie_breaks | ATP | -0.54 | -0.45 | +0.62 | +0.69 |
    | total_tie_breaks | WTA | -0.87 | -0.86 | +0.27 | +0.28 |
    | fantasy_score | ATP | -0.66 | -0.51 | +0.36 | +0.47 |
    | fantasy_score | WTA | +0.42 | +0.42 | +0.12 | +0.12 |

  - **`--sets` under `exact`:** the largest gap is 0.038 (hold level 0.82, win
    chance 0.95), over 48c's accepted 0.025; the shortcut's is 0.023. Recorded
    for plan step 4, not refitted.
- **Step 4 (2026-12-31): no single cause for either tour; the simulated match
  structure is where to look.** Two details were settled before the run:
  `Unclamped` is read against the tour's played rate like every other row, and
  breaks are per player over matches with both box scores. Biases are model
  minus actual, all under `exact`:

  | Variant | Tour | n | Solved | Played | Gap | Clamped | Games | Sets | Breaks | Tiebreaks |
  |---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
  | Base | ATP | 300 | 0.876 | 0.836 | +0.040 | 17.7% | -0.13 | -0.10 | -0.47 | +0.18 |
  | Even price | ATP | 300 | 0.874 | 0.836 | +0.038 | 23.7% | -0.11 | -0.10 | -0.44 | +0.18 |
  | No set effect | ATP | 300 | 0.581 | 0.836 | -0.256 | 79.3% | -0.76 | +0.05 | +2.94 | -0.24 |
  | Unclamped | ATP | 247 | 0.876 | 0.836 | +0.039 | 0.0% | -0.20 | -0.09 | -0.53 | +0.14 |
  | Played level | ATP | 300 | 0.836 | 0.836 | +0.000 | 0.0% | -0.89 | -0.07 | -0.07 | -0.06 |
  | Base | WTA | 223 | 0.588 | 0.651 | -0.063 | 81.6% | +0.66 | +0.05 | +0.77 | +0.02 |
  | Even price | WTA | 223 | 0.603 | 0.651 | -0.047 | 78.9% | +0.73 | +0.04 | +0.60 | +0.04 |
  | No set effect | WTA | 223 | 0.550 | 0.651 | -0.101 | 100.0% | +1.63 | +0.12 | +1.43 | +0.03 |
  | Unclamped | WTA | 41 | 0.758 | 0.651 | +0.107 | 0.0% | +1.10 | +0.05 | -0.62 | +0.12 |
  | Played level | WTA | 223 | 0.651 | 0.651 | -0.000 | 0.0% | +0.72 | +0.05 | +0.09 | +0.03 |

  - **What the solver is compensating for.** At played holds, breaks and
    tiebreaks come out close to right (tiebreaks for ATP are still just past
    their 0.05 stop). Total games do not: 0.89 too few for ATP and 0.72 too many
    for WTA. To reach the book total the solver raises ATP holds and lowers WTA
    holds, which is what spoils breaks and tiebreaks.
  - **The two tours miss in opposite directions,** so one shared change cannot
    fix both. Set counts miss the same way (-0.07 and +0.05), which makes the
    set effect, one value shared by both tours, the first thing to examine. That
    is a lead, not a finding: set counts in samples this size carry a standard
    error of about 0.03, so the WTA miss alone is within noise.
  - **Removing the set effect is not the answer.** Both tours get worse without
    it.
  - **Recommendation:** hold step 5 and spec the structure correction first. Fit
    it on other matches; these 523 have now been read three times.
- **Correction to step 4 (2026-12-31):** the 523 matches are all hard-court, from
  September and October 2026. A 2022 check by surface found that match-length
  bias follows the hold rate, not the tour, so one shared change might fix both
  after all. The correction is specified in `docs/tennis-match-length-plan.md`,
  which takes over step 5.
