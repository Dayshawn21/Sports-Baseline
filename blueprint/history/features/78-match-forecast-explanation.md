# Feature: Match forecast explanation

**From build-plan:** feature 78
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/match-forecast-explanation`

## Goal

On the tennis match page, let a reader see how the forecast differs from the market, which
inputs produced it, and what was left out. Explain the number that was served. Change no
forecast, pick, stored row or API response.

## What the page does today

Checked on 2026-12-31 on the live site and in the last 100 days of `ensemble-v3` and
`ensemble-v4` forecasts (the last one stored before each match).

- **The size of the gap is missing.** The page shows 69.0% and 75.5% side by side.
- **Inputs look used when they were not.** Priced forecasts give the ML model no weight, but its
  row looks the same as the others. So does an excluded ELO row.
- **The `Coef` column misleads.** Values such as `-0.42` and `1.46` are log-odds coefficients,
  not shares.
- **The result can look backwards.** Okamura vs Joint (match 88494): the market had Joint at
  75.5%, ELO at 88.1%, and the forecast was 69.0%. ELO was higher, yet the forecast fell.
- **Stale prices can go unmentioned.** The brief returns its market-only caveat before it checks
  `stale_odds`.

| Tour | Priced | ELO used | Followed the market | Moved away from ELO, when used | Mean gap, when used |
|---|---:|---:|---:|---:|---:|
| ATP | 201 | 178 | 23 | 106 (60%) | 0.9 points |
| WTA | 320 | 265 | 55 | 249 (94%) | 2.3 points |
| Challenger | 1,627 | 722 | 905 | 325 (45%) | 2.5 points |

"Moved away from ELO" means the forecast landed on the other side of the market from the ELO
estimate. The WTA rate follows from its negative ELO weight, so the page must explain it.

**The stored data is enough.** All 1,165 priced forecasts that used ELO recompute from their
stored inputs to within 0.01 points. Probabilities, weights, flags, version and time are already
in the match response, so this needs no migration or API change.

## Decisions to review

| # | Decision | Why |
|---|---|---|
| D1 | **Say plainly that ELO has a negative weight** on ATP and WTA when it was used. | Without it, a forecast that moves away from ELO looks like a bug. |
| D2 | **Replace the `Coef` and `Weight` column with `Used` or `Not used`.** Exact values move into the expandable section. | It answers the reader's question and keeps the detail. |
| D3 | **Show warnings to everyone**, in plain words. Raw flag names stay admin-only. | Visitors currently get at most one caveat. |
| D4 | **Keep the gap gray, with no edge or confidence label.** | These gaps have not been shown to beat the market. |

## In scope

- The signed gap beside the forecast and market tiles
- One or two sentences explaining the forecast
- `Used` or `Not used` on every input, with a reason when something was left out
- An expandable "How it was calculated" section
- Plain-language warnings, including stale odds on market-only forecasts

## Out of scope

- Any change to the model, weights, 15-point cutoff, versions, picks or stored data
- Serve, return, form and rest sections, which already show periods and sample sizes and are not
  presented as reasons for the forecast
- The odds chart, simulation outputs, other sports and the slate

## Build loop

One step at a time. Show the diff and the evidence, then wait for approval. A checkpoint commit
is the user's choice after each step.

## Build steps

- [x] **1. Explanation logic, tests first.** Add a pure function that turns a `MatchDetail` into the
      gap, sentences, input rows, calculation details and warnings below.
      **Done when:** the new tests fail before the code and pass after it, and the page is unchanged.
- [x] **2. Gap, sentences and input table.** Use it in `MatchHero` and `MatchComponents`.
      **Done when:** matches 88494 (ELO used) and 109569 (market only), plus one unpriced match, show
      the right text at desktop width and at 375 px with no clipped headings or sideways scroll.
- [x] **3. Calculation details and warnings.** Add the expandable section and the warnings, and have
      the brief's caveat use the same reasons.
      **Done when:** the section opens by keyboard, a stale market-only forecast shows both facts,
      and a visitor sees no raw flag names.
- [x] **4. Final check.** Run Verify and compare the live API values with the page for each case.
      **Done when:** Verify passes, and the diff has no changes under `api/`.

## Files / areas

- `web/src/utils/tennisForecastExplanation.ts` and its test (new)
- `web/src/components/tennis/match/MatchHero.tsx` and `MatchComponents.tsx`
- `web/src/utils/tennisMatchBrief.ts` and its test (shared reasons)
- `web/src/utils/tennisMatch.ts` and its test (remove `weightColumnLabel` if nothing uses it)
- `web/src/pages/tennis-match.css`

## Data / contracts

### Which case applies

Decide from the stored weights, never from which probabilities happen to be present.

| Case | Condition | Example text |
|---|---|---|
| Market and ELO | Market price, non-zero `elo` weight | "Market 75.5%. Lineform 69.0%, 6.5 points lower. The WTA formula used the market price and an 88.1% ELO estimate." |
| Market only | Market price, no ELO weight | "Lineform followed the market at 62.7%. ELO was left out because it differed from the market by 15 points or more." |
| No price | No `p1MarketProb` | "No market price was available. This forecast used ELO (77.2%) and the logistic model (61.9%)." |
| No forecast | No prediction or no win probability | The existing empty message |

- **Negative weight:** when the ELO weight is below zero, add "ELO has a negative weight in this
  formula, so a higher ELO estimate lowers the forecast." Use the stored sign, not the tour.
- **Net change only:** never say that ELO caused the whole gap. The market weight also moves it.
- **Older versions:** `ensemble-v1` and `ensemble-v2` stored shares, not coefficients. Name the
  inputs used and skip the formula sentence. Do the same if weights or the version are missing.
- **No price:** show no gap, and no book price even if the response has one. Three stored
  forecasts have a price row without a market probability.

### The gap

- Forecast minus market for the player shown, in percentage points, signed.
- Calculate it from the two displayed one-decimal values, so the page's arithmetic always agrees.
- Show "Same as market" at 0.0. All values flip together when player 2 is shown.

### Why ELO was left out

| Evidence | Reason shown |
|---|---|
| No ELO probability | "no usable ELO rating was available for both players" |
| `elo_fallback_used` | "only a fallback ELO rating was available" |
| `elo_unreliable`, stored ELO and market 15 or more points apart | "it differed from the market by 15 points or more" |
| `elo_unreliable`, smaller gap | "a player had too few rated matches" |
| `elo_unreliable`, no market price | "a player had too few rated matches" |
| Anything else | No reason is claimed: "ELO was not used for this forecast." |

Check them in this order, using unrounded probabilities for the 15-point test. These reasons
apply from `ensemble-v3`; older versions use the last row.

### How it was calculated

- **Formula:** for `ensemble-v3` and later with a price, show the stored coefficients and say they
  apply to log odds and are not percentages. A market-only forecast
  reads "The market price, unchanged". Without a price, show the weights as shares.
- **ELO source:** for a live forecast, use the response's `eloSource`. For a stored one, use the
  version: `ensemble-v4` is Lineform ELO, `ensemble-v5` is TennisMyLife and `ensemble-v6` is
  TennisAbstract. Show no source for older versions or when ELO was not used. The `eloSource` on
  a finished match describes today's ratings, so never use it there.
- **Model version:** as stored.
- **Time:** the stored time, or "Calculated when this page loaded" for a live forecast.

### Warnings

| Flag | Text |
|---|---|
| `stale_odds` | "The odds were more than 6 hours old when this forecast was made." |
| `high_overround` | "The bookmaker's margin was unusually high, so the market estimate is less precise." |
| `ml_features_partial`, only if the ML model was used | "Some inputs to the statistical model were missing." |

ELO exclusion and a missing price are explained in the sentences, so they are not repeated.
Other flags add no public text.

## Testing

- **Unit tests:** every case above, both player orders, the negative, positive and zero ELO
  weights, both `elo_unreliable` reasons, 14.9 and 15.0 point gaps, `ensemble-v1` to `v6`, missing
  weights or version, a price row without a market probability, and stale market-only forecasts.
- **History test:** changing today's ratings or `eloSource` on a finished match must not change
  any explanation text.
- **Browser:** desktop and 375 px, keyboard use of the expandable section, and no console errors.
- **Gate:** the Verify command in `AGENTS.md`.

## Notes for the AI

- The WTA market-only check is counting from 2027-01-01. A new served WTA version would end it with
  no verdict, so nothing under `api/` may change here.
- Use theme variables and the native `<details>` pattern already used on NFL pages.
- The hosted site uses `#` routes: `/#/tennis/match/88494`.
- No em dashes in new text.

## Outcome (2026-12-31)

- **Built:** all four steps. D1 to D4 were accepted before the build. Nothing under `api/` changed.
- **Changed while building:**
  - The last column is headed `Status`, because "In forecast" ran past the card on a phone.
  - An exclusion the stored data cannot explain reads "ELO was not used for this forecast."
  - A market-only formula reads "The market price, unchanged".
- **Checked on the production build with live data:** ELO used (88494), market only with stale odds
  (108428) and no price (109560), plus 375 px layout and opening the details by keyboard.
- **Landing:** by pull request.
