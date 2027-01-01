# Plan: replace the November 30 ratings for men's Challenger

Status: approved 2026-12-30 with D1 to D3 as recommended. The check is built
(`tennis-challenger-elo-check-v1`) and was scored once on 2026-12-30: **adopt TennisMyLife for
men's Challenger.** The switch was merged to `master` on 2026-12-30 (PR 117).

## Recommendation

Test the ratings we already compute daily from TennisMyLife results
(`tennis_elo_snapshots`) for **men's Challenger matches only**. Women's 125 events, which
the app also files under Challenger, cannot be fixed this way: TennisMyLife does not cover
them.

## Why now

- TennisAbstract's last list is dated 2026-11-30, and its downloads are refused.
- Without odds, that rating is the whole Challenger forecast. With odds it moves an even
  match about 1 point for a 10-point ELO error.
- Our own computed ELO failed its check for Challenger on 2026-12-30. That verdict is final.
  This plan tests a different source and does not rescore ours.

## What was counted (2026-12-30, no results read)

2026 Challenger-labelled matches with a prediction before the start:

| | Men | Women's 125 |
|---|---|---|
| Matches | 2,575 | 572 |
| Both players have a TennisMyLife rating from 10+ matches | 1,791 (70%) | 121 (21%) |
| Of those, TennisAbstract list 14 days old or less | 1,210 | 95 |
| Of those, a list 31 to 62 days old also exists | 1,054 | 85 |

TennisMyLife holds ATP, ATP qualifying and men's Challenger results since 2021, which is
the players' own circuit. Its win chances differ from fresh TennisAbstract ones by a
typical 3.6 points for men, and pick a different favorite in 9% of matches. For women's 125
players the gap is 13 points and 31%. This measures agreement, not accuracy.

Age matters: for men, a TennisAbstract list 31 to 62 days old differs from the fresh one
by a typical 4.2 points. The November 30 list reaches 31 days on December 31.

## Pre-set accuracy check

One candidate, `tennismylife-elo-v1` as it stands, no tuning, scored **once**. The rule is
committed to `master` before any score is read.

**Matches:** completed 2026 men's Challenger-labelled singles, last prediction before the
start, both players with a TennisMyLife rating from 10 or more matches. Repeats count once
and retirements are dropped. A match is women's if either player is on the WTA side.

**No later information:** TennisMyLife dates most matches by the start of the event. A
result therefore counts only once its event must have ended: 7 days after the start, or 14
for Grand Slams, Masters and WTA 1000 events. Live ratings are fresher than this, so the
test is harder on the candidate.

Fixed while building step 1, before any score was read:

- The app ignores ELO for a player with under 10 stored results. Here that safeguard counts the
  matches behind the TennisMyLife rating instead, for both sides, so only the ratings differ.
  The switch must count them the same way.
- C2 uses every priced match TennisMyLife can rate, with or without a TennisAbstract list.
- Men and women are told apart by TennisMyLife's own tour and the player's label.

**Gates**, on log loss (lower is better); `d` is the candidate minus the other, `SE` its
standard error:

| Gate | Compares | Matches | Pass when |
|---|---|---|---|
| C1 | Blend with TennisMyLife against blend with fresh TennisAbstract | 886, with odds | `d + 2*SE <= 0.005` |
| C2 | Blend with TennisMyLife against the market price | 1,285, with odds | `d + 2*SE <= 0.005` |
| C3 | No-odds forecast against fresh TennisAbstract | 1,210, odds ignored | `d + 2*SE <= 0.02` |
| C4 | No-odds forecast against a 31 to 62 day old TennisAbstract list | 1,054, odds ignored | `d + 2*SE <= 0` |

**Verdicts:**

- **Adopt:** C1, C2 and C3 pass. TennisMyLife replaces TennisAbstract for these matches.
- **Interim:** C3 fails, but C1, C2 and C4 pass. TennisMyLife is served only while the
  TennisAbstract list is more than 30 days old, because it was clearly better than an old
  list.
- **Reject:** anything else. Men's Challenger follows decision D3 below.

C3's limit is tighter than the 0.03 our own ELO was given: these two sources agree more
closely, so the sample supports it. The expected `2*SE`, estimated from forecasts alone, is
about 0.002 for C1, 0.003 for C2, 0.008 for C3 and 0.014 for C4. The real errors may be
larger. Sizes are the count run of 2026-12-30, before retirements are dropped.

**Context only, never decisive:** women's 125, each month, calibration, and matches only
TennisMyLife can rate.

## Result (2026-12-30, scored once from commit `6d779cc0`)

Verdict: **adopt**. The full report is `api/data/tennis-challenger-elo/score.txt`; its presence
refuses a second run.

