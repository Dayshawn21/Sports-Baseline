# Does ELO help against prices from before the close? Check plan

**Status:** D1 to D3 accepted 2026-12-31. Stage 1 was run once the same day: **not shown for any
group, so stage 2 is not planned.** This changes no forecast, pick or page.

## The question

The [ELO weight study](tennis-elo-weight-study-plan.md) found nothing ELO adds to Pinnacle's
**closing** price. The app does not read the close. It reads a sportsbook price, usually several hours
before the match. Does ELO add anything there?

The study's opening-price result (`b` of +0.248 ATP, +0.056 WTA, +0.175 Challenger) cannot answer
this. Its matches were chosen by how close ELO was to the closing price, which favors ELO.

## What is stored

Counted 2026-12-31 without comparing any forecast with a result. ELO here is our own computed rating.
"Usable" means a finished match, a price stored with the last forecast before the start, 10 or more
earlier results per player, and ELO within 15 points of **that** price.

| App matches, August to December 2026 | Usable | Typical time before start | Expected SE of ELO's weight |
|---|---:|---:|---:|
| ATP | 332 | 11 hours | 0.32 |
| WTA | 391 | 9 hours | 0.31 |
| ATP + WTA | 723 | | 0.22 |
| Challenger | 802 | 10 hours | 0.21 |

**That is far too few.** ATP and WTA together would reliably show only a weight above about 0.6. The
largest in either earlier fit was 0.42, and that one did not repeat. Many of these results were also read
by the own-ELO check.

| Pinnacle openings, 2023 to 2025, chosen by the opening price | Usable | Expected SE | With no gap rule | Expected SE |
|---|---:|---:|---:|---:|
| ATP | 4,232 | 0.090 | 6,238 | 0.041 |
| WTA | 4,036 | 0.097 | 5,850 | 0.045 |
| Challenger | 24,494 | 0.040 | 34,117 | 0.020 |

These are the built check's counts. The draft's were up to 1% lower, because it left out matches with
an opening price but no closing one.

## How big a weight would matter?

ELO's weight times its gap from the market is roughly how far the forecast moves. In an even match
where ELO differs by 10 points:

| Weight | Forecast moves | Expected log loss gain in the matches used |
|---:|---:|---:|
| 0.10 | about 1 point | about 0.00015 |
| 0.25 | about 2.5 points | about 0.0009 |
| 0.42 | about 4 points | about 0.0026 |

This plan uses **0.25** as the smallest weight worth pursuing. Below it, even a 10-point disagreement
moves the forecast by less than about half a bookmaker's usual margin. That is a judgment, not a
measurement.

## Stage 1: correct the opening-price result

**Use:** decide whether stage 2 is worth well over a year of waiting. Nothing here can be served.

An opening price is a favorable case for ELO, because the market has had the least time to react. In 26c the
app's price sat closer to Pinnacle's close (1.57 points) than to its open (2.61). So if ELO adds
little to the open, it is unlikely to add much to the app's price. It is not impossible, because the
app's books may be less accurate than Pinnacle.

| Field | Fixed choice |
|---|---|
| Data | The same five verified files. 2023 to 2025 only; 2026 is not opened |
| Formula | `a x opening price + b x ELO`, in log odds, as before |
| Main matches | 10 or more earlier matches each, and ELO within 15 points of the **opening** price. The close is not used to choose or fit |
| Groups | ATP, WTA and Challenger, each on its own |
| Interval | `b +/- 2.4 x SE`, with the same week-adjusted SE |

| Label | Rule | Next step for that group |
|---|---|---|
| **Worth a live check** | Interval above zero, and `b` at least 0.25 | Stage 2 |
| **Real but small** | Interval above zero, and `b` under 0.25 | Stop |
| **Not shown** | Anything else | Stop |

**Supporting, never decisive:** each season; the same fit with no gap rule, which removes the
selection problem entirely; and log loss against a price-only slope, each season predicted from the
others.

