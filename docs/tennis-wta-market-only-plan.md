# WTA on the market price alone: test plan

**Status:** D1 to D4 accepted 2026-12-31. The rule reached `master` on 2026-12-31 at 18:00 UTC
(`77156ce2`, with its review fixes in `4781b27d`), so counting starts on **2027-01-01 UTC**. Nothing is
scored, and nothing served changes.

## The question

When a WTA match has odds, can we show the market's win chance as it is, without the ELO
adjustment, and lose no meaningful accuracy?

"Market" here means the de-vigged price the forecast itself read, not the closing price.

## Why ask

The served WTA blend is `1.46 x market - 0.42 x ELO`, in log odds. The negative weight moves the
forecast away from our own ELO:

| Market | ELO | Served forecast |
|---:|---:|---:|
| 60% | 70% | 55.8% |
| 60% | 60% | 60.4% |
| 60% | 50% | 64.4% |

What is already recorded, as served minus the market (positive means the market was better):

| Evidence | Matches | Log loss | Source |
|---|---:|---|---|
| 2023 to 2025 holdout, against the Pinnacle close | 5,853 | +0.0004 +/- 0.0008 | 26d |
| Live, against the price at prediction | 230 | +0.0023 +/- 0.0035 | 26d |
| 2026, against the Pinnacle close | 1,314 | +0.0028, no error bar recorded | 75, context only |

- The blend has never been shown to beat the market on WTA matches.
- Betting its 3+ point gaps at the close returned -0.5% on 1,824 WTA holdout picks.
- The ELO weight came from 881 matches in 2022 and was 2.1 standard errors from zero.

WTA was singled out after seeing these numbers, so they cannot also be the test. Only new matches
count.

## Why the test asks "no worse", not "better"

The two forecasts are close, so proving the market is better would take years. Sizes use a
per-match spread of 0.057, estimated from 556 priced WTA matches (August to November 2026) without
reading a result. They assume 80% power at 2 standard errors.

| If the market's true lead is | Matches needed | At about 200 a month |
|---|---:|---|
| 0.0028 | about 3,300 | about 16 months |
| 0.0015 | about 11,500 | nearly 5 years |

"No worse" is also the right question. The market alone is simpler, so the adjustment has to earn
its place.

## The rule (frozen once committed)

Name: `wta-market-only-check-v1`. `d` is market minus served in paired log loss. Negative favors the
market alone.

| Field | Fixed choice |
|---|---|
| Candidate | The stored `p1_market_prob`, unchanged |
| Baseline | The stored `p1_ensemble_prob` on the same row |
| Matches | `tour` is WTA, with a stored price. Women's 125 is out: it is stored as Challenger and already uses the market alone |
| Row used | The last prediction made before the match started, if its version is `ensemble-v4+logit-v1` |
| Start | The first full UTC day after the rule's commit reaches `master` |
| Left out, and counted | Retirements, walkovers, repeats of a stored match, and matches unresolved after 14 days |
| Sample | Whole UTC days in order, through the first day that reaches **1,200** matches and **30** days, after a 3-day settlement lag |
| Gate | **Adopt** if `d + 2*SE <= 0.005`. Otherwise **keep served** |
| Reads | Counts at any time, including whether a match was played to the end, never who won. Winners once, for the locked matches only, after the sample is full, with a separate yes |
| Failed run | The run is reserved before any winner is read. If it then fails, it is spent: the check ends with no verdict unless you approve and record a rerun |
| Version change | If any WTA match, priced or not, is served another ensemble version first, the check stops with no verdict. A new one needs a new name |
| Deadline | If the sample is not full by 2027-12-31, the check ends with no verdict and the served blend stays |

All priced matches count, including those where ELO was dropped and the two forecasts are equal.
Those add zero to `d`, as they do for users.

**Context only, never decisive:** Brier, calibration, matches with a gap of 3+ points, and each
forecast against the last stored price before the start.

### What to expect at 1,200 matches

`2*SE` should be about 0.0033.

| True difference | Chance of adopting |
|---|---:|
| Market better by 0.0004, as on the holdout | about 90% |
| No difference | about 85% |
| Served better by 0.0025 | about 30% |
| Served better by 0.005 | about 2% |

At 170 to 260 priced matches a month, the rate in September and October 2026, the sample should fill
around July 2027.

### Limits

- A pass means "not meaningfully worse". It is not proof that the market is better, and not
  evidence of a betting edge.
- The margin of 0.005 is the one our earlier checks used. It rules out a large loss, not a small one.
- A "keep served" would not prove the ELO adjustment helps.
- The stored price is a sportsbook price, often from the day before. The coefficients were fitted on
  the Pinnacle close. This test judges what users see, not the original fit.

## What changes

| Result | With odds | Without odds | WTA match-winner picks |
|---|---|---|---|
| Adopt | The market's win chance, under a new version | No change | Stop, because the forecast can no longer disagree with the price |
| Keep served | No change | No change | No change |

ATP and Challenger do not change either way. ELO still appears on the match page.

**Shrinkage check (66a):** it follows the same WTA matches but needs 400 with a 3+ point gap. About
25% of matches qualify, so it needs about 1,600 and should finish later. It keeps running. If this
check adopts, the version change ends the `ATP+WTA` slice without a verdict. ATP has shown no 3+
point gaps, so little is lost.

## Decisions (all accepted as recommended, 2026-12-31)

| # | Decision | Recommendation |
|---|---|---|
| D1 | Run this test, or switch WTA now on the holdout evidence? | **Run it.** The holdout already limits the likely loss to about 0.0012, tighter than this test can. But it used Pinnacle's close, and we chose WTA after seeing results. Waiting costs little because the forecasts are so close. Switching now is defensible if you value simplicity more. |
| D2 | Margin of 0.005? | **Yes.** A margin of 0.003 needs about 2,900 matches for 80% power, or about 15 months. |
| D3 | 1,200 matches? | **Yes.** 1,000 saves about a month but lowers the pass chance to about 78% when there is no difference. |
| D4 | Let the shrinkage check keep running? | **Yes.** It costs nothing and each has its own fixed rule. |

## Steps, each needing a yes

1. **Build the rule and the counter** (done, PR 118), tests first. A pure module, `app/core/tennis_wta_market_check.py`,
   and a read-only command, `app/backtest/tennis_wta_market_check.py`. It prints counts by default and
   reuses the settlement and day-walk logic of `tennis_shrink_check`. *Done when* tests cover the gate
   at its limit, the sample lock, a version change, the deadline, repeats, and a refused early or
   second `--score`, and the count path selects no winner or score.
2. **Commit the rule and land it** (done, 2026-12-31) on `master` by fast-forward, never squashed. Then record the start
   date here and as `START_DAY` in the command, which prints `not started` until then. *Done when* the commit is on `master` before the first counted match starts.
3. **Wait.** Counts only. No running score is printed or looked at.
4. **Score once**, with a separate yes. The output is saved to `api/data/tennis-wta-market/score.txt`
   and committed. *Done when* the verdict is recorded here.
5. **Serve it only if adopted**, as its own change with a new ensemble version.

No migration, new data source or paid request is needed: both probabilities are already stored with
every forecast.

## Not included

ATP and Challenger, the no-odds forecast, refitting the blend, props, and any test of opening prices.
