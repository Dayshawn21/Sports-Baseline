# Match length in the tennis simulation: correction plan

**Status:** closed without a correction. Candidate C, one log-odds value of 0.80, was chosen on 2022 and
**failed the one-time 2021 test** on 2026-12-31. Nothing is adopted, steps 4 and 5 are not built,
`props-v5` does not start, and nothing served changes.

## The problem

Step 4 of the tiebreak fix (`blueprint/history/fixes/tennis-sim-tiebreaks.md`) put real hold rates into the match simulation.
Breaks came out right, but ATP matches ran 0.89 games short and WTA matches 0.72 games long. The hold
solver hides that by raising ATP holds and lowering WTA holds until the book total fits, which spoils
breaks and tiebreaks. For WTA it runs out of room: 81% of solves stop at the 0.55 floor.

## What 2022 shows

A scratch run compared the simulation with 3,865 best-of-3 ATP and WTA matches from 2022, using the exact
tiebreak, Pinnacle's opening price and that season's real hold rate for the tour and surface. It is
exploration, not a verdict.

**The error follows the hold rate, not the tour.** Bias is model minus actual with today's set effect,
0.14. The last column is the tested set effect (0.10, 0.14, 0.18 or 0.22) with the smallest games bias:

| Tour and surface | Matches | Real hold | Games bias | Standard error | Best tested effect |
|---|---:|---:|---:|---:|---:|
| WTA clay | 500 | 0.623 | +0.99 | 0.25 | 0.22 |
| WTA hard | 1,192 | 0.664 | +0.59 | 0.17 | 0.18 |
| WTA grass | 269 | 0.695 | +0.21 | 0.33 | 0.14 |
| ATP clay | 558 | 0.753 | -0.12 | 0.24 | 0.14 |
| ATP hard | 1,176 | 0.801 | -0.01 | 0.18 | 0.14 |
| ATP grass | 170 | 0.844 | -1.15 | 0.47 | 0.10 |

- **The 2026 ATP miss fits this.** Those 300 matches were all on hard courts in September and October, with
  a real hold rate of 0.836, close to 2022's grass. Box scores for both players agree, and TennisMyLife
  gives 0.831 for the same months, so the high rate is real.
- **This corrects step 4's reading.** It said no one shared change could fix both tours. One might, if the
  set effect shrinks as holds rise.
- **WTA sets, games and tiebreaks improve together** as the effect grows from 0.14 to about 0.18. That
  points to the effect itself, not to three separate faults.

## Likely cause

The set effect moves both players' holds by a fixed amount for a whole match, the same amount at every
hold level. A 7-point move matters far more at 0.84 than at 0.62, where a hold is near a coin flip and
there is no ceiling nearby. It was also fitted only at holds of 0.75 and 0.82, against one deciding-set
curve shared by both tours, so WTA holds were never covered.

In log odds, the same shift shrinks by itself as holds rise. One log-odds value near 0.87 would act like
0.20 at a hold of 0.64, 0.14 at 0.80 and 0.12 at 0.84. That is arithmetic from the table, not a fit.

## Candidates

All use the exact tiebreak. No candidate is added after the first fit is seen.

| Name | Set effect | Fitted values |
|---|---|---:|
| A | 0.14 in probability, as today | 0 |
| B | one probability value per tour | 2 |
| C | one log-odds value for both tours | 1 |
| D | one log-odds value per tour | 2 |

## The rule, fixed before any fit

**Matches:** Valuebetennis (CC BY 4.0), ATP and WTA Main tour, Masters and Grand Slam main draws,
best-of-3, completed, with a readable score and both opening prices. The 2021 French Open and Wimbledon
are left out for WTA, because their final sets were not decided by a tiebreak at 6-6.

**Inputs:** the opening price with the margin removed for the win chance, and the season's real hold rate
for that tour and surface from the stored TennisMyLife files for the average hold. No book total is used:
these files have none.

**Fit on 2022** (3,865 matches). Minimize the log loss of the match's total games, which rewards getting
both the set count and the set lengths right. Compare candidates by five-fold cross-validation with whole
tournaments kept together. Choose the lowest loss, but take C if it is within one standard error of the
best, because it has the fewest values.

**Test once on 2021** (at most 4,108 matches before the two Slams are removed). Only counts and hold rates
have been read from 2021 here, never its match lengths. The chosen candidate passes if all three hold:

1. **Amended 2026-12-31, see D5.** Across both tours its total-games log loss is not worse than A's by more
   than two paired standard errors, grouped by tournament, and its games bias is smaller than A's. That
   bias is the plain average of the two tours' absolute biases, so opposite errors cannot cancel.
