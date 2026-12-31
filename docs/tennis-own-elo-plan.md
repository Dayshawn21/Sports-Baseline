# Plan: serve our own computed ELO

**Status:** approved 2026-12-30 with D1 to D3 as recommended. Scored once on
2026-12-30: **ATP + WTA adopt our ELO; Challenger keeps its current source.** ATP + WTA went live the same day (PR 114).

## Goal

Replace the TennisAbstract ELO in tennis predictions with the ELO the app already
computes from its own match results (`app/ml/elo_history.py`). TennisAbstract has refused
our downloads since 2026-12-04, its policy reportedly rules out scraping, and its last list
is dated 2026-11-30.

## Where the served ELO matters

| Match | Weight of the served ELO today |
|---|---|
| Has odds, ATP or Challenger | Small: a 10-point ELO error moves an even match about 1 point |
| Has odds, WTA | About 4 points for the same error |
| No odds, ATP or WTA | 47% of the win chance; the logistic model is the rest |
| No odds, Challenger | 100% of the win chance |

The no-odds rows are the reason to do this soon.

## What changes

- Both ratings come from `EloIndex`, read as of the match date, for every tour. The formula,
  the 2022 blend coefficients, the reliability gate and the hand-set weights stay the same.
  The blend was fitted on this same formula.
- The surface rating is used when both players have one, else the overall rating, as now.
- A player with no computed rating reads as missing ELO, as now.
- The ensemble gets a new version, `ensemble-v4`.

## Pre-set accuracy check

One candidate, no tuning, scored **once**. This rule is committed before any score is read.

**Matches:** completed 2026 singles, last prediction before the start, both players in a
TennisAbstract list no more than 14 days old, at least 10 earlier results each. TennisAbstract
is therefore judged on fresh ratings, which is harder on us than its real, stale state.
Our ELO is rebuilt using only results before each match date.

Fixed while building step 1, before any score was read:

- Neither side uses a rating or result later than the UTC day of the match's last pre-start
  prediction. About 70% of last predictions were made the day before the match.
- Both sides are rebuilt with today's served code and `logit-v1`, because stored 2026
  predictions span retired models.
- Matches stored twice count once, and retirements are dropped.

| Group | With odds | Without odds |
|---|---|---|
| ATP + WTA (one verdict, as in 26d) | 771 (357 + 414) | 270 |
| Challenger | 987 | 368 |

These are the count run of 2026-12-30, before retirements are dropped. The draft said 770, 270,
971 and 376; the prediction-day cutoff and dropping repeats account for the change.

The rebuilt TennisAbstract ELO equals the stored one in 68% of matches. In about 23% the app
still held the previous week's list, so the check gives TennisAbstract the fresher one. About
2% differ by surface or mixed lists, and 5% are unexplained, nearly half of them from August.

**Gates**, on log loss (lower is better); `d` is ours minus the other, `SE` its standard error:

| Gate | Compares | Matches | Pass when |
|---|---|---|---|
| G1 | Our blend with TennisAbstract's | with odds | `d + 2*SE <= 0.005` |
| G2 | Our blend with the market price | with odds | `d + 2*SE <= 0.005` |
| G3 | Our no-odds forecast with TennisAbstract's | all; odds ignored | ATP + WTA: `d + 2*SE <= 0.02`; Challenger: `d + 2*SE <= 0.03` |

- **Verdict:** each group is adopted only if all three gates pass. Otherwise it stays on
  its current source, and the owner decides what to do about staleness.
- **Extra guard:** if WTA alone has `d > 0.005` on G1, ATP + WTA does not pass.
- **Context only, never decisive:** each tour alone, calibration, and matches we can rate
  but TennisAbstract cannot.

**Limits**

- These matches are not fresh. Their results have been read for the served blend and for the
  logistic model. As far as the archived specs show, no one has compared these two ELO sources
  on them. That, one fixed candidate and one read are why the check is still worth running.
- Expected `2*SE`, estimated from forecasts without reading results: G1 about 0.004 for
  ATP + WTA and 0.003 for Challenger. WTA alone is about 0.007, too few matches for its own
  verdict.
- G3 is the weaker test, especially for Challenger, where `2*SE` is about 0.02. A pass
  rules out a large loss of accuracy, not a small one.
- The logistic model was fitted on 2026 matches. Both sides of G3 use it equally.
- A pass means "not meaningfully worse". It is not evidence of a betting edge.

## Result (scored once, 2026-12-30)

