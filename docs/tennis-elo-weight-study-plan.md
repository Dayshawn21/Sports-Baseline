# Why does ELO get a negative weight? Read-only study plan

**Status:** D1 to D3 accepted 2026-12-31. Run once on 2026-12-31: **no group shows a clear
ELO weight, and WTA's -0.42 did not hold up.** This changes no forecast, pick or page.

## The question

When a match has odds, the served formula is `a x market + b x ELO`, in log odds. `b` came out
negative for both main tours. Is that real, or an accident of the one season it was fitted on?

| Group | 2022 matches | `a` (market) | `b` (ELO) | `b` in standard errors |
|---|---:|---:|---:|---:|
| ATP | 1,107 | 1.139 | -0.078 +/- 0.175 | 0.4 |
| WTA | 881 | 1.461 | -0.423 +/- 0.199 | 2.1 |
| Challenger | 5,734 | 1.110 | +0.083 +/- 0.079 | 1.0 |

Only WTA's weight is large enough to matter, and it is barely 2 standard errors from zero. ATP's
cannot be told apart from zero.

## What we already know

- The full formula did not beat the Pinnacle close on 2023 to 2025 for ATP (-0.0001 +/- 0.0003)
  or WTA (+0.0004 +/- 0.0008). Negative is better (26d).
- A logistic correction to the close, ATP and WTA pooled, gained nothing on the same seasons
  (+0.0000 +/- 0.0002, study 75). It used more inputs and was held close to zero, so it does not
  answer this question.
- No one has recorded `b` for any season after 2022.
- A negative `b` does not mean ELO is useless. ELO is informative alone. The question is what it
  adds once the price is known.

## Possible reasons

| # | Reason | What would point to it |
|---|---|---|
| R1 | **Chance.** One season, few matches | `b` moves toward zero in 2023 to 2025 |
| R2 | **The two inputs overlap.** They are 90% to 93% correlated in the matches the formula uses, so `a` and `b` trade off | Large error bars, and `a` and `b` moving in opposite directions by season |
| R3 | **The price is not steep enough.** Favorites win more than it says, and the fit uses ELO to correct that | A market-only slope does as well as the two-input formula |
| R4 | **The 15-point rule.** ELO is dropped when it is far from the market, which hides the matches where the two differ most | `b` changes when those matches are put back |
| R5 | **Pinnacle's close already contains it.** ELO may still help against earlier prices | `b` is higher against the opening price |
| R6 | **Young ratings.** 2022 had only one earlier season behind its ELO | `b` is higher when both players have long histories |

These can overlap. The study can show which fit the data, not prove a single cause.

## Method (frozen once committed)

**Data:** the Valuebetennis files already on disk (CC BY 4.0), with 26d's matches, ELO and
exclusions unchanged. Each file must match the hash study 75 recorded. No download, database read or paid request.

| Season | Use |
|---|---|
| 2022 | Must reproduce the table above to 0.001, or the run stops |
| 2023 to 2025 | The study |
| 2026 | Not read. Its file is never opened |

**Main result, one per group:** refit `a` and `b` on 2023 to 2025 pooled, in matches where the app
would use ELO. The interval is `b +/- 2.4 x SE`, wider than usual because there are three groups.
`SE` is the larger of the ordinary one and one that allows for matches in the same week being
related.

| Interval for `b` | Label |
|---|---|
| All below zero | **Negative weight holds up** |
| All above zero | **ELO adds something** |
| Includes zero | **No clear weight** |

It also says whether the interval excludes the served 2022 weight.

**Supporting results, never decisive:**

1. `a` and `b` for each season, with error bars (R1, R2).
2. Market-only slope against the two-input formula, by log loss. Each season is predicted from the
   other study seasons (R3).
3. `b` with the 15-point rule removed, still requiring 10 earlier matches per player (R4).
4. `b` against the opening price and against the close, on the same matches with the same
   selection (R5). "Clearly higher" means the difference is more than 2.4 standard errors above zero.
5. `b` when both players have at least 150 earlier matches, and when they do not (R6). The draft said
   50, which left only 46 ATP and 68 WTA matches on the short side. It was changed on counts alone,
   before any study weight was fitted. Histories also grow with each season, so this split partly
   follows the calendar.

No other splits. Anything else worth trying becomes a new plan.

### How precise it can be

Counted on 2026-12-31 without comparing any forecast with a result.

| Group | Matches, 2023 to 2025 | Expected SE of `b` | Smallest weight found 80% of the time |
|---|---:|---:|---:|
| ATP | 4,241 | 0.091 | about 0.30 |
| WTA | 4,041 | 0.096 | about 0.31 |
| Challenger | 24,452 | 0.041 | about 0.13 |

So the study can settle whether a WTA weight near -0.42 holds up. It **cannot** confirm one as small
as ATP's -0.08. Single seasons are about half as precise, so their differences are mostly noise.

## What a result can and cannot do