2. In neither tour is it worse than A by more than two paired standard errors.
3. In each tour, bias stays within 0.25 for games, 0.05 for sets and 0.05 for tiebreaks, or within two
   standard errors of zero where that is wider.

If it fails, nothing is adopted and no other candidate is tried on 2021. A crash after results are read
also ends the test.

**Never read:** match lengths from 2023 to 2025, or any PrizePicks line result.

## Build steps

Each ends with its own review.

1. **Done 2026-12-31. Make the scale an option, tests first.** Add the log-odds shift to the chain, solver and simulation,
   off by default. *Done when* the frozen `props-v3` and `props-v4` tests are unchanged, a log-odds shift
   mirrors for swapped players, and simulation and chain agree within 4 Monte Carlo standard errors at
   holds from 0.60 to 0.86.
2. **Done 2026-12-31. Fit on 2022.** Add the read-only fit command with counts, cross-validation and the selection rule.
   *Done when* the table and the chosen candidate are recorded and committed.
3. **Run 2026-12-31: FAIL. Test on 2021, once.** Needs its own yes in chat. The report file is reserved before any 2021 score is
   used, as the WTA check does. *Done when* pass or fail is recorded.
4. **Check the solver on prices.** Rerun only the hold solve on the 523 matches' prices, without results,
   and report clamped shares beside 18% (ATP) and 82% (WTA). Also try best-of-5 prices, where step 2 found
   that the solver can miss an answer. **Stop for the owner if more than 20% of either tour still clamps.**
5. **Store `props-v5` as a shadow** with both the exact tiebreak and the new set effect. This is step 5 of
   the tiebreak fix, moved here with its done-when. One last `--level` run may add warning flags but never
   clear one. Landing it is the first production write and needs its own yes.

`props-v3`, which users see, and `props-v4`, which keeps accruing, must not change at any step.

## What this cannot show

- **That props get better.** It fixes match length. Whether v5 picks better overs and unders is for the
  existing forward check, on lines collected after v5 starts.
- **Best-of-5.** The fit is best-of-3. Best-of-5 will use the same value, with its 2022 bias reported but
  not judged.
- **Fresh 2026 proof.** Fewer than 120 ATP and WTA matches with a book total were played between the end of
  the 523-match sample and the off-season, so real confirmation starts in 2027.
- **How hold rates vary by player.** The test gives every match on a surface the same average hold.

`app/core/tennis_sets.py` also feeds set picks outside the simulation. It assumes the deciding-set rate
does not depend on hold level. This plan does not change it.

## Decisions, accepted 2026-12-31

| | Question | Answer |
|---|---|---|
| D1 | Close the tiebreak fix now, and move its step 5 here? | **Yes.** Its code is off by default, so landing it changes nothing users see, and this work then gets its own branch. |
| D2 | Spend 2021 as the one-time test? | **Yes.** It is the only unread season outside the 2023 to 2025 holdout. |
| D3 | Start `props-v5` with both fixes together? | **Yes.** Starting twice would mean two versions and two samples. |
| D4 | If 2021 fails, start v5 with the tiebreak fix alone? | **No.** Step 3 showed that alone makes ATP worse. Stop and decide then. |
| D5 | Amend condition 1 of the 2021 test after the 2022 fit? | **Yes.** Looser, and chosen after seeing 2022 but before any 2021 match length was read. |

## Step 2 result: the 2022 fit

`python -m app.backtest.tennis_match_length --fit`, 3,865 matches. Settled before the run: folds are a
CRC32 of the tournament name, "one standard error" is the paired difference grouped by tournament, and A
scoring best would have meant no correction.

| Candidate | ATP value | WTA value | Cross-validated loss | Against A | Standard error |
|---|---:|---:|---:|---:|---:|
| A, today | 0.14 | 0.14 | 3.0349 | | |
| B, probability per tour | 0.13 | 0.17 | 3.0339 | -0.0009 | 0.0012 |
| **C, log odds shared** | **0.80** | **0.80** | **3.0322** | **-0.0027** | **0.0013** |
| D, log odds per tour | 0.80 | 0.80 | 3.0338 | -0.0010 | 0.0014 |

**C is chosen.** It scored best outright, and D, free to pick two values, picked 0.80 for both tours.

Bias, model minus actual. These are the matches C was fitted on, so expect 2021 to look somewhat worse:

