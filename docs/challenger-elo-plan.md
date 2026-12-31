# Plan: replace the November 30 ratings for men's Challenger

Status: approved 2026-12-30 with D1 to D3 as recommended. The check is built
(`tennis-challenger-elo-check-v1`). Nothing is scored and nothing is live.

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

## Decisions

| # | Decision | Recommendation |
|---|---|---|
| D1 | Accept 2026 matches that earlier checks also used? | Yes, then watch the first 100 new matches. TennisAbstract may never supply fresh ratings to compare with again. |
| D2 | Restart the Challenger shrinkage check when men's matches move? It had 110 of 400 matches on December 26. | Yes. Stale ratings are already distorting what it measures. |
| D3 | What to show where no good rating exists: women's 125, and men below 10 matches? | With odds, use the market price alone. Without odds, show no win chance once the TennisAbstract list is more than 62 days old, which is from February 1, 2027. |

D3 needs no accuracy check to protect users: it removes a number rather than adding one.
It is a separate small change and can ship first.

## Steps, each needing a yes

1. Build the rule and the scorer, tests first (built). Counts only.
2. Land the rule's commit on `master` by fast-forward, never squashed. Repeat the count.
3. Score once.
4. Build the switch for the verdict, and D3 if it has not shipped.
5. Go live.

## Not included

Changing the ELO formula, ATP and WTA forecasts, player stats, and paid providers.