| Result | Next step it supports |
|---|---|
| WTA: no clear weight | Keep waiting for the WTA market-only check. It is the fair test |
| WTA: negative holds up | Same. It would explain the weight, not show that it improves forecasts |
| ATP or Challenger: no clear weight | Consider a market-only check for that group, on new matches |
| Any group: ELO adds something | Consider a new formula, on new matches |
| `b` is clearly higher against the opening price | Plan a study of the prices the app actually reads |

- **No weight from this study is ever served.** 2023 to 2025 have been read several times, and 26d
  promised never to serve a weight fitted on them.
- **The WTA market-only check is untouched.** Its rule, matches and 0.005 limit stay as they are
  whatever this finds, and it counts only matches from 2027-01-01.
- Nothing here is evidence of a betting edge.

### Limits

- Prices are Pinnacle's. The app reads a sportsbook price, often from the day before.
- The Challenger group pools men and women, as 26d did. The app now serves men's Challenger with
  another ELO source and priced women's 125 matches with the market alone.
- The ELO is rebuilt from this file's results, not read from the app's stored ratings.

## Build steps

Each step stops for review.

1. **Build it, tests first** (built 2026-12-31). `app/backtest/tennis_elo_weight_study.py`, reusing 26d's cases and
   fitting code. By default it prints counts and checks the 2022 weights; `--fit` runs the study and refuses a second run. *Done when* tests show it
   recovers known weights, never uses a 2022 or 2026 row in the study fits, applies each label at
   its boundary, and reproduces the 2022 weights.
2. **Commit the rule, then run `--fit` once** (done 2026-12-31, from commit `8706f00c`). *Done when* the output and labels are
   recorded here, whatever they say.
3. **Write up what it means** and recommend at most one next step (done, see Result).

## Result (2026-12-31, run once from commit `8706f00c`)

| Group | Matches | `b`, 2023 to 2025 | Interval | Label | Excludes the 2022 weight? |
|---|---:|---:|---|---|---|
| ATP | 4,241 | +0.041 +/- 0.092 | -0.181 to +0.263 | no clear weight | No (-0.078) |
| WTA | 4,041 | -0.128 +/- 0.097 | -0.361 to +0.106 | no clear weight | **Yes (-0.423)** |
| Challenger | 24,452 | +0.005 +/- 0.046 | -0.105 to +0.114 | no clear weight | No (+0.083) |

"No clear weight" is not proof of zero. WTA's could still be a smaller negative number.

What the supporting results say about each reason:

| # | Reason | Reading |
|---|---|---|
| R1 | Chance | **Fits WTA.** The 2022 size did not repeat |
| R2 | Overlap | **Fits.** `a` falls as `b` rises from season to season, and the error bars are wide |
| R3 | Price not steep enough | A market-only slope forecasts as well: using ELO as well changed log loss by +0.0002 (ATP), -0.0002 (WTA) and 0.0000 (Challenger), all within about one standard error |
| R4 | 15-point rule | **Not the cause.** Without it `b` is -0.005, -0.062 and +0.003 |
| R5 | The close already contains ELO | `b` is clearly higher against the open: by 0.206, 0.184 and 0.170, each at least 4.8 standard errors. See the warning below |
| R6 | Young ratings | A hint for WTA only: -0.313 +/- 0.141 with shorter histories and +0.048 +/- 0.139 with longer ones. The gap is about 1.8 standard errors, so not shown |

**Warning on R5, noticed after the run.** The matches were chosen by the served rule, which keeps
those where ELO is within 15 points of the **close**. That favors matches where the price moved toward
ELO, so it can raise ELO's weight against the open by itself. The size of this result cannot be
trusted. The direction agrees with 26c, where prices moved toward ELO by 0.46 points on average. A
follow-up must choose matches by the earlier price.

**What it means**

- The served WTA weight is probably an accident of 2022. That supports the question the WTA
  market-only check asks, and does not answer it. That check continues unchanged.
- Against Pinnacle's close, ELO adds nothing we can detect in any group.
- The app reads earlier sportsbook prices, not the close. Whether ELO helps there is open. The
  served formula has not been shown to beat those prices either (26d and the own-ELO check).

**Update, 2026-12-31:** the [corrected check](tennis-elo-price-check-plan.md) chose matches by the opening
price, and the R5 result went away. Do not quote it.

**Recommended next step (done, see the update):** plan a check of ELO against the prices the app actually read, choosing
matches by that price. Start with counts only, to see whether enough are stored.

The full report is `api/data/tennis-elo-weight-study/report.txt` (SHA-256 starts `7cd59f2b`). Its
presence refuses a second run.

## Decisions (all accepted as recommended, 2026-12-31)

| # | Decision | Recommendation |
|---|---|---|
| D1 | Read 2023 to 2025 again, to explain and not to adopt? | **Yes.** They are already spent as a test, and no weight from them will be served |
| D2 | Include Challenger? | **Yes.** It has the most matches and the only positive weight, so it is a useful comparison |
| D3 | Leave 2026 unread? | **Yes.** It has been used before, but it is the least-used season and may be wanted later |