| Matches | n | Games, A | Games, C | Standard error | Sets, A | Sets, C | Tiebreaks, A | Tiebreaks, C |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ATP | 1,904 | -0.15 | +0.07 | 0.12 | -0.001 | +0.016 | -0.036 | -0.028 |
| ATP clay | 558 | -0.13 | -0.20 | 0.25 | -0.005 | -0.006 | +0.005 | -0.002 |
| ATP hard | 1,176 | -0.02 | +0.27 | 0.13 | +0.011 | +0.032 | -0.046 | -0.034 |
| ATP grass | 170 | -1.12 | -0.41 | 0.31 | -0.070 | -0.019 | -0.107 | -0.073 |
| WTA | 1,961 | +0.63 | +0.16 | 0.13 | +0.043 | +0.017 | +0.019 | +0.000 |
| WTA clay | 500 | +0.98 | +0.42 | 0.19 | +0.054 | +0.021 | +0.067 | +0.045 |
| WTA hard | 1,192 | +0.58 | +0.12 | 0.18 | +0.041 | +0.016 | -0.001 | -0.019 |
| WTA grass | 269 | +0.19 | -0.15 | 0.35 | +0.031 | +0.013 | +0.015 | +0.000 |

- **It is not better everywhere.** ATP hard moves from -0.02 to +0.27 games, and WTA clay still runs 0.42
  long.
- **Best-of-5 is unclear** (a scratch comparison of averages with all 2022 Slam results, not judged). Games
  bias from A to C: hard -0.83 to -0.23, clay +0.94 to +0.88, grass -0.03 to +1.01, with standard errors of
  0.6 to 0.9.

## D5: why condition 1 was amended

The original condition 1 read: "Its total-games log loss beats A's across both tours by more than two
paired standard errors, grouped by tournament." C's gain on 2022 was 2.05 standard errors, and 2021 has
about as many matches. If the real gain is the size seen in 2022, that condition passes only about half
the time, so the test could reject a correction that works. This should have been checked before the rule
was set.

The amended condition asks for no clear loss of accuracy and a smaller match-length bias, which is what the
correction is for. Conditions 2 and 3 are unchanged, and condition 3 still sets the absolute limits. **This
is a looser test, chosen after seeing 2022.** It was committed before any 2021 match length was read, and a
pass should be reported with that said.

## Step 3: how the test was built

`python -m app.backtest.tennis_match_length_check`. At most 4,355 priced 2021 matches remain after the two
WTA Slams are removed, before unfinished scores are dropped. That count includes unfinished matches, which
the 4,108 above did not.

- **Rehearsal on 2022:** the same steps give back step 2's numbers and pass. C was fitted there, so this
  shows the code works, not that the correction does.
- **How often the amended rule passes**, 300 simulated seasons the size of 2022 each, with matches drawn
  independently: 94% if C is exactly right, 2% if today's setting is exactly right. Resampling 2022's real
  tournaments, where C is a little off, gives 67%. Condition 3, the absolute bias limits, causes most of
  those failures.
- **Dropped scores are not hiding long matches.** 686 of 4,551 priced 2022 matches were left out, mostly
  because the stored score stops a game or more early. Against the complete 2022 results from TennisMyLife,
  the kept matches average 0.07 (ATP) and 0.04 (WTA) fewer games.

## Step 3 result: FAIL

Run once on 3,879 matches (ATP 1,854, WTA 2,025). The saved report is
`api/data/tennis-match-length/score.txt`.

| Condition | Result | Evidence |
|---|---|---|
| 1. No clear accuracy loss, smaller games bias | Pass | Loss C minus A -0.0029 (se 0.0016). Average games bias 0.209 for C, 0.473 for A. |
| 2. Neither tour clearly worse | Pass | ATP +0.0010 (se 0.0013), WTA -0.0066 (se 0.0027) |
| 3. Bias within its limits | **Fail** | **WTA games +0.374, limit 0.290.** The other five were within their limits. |

- **The verdict stands.** C roughly halved the average games bias and was clearly more accurate for WTA, but
  WTA matches still came out too long by more than the plan allowed. No limit is changed and no other
  candidate is tried on 2021, which is now spent.
- **It was the amended, looser rule that failed.** The original condition 1 would have failed too: a gain of
  0.0029 is less than two standard errors.
- **What it suggests, not proves:** the set effect is part of the WTA error and something else remains. A
  new idea needs its own pre-registration and matches from 2027 on. 2023 to 2025 match lengths stay unread.
- **By D4, `props-v5` does not start with the tiebreak fix alone.** `props-v3` and `props-v4` carry on. The
  exact tiebreak and log-odds options stay in the code, off by default.
- **Hardened after the run, which was not repeated.** A review found that the odds file was read a second
  time after its hash was checked, and that rows were parsed before their season was checked. Neither
  affected this result: the file was last modified in October 2026 and still matches the registered hash,
  and both season files hold only their own season's dates. The code now scores the exact bytes it verified
  and drops other seasons on their date alone.