2,273 finished matches; 123 dropped as retired or unresolved. The full output is
`api/data/tennis-own-elo/score.txt` (SHA-256 starts `be1c3e62`). Differences are ours minus the other.

| Group | G1, TennisAbstract with odds | G2, market | G3, TennisAbstract without odds | Verdict |
|---|---|---|---|---|
| ATP + WTA | -0.0016 +/- 0.0019, pass | -0.0013 +/- 0.0017, pass | +0.0054 +/- 0.0033, pass | **adopt** |
| Challenger | -0.0018 +/- 0.0015, pass | +0.0007 +/- 0.0015, pass | +0.0348 +/- 0.0110, **fail** | **keep the current source** |

- The WTA guard held: WTA alone was -0.0040 on G1.
- The Challenger failure is clear: ours was worse by about 3 standard errors. It is final for this
  rule. Serving ours only where Challenger has odds would be a new rule, not a reading of this one.
- The check used TennisAbstract lists at most 14 days old. It says nothing about how the frozen
  2026-11-30 list performs as it ages.
- Step 4 must version ATP and WTA alone, so Challenger's shrinkage check keeps its pinned version.
  D1's restart no longer applies, because Challenger is not moving.

## Before and after (step 4, 2026-12-30)

No match is scheduled in the next five days, so this rebuilds the latest completed matches per
tour since 2026-10-15 with current inputs, without reading a winner. It shows how far
forecasts move, not which is right. "No odds" repeats the same matches with the price removed.

| Tour | With odds: median / largest move | No odds: median / largest move | Favorite flips, with / without odds |
|---|---|---|---|
| ATP | 0.4 / 1.7 points (38) | 2.5 / 12.7 points (60) | 1 / 5 |
| WTA | 2.4 / 5.3 points (34) | 2.8 / 17.9 points (57) | 1 / 1 |
| Challenger | 0 / 0 (43) | 0 / 0 (37) | 0 / 0 |

Matches with no ELO number fell from 1 to 0 of 60 for ATP and from 7 to 3 of 60 for WTA.

## Build steps

Each step stops for review.

1. **Scorer** (done, PR 113). A pure rule module and a read-only command that prints counts by default and
   scores only with `--score`, tests first. *Done when* tests cover each gate at its limit,
   rebuilt ratings never see a same-day or later result, and a second `--score` is refused.
2. **Commit the rule**, then count (done, `558874c4` fast-forwarded to `master`). *Done when* the rule's commit is on `master` (merged
   fast-forward, never squashed) and the count run matches the table above or any gap is explained.
3. **Score once** (done, see Result). **Needs your yes.** *Done when* the output and verdict are recorded.
4. **Serve it** (done, PR 114) for the groups that passed: predictions, the match page and the missing-ELO
   admin queue read one source. *Done when* tests show the forecast uses only the new ratings, a
   failed group is unchanged, and a before-and-after list of real matches is reviewed.
5. **Go live** (done, PR 114). **Needs your yes** to merge, since Render deploys from `master`.
6. **Retire TennisAbstract ELO** once every group has moved: drop the `elo` step from
   `ingest_daily.bat`, the two ELO freshness feeds and the admin fetch button. Player pages keep
   the old ratings as dated history until a later feature shows ours.

## Effect on running experiments

| Experiment | Effect |
|---|---|
| ELO source v5 (TennisMyLife) | Closed before it starts; it has no rows. A later test would compare TennisMyLife with our ELO. |
| Shrinkage check, Challenger | Restarts when Challenger moves. It had 110 of 400 matches on 2026-12-26. |
| Shrinkage check, ATP + WTA | Restarts when ATP and WTA move. It had 1 of 400. |

## Decisions (all accepted as recommended, 2026-12-30)

| # | Decision | Recommendation |
|---|---|---|
| D1 | Restart the Challenger shrinkage check, or leave Challenger on the old ELO until it finishes? | Restart. Challenger relies most on ELO, and stale ratings are already changing what that check measures. |
| D2 | Accept a check on 2026 matches already used elsewhere, or wait for new ones? | Accept, then watch the first 100 new settled matches per group. TennisAbstract may never supply fresh ratings to compare with again. |
| D3 | Accept the wider no-odds limits (0.02 and 0.03)? | Accept. Tighter limits could not be met with this many matches, even by an equally good source. |

## Not included

Changing the ELO formula or coefficients, a new data provider, betting picks, and the player
stats job, which also reads TennisAbstract and needs its own decision.