| Gate | Matches | Difference (mean +/- SE) | Mean + 2 SE | Limit | Result |
|---|---|---|---|---|---|
| C1 | 836 | -0.0002 +/- 0.0008 | 0.0014 | 0.005 | pass |
| C2 | 1,215 | +0.0002 +/- 0.0018 | 0.0038 | 0.005 | pass |
| C3 | 1,144 | +0.0095 +/- 0.0046 | 0.0187 | 0.02 | pass, narrowly |
| C4 | 996 | -0.0095 +/- 0.0075 | 0.0055 | 0 | fail (not needed for adopt) |

- **With odds** the two sources are equally good, and neither beats the market price.
- **Without odds** TennisMyLife is probably a little worse than a fresh TennisAbstract list, by
  about two standard errors, but inside the limit. No fresh list is available any more.
- Against a list 31 to 62 days old, TennisMyLife scored better, but not by enough to call it proven.
- Both sources are overconfident without odds: players given 80 to 90% won about 75%.
- Women's 125 (context only) was clearly worse without odds, +0.0900 +/- 0.0338 on 90 matches,
  which supports leaving those events out.

Because C3 passed narrowly on matches that earlier checks had also used, the watch on the first
100 new matches (D1) is part of the switch, not optional.

## Limits

- **The matches are not fresh.** TennisAbstract's and our own results on many of them were
  read on 2026-12-30. As far as the records show, TennisMyLife's never were. This is a
  second candidate on the same matches, so a narrow pass deserves less trust.
- TennisAbstract lists have gaps in 2026, with none stored between May 4 and August 24.
  C3's matches fall between August and December, and C4's between September and December.
- C4 stands in for ageing. It says nothing about a list older than 62 days.
- A pass means "good enough to replace the old ratings", not a betting edge.

## What changes if it passes

- Forecasts read the stored daily snapshot, never a download. Both players in a match use
  one source.
- Men's Challenger matches on the new source get their own model version. Results are never
  pooled across versions.
- The match page names the source, and a stale-ratings alert watches the new snapshots.
- **New dependency:** TennisMyLife's files broke the job several times in December. If the job
  stops, ratings age but stay in use, and the alert reports it.

### As built (2026-12-30)

- Versions: `ensemble-v5+lgbm-none` for men's Challenger on TennisMyLife ratings, and
  `ensemble-v6+lgbm-none` for the rest of Challenger under D3.
- On recent matches from every second day since November 20, with the newest ratings:

  | Matches | With odds: typical / largest change | Without odds: typical / largest change |
  |---|---|---|
  | On TennisMyLife ratings | 0.5 / 5.1 points (201) | 5.7 / 22.1 points (32) |
  | Women's 125 | 0.2 / 4.9 points (48) | 0 / 0 points (11) |

- About 65% of men's matches predicted since October 25 have two usable ratings. Before
  December 27 the daily job left out many players, so its older ratings cover far fewer.
- The alert on TennisAbstract's ATP and WTA lists is removed. Those lists can no longer be
  refreshed, and D3 already retires them by age.

### The watch on the first 100 matches (D1)

Fixed before any new result. Once 100 `ensemble-v5+lgbm-none` matches have settled, run
`python -m app.backtest.tennis_predictions --model-version ensemble-v5+lgbm-none` once, and
bring the switch back for review if either holds:

- **With odds:** the forecast is worse than the market by more than two standard errors.
- **Without odds:** log loss is above 0.6931, a coin flip, on 30 or more matches.

A match counts as priced when the forecast itself had a price, not when a later lookup finds one.
It is an alarm, not a test: 100 matches cannot show that the ratings are good.

## Decisions

| # | Decision | Recommendation |
|---|---|---|
| D1 | Accept 2026 matches that earlier checks also used? | Yes, then watch the first 100 new matches. TennisAbstract may never supply fresh ratings to compare with again. |
| D2 | Restart the Challenger shrinkage check when men's matches move? It had 110 of 400 matches on December 26. | Yes. Stale ratings are already distorting what it measures. |
| D3 | What to show where no good rating exists: women's 125, and men below 10 matches? | With odds, use the market price alone. Without odds, show no win chance once the TennisAbstract list is more than 62 days old, which is from February 1, 2027. |

D3 needs no accuracy check to protect users: it removes a number rather than adding one.
It is a separate small change and can ship first.

## Steps, each needing a yes

1. Build the rule and the scorer, tests first (done). Counts only.
2. Land the rule's commit on `master` by fast-forward, never squashed. Repeat the count (done, PR 116).
3. Score once (done 2026-12-30: adopt).
4. Build the switch for the verdict, and D3 if it has not shipped (built, awaiting review).
5. Go live.

## Not included

Changing the ELO formula, ATP and WTA forecasts, player stats, and paid providers.