**This is not a blind test.** About 94% of its matches were in the flawed comparison, so the answer will
probably be similar or somewhat lower. ATP's +0.248 already sits at the limit, and the flaw pushed it
up. Expect most groups to stop here.

## Stage 2: new matches at the app's price (only for a group that passes)

It would be a separate plan with its own approval. Fixed now:

- **Only matches from after its rule is committed**, using the price and ELO stored with the forecast.
- **Matches chosen by the stored price**, never by a later one.
- **About 4,500 usable matches** to detect a weight of 0.25, for ATP + WTA or for Challenger. At the
  rate seen from September to November, that is **about 19 to 22 months** each.
- **No WTA winner is read until the WTA market-only check is scored or has ended.** That check allows
  only counts until then, and this must not get around it. The shrinkage check keeps its own rule too.

## Limits

- Pinnacle's opening price is not a sportsbook price, and its exact time is not recorded.
- 2023 to 2025 have been read many times. They can explain and stop ideas, not prove an edge.
- A weight above zero is not a betting edge. That would also have to beat the bookmaker's margin.

## Build steps

Each step stops for review.

1. **Build stage 1, tests first** (built 2026-12-31), reusing the weight study's code. It prints counts by default, and
   `--fit` runs once. *Done when* tests show matches are chosen by the opening price, a changed closing
   price cannot alter any result, and each label holds at its boundary.
2. **Commit the rule, then run it once** (done 2026-12-31, from commit `763272f7`). Record the result whatever it says.
3. **Decide** (done: no group earned it). Write a stage 2 plan only for a group that earns it.

## Result of stage 1 (2026-12-31, run once from commit `763272f7`)

| Group | Matches | `b` against the open | Interval | Label | The flawed result it replaces |
|---|---:|---:|---|---|---:|
| ATP | 4,232 | -0.049 +/- 0.091 | -0.267 to +0.170 | not shown | +0.248 |
| WTA | 4,036 | -0.139 +/- 0.098 | -0.374 to +0.096 | not shown | +0.056 |
| Challenger | 24,494 | +0.063 +/- 0.045 | -0.046 to +0.171 | not shown | +0.175 |

- **Every interval rules out 0.25**, the smallest weight this plan called worth pursuing.
- **The earlier opening-price result came from how its matches were chosen.** About 94% of the matches
  are the same, and the apparent benefit went away.
- Adding ELO did not improve log loss in any group (+0.00002 to +0.00003, all well inside one standard
  error).
- With no gap rule, Challenger shows +0.059 +/- 0.021. That is supporting only. If real, it would move
  an even match about 0.6 points on a 10-point disagreement.

**What it means**

- No group goes to stage 2, so there is no 19 to 22 month wait to start.
- Two checks now agree: in the matches where the app uses it, ELO has not been shown to add to
  Pinnacle's price, early or late. The app's own sportsbook prices remain untested directly.
- This says nothing against ELO where a match has no price. There it is still a main input.
- The WTA market-only check continues unchanged. ATP and Challenger keep the served formula. Its ELO
  weights there are small, so changing them would barely move a forecast.

The full report is `api/data/tennis-elo-price-check/report.txt` (SHA-256 starts `b66da3ed`). Its
presence refuses a second run.

**Tightened in review, after the run:** the command now reserves its report before fitting, so two runs at
once cannot both fit, and a test covers the whole command with the closing prices changed. The check
was not rerun, and its result and labels are unchanged.

## Decisions (all accepted as recommended, 2026-12-31)

| # | Decision | Recommendation |
|---|---|---|
| D1 | Run stage 1, or leave the question here? | **Run it.** It is cheap, and it replaces a result we know is flawed |
| D2 | Use 0.25 as the smallest weight worth pursuing? | **Yes.** A lower limit would need far more matches: a weight of 0.10 needs about six times as many |
| D3 | Wait for stage 1 before planning stage 2? | **Yes.** Stage 2 takes about 19 to 22 months, and may not be needed |
