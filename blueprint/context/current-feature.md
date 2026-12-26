# Feature: Tennis model comparison

**From build-plan:** feature 75
**Build attempt:** 1
**Status:** approved 2026-12-25; Steps 1 and 2 built
**Branch:** `feature/tennis-model-comparison`

## Goal

Decide what to do with the v6 LightGBM model, using two separate questions:

- **Study A, matches with no price.** `ensemble-v3` ignores LightGBM whenever a
  market price exists (26d). It still enters `hand_set_blend` for ATP and WTA
  matches without one. Does it help there, and would a logistic regression do
  the same job?
- **Study B, matches with a price.** Can a model that starts from the market and
  learns only a correction beat the closing line?

This is a read-only comparison. **Nothing served changes, whatever the result.**
Each outcome maps to a follow-up in Decision table, which needs its own spec.

**Likely outcome, stated up front:** Study B probably finds nothing. 26c and 26d
found no edge over the close from ELO, and these inputs come from the same match
results. That is still a useful answer: it supports simplifying the model.

## What is already known

| Fact | Source | Consequence |
|---|---|---|
| With a price, v3 uses the market and ELO only | `ensemble.py`, 26d D1 | Replacing LightGBM cannot change a priced pick by itself |
| v6 graded +0.0207 +/- 0.0119 log loss behind the market on about 440 matches | 26a, quoted in 26d | It was the weakest component, on a small sample |
| Five scraped-ELO inputs have zero gain in both v6 models, plus `d_win_rate_last_20` (ATP) and `d_win_rate_last_3` (WTA) | v6 `_meta.json` | The five are dropped here for every arm. Scraped ELO starts 2026-01-05, after the fit window |
| Valuebetennis has Pinnacle closes from March 2022 but no ranks or birth dates | 26c, CSV header | Study B cannot use `d_rank_log` or `d_age` |
| The app's export has ranks and ages but almost no historical odds | `train_model.py` | Study A runs on the export, Study B on Valuebetennis. Their numbers are never compared with each other |

### What has been read before (holdout honesty)

- **2023-2025 is spent.** 26c and 26d scored it, and 66a explored it. Here it
  is fit and development data only, never a verdict.
- **2026 is the least-read season, not a fresh one:**
  - 40a scored its WTA 125 matches once (not in this scored set).
  - 66a's `--history` diagnostic read main-tour matches through 2026-09-30 for
    v3 against the opening price.
  - 26a and v6's own test metrics cover part of it.
- No model in this spec has been fitted or scored on any season.
- **So a pass on 2026 makes a candidate, never an adoption.** Serving anything
  from Study B needs a separate forward check on 2027 matches.
- 26c says "2026 is never scored" for its own report. Approving this spec
  approves using 2026 here. 26c's code, constants and archived result stay
  unchanged.

## Decisions this spec makes (approved 2026-12-25)

| # | Decision | Why |
|---|---|---|
| D1 | **v6 is represented by its recipe, refitted on the fit window**, using the parameters in its `_meta.json`, mirrored rows, NaN for missing, early stopping, no calibration and no Optuna | The served file saw later matches than a clean fit allows. The recipe is what a replacement would replace |
| D2 | **Logistic arms are L2-penalized with no intercept**, on p1-minus-p2 inputs | Swapping the players must give `1 - p` |
| D3 | **Study B starts from the logit of the de-vigged Pinnacle close** and learns a correction | With no correction it is exactly the market, so any gain is attributable to the model |
| D4 | **Baseline is the close, not the open** | 26c found it nearest to the app's pre-start price, and it is the harder test |
| D5 | **Study B pools ATP and WTA**; Study A fits per tour, as v6 does | A small correction needs the larger sample |
| D6 | **"As good as LightGBM" means within 0.005 log loss** | About a quarter of v6's measured gap to the market. A judgment call: change it now or not at all |
| D7 | **No XGBoost or CatBoost arm** | They are the same model family on the same inputs, and CatBoost would be a new dependency |
| D8 | **Challenger and WTA 125 are out** | v6 does not serve them |

## Pre-registered rules

Fixed in Step 1's own commit, **before any arm is fitted or scored**. Do not
edit them after a verdict run. `d` is the paired per-match log-loss difference
(candidate minus baseline, negative is better) and `se` its standard error, both
from `paired_loss_difference`.

### Study A: no-price forecast

- **Data:** one CSV from `train_model.py --export-only`, ATP and WTA, frozen by
  SHA-256.
- **Windows by match date:**

  | Use | Window |
  |---|---|
  | Fit for development | through 2024-12-31 |
  | Development (choose `C`) | 2025 |
  | Final fit | through 2025-12-31 |
  | Verdict | 2026-01-01 to the export's last date |

- **Arms**, each a win probability for p1:
  - `elo`: computed ELO alone, from the surface ratings when both exist, else
    the overall ratings
  - `lgbm_recipe`: D1, early-stopped on the last 120 days of its fit window
  - `logistic`: D2, `C` from {0.01, 0.1, 1.0}, chosen per tour on 2025
- **The scored forecast is the no-price blend**, because that is what the app
  shows: `hand_set_blend` with computed ELO, the arm as `ml_prob` and no market.
  The `elo` arm is scored alone.
- **Rows:** verdict rows where computed ELO exists for both players. All arms
  are scored on identical rows, ATP and WTA pooled.

| Rule | Comparison | Passes when |
|---|---|---|
| **A1, LightGBM helps** | `lgbm_recipe` blend minus `elo` | `d + 2*se < 0` |
| **A2, logistic helps** | `logistic` blend minus `elo` | `d + 2*se < 0` |
| **A3, logistic is as good** | `logistic` blend minus `lgbm_recipe` blend | `d + 2*se < 0.005` |

### Study B: beating the close

- **Data:** the Valuebetennis files already downloaded for 26c and 40a, checked
  by SHA-256. No new download.
- **Rows:** 26c's scored set, unchanged (`exclusion()` returns None): completed
  ATP and WTA main-draw matches with a close and computed ELO.
- **Development:** three expanding folds, pooled. Fit 2022 and predict 2023; fit
  2022-2023 and predict 2024; fit 2022-2024 and predict 2025.
- **Arms:**
  - `market_logistic`: D2 with the market logit as a fixed offset, `C` from
    {0.001, 0.01, 0.1}
  - `market_lgbm`: LightGBM with the market logit as `init_score`, learning rate
    0.03, at least 200 rows per leaf, `num_leaves` from {4, 8}, rounds from
    {25, 50, 100, 200}, no early stopping
- **Selection:** the setting with the lowest pooled development log loss, per arm.
  An exact tie, here or for Study A's `C`, goes to the more restrained setting:
  lower `C`, then fewer leaves, then fewer rounds.
- **Development gate:** an arm goes on only if its pooled `d` against the close
  is below 0. If neither does, the result is **no candidate** and 2026 is not
  read for Study B.
- **Verdict:** refit each surviving arm on 2022-2025 and score 2026 once.

| Result on 2026, ATP+WTA pooled | Verdict |
|---|---|
| `d + 2.24*se < 0` | **beats the close** (audit for leakage first) |
| `d - 2.24*se > 0` | **worse than the close** |
| anything else | **not shown to beat the close** |

2.24 rather than 2 because two arms get a try at the same season.

**Power, before scoring:** the 2026 file has 2,625 completed main-draw matches
with a close (1,311 ATP, 1,314 WTA; counted without reading results). Scaling
26d's error to that size gives about 0.0009, so a real edge under roughly 0.002
log loss would probably be missed. "Not shown" is not proof that no edge exists.

**Context only, never decisive:** per-tour splits, Brier score, calibration bins,
the served v3 blend on the same rows, and flat-stake ROI at 3 points or more.

## Decision table

| Study A | Study B | Recommended follow-up (own spec, own approval) |
|---|---|---|
| any | an arm **beats the close** | Leakage audit, then freeze it as a gray shadow and judge it on 2027 matches |
| A1 fails, A2 fails | no arm does | Remove LightGBM; no-price matches use ELO alone |
| A2 and A3 pass | no arm does | Replace LightGBM with the logistic model for no-price matches |
| A1 fails, A2 passes, A3 fails | no arm does | Inconclusive: keep v6 and re-run on more matches later |
| A1 passes, and A2 or A3 fails | no arm does | Keep v6; the two Dependabot alerts stay open until a patch |

If an arm beats the close, Study A's row still decides the no-price forecast.

## In scope

- Pure rule constants, verdict functions and an offset logistic solver.
- One backtest CLI with separate count, development and verdict modes.
- One read-only database export, run once.
- A written result in this file, and a short entry in `docs/commands.md`.

## Out of scope

- Any change to `ensemble.py`, `registry.py`, `api/models/`, picks, API
  responses, the web app, workflows or migrations.
- Removing LightGBM or closing the Dependabot alerts.
- New inputs such as serve and return strength or injuries. They may matter more
  than the algorithm, but testing both at once would blur the answer.
- Joining Valuebetennis players to the app's players.
- Tuning ELO constants or refitting the v3 blend.
- Paid requests of any kind.

## Build loop

Build one step at a time, never the whole feature at once.

1. Plan mode lays out the step before any code.
2. The AI implements just that step.
3. It shows the diff (not full files); you read it and understand it.
4. You approve, then choose whether to commit a checkpoint or roll straight on.
   Step 1 is the exception: its commit is required, because it is the
   pre-registration.

Never accept a step you haven't read. If a diff is too big to review, the step
was too big, so split it.

## Build steps

- [x] **Step 1 - Rules and pre-registration.** Add
  `app/core/tennis_model_comparison.py` with the windows, grids, margins and
  pure functions `helps`, `as_good`, `passes_development_gate`,
  `verdict_vs_close` and `follow_up` (the decision table). Add the approved build-plan line.

  *Done when:*
  - tests written first cover each rule at its exact boundary and on both sides
  - a test maps every combination of Study A results to exactly one follow-up,
    with and without a Study B win
  - the step is committed by itself with this spec, and its hash is recorded
    under Results before Step 2 starts

- [x] **Step 2 - Offset logistic solver.** Add `app/core/offset_logistic.py`:
  `fit(x, y, offset, c)` and `predict(x, beta, offset)`, by Newton's method in
  numpy with an L2 penalty and no intercept. Study A passes a zero offset.
  Standardize by scale only, never by centering, so symmetry holds.

  *Done when:* tests show
  - known coefficients are recovered on synthetic data
  - a very small `c` returns the offset's probability
  - swapping the players gives `1 - p` to 1e-9
  - a zero-offset fit matches scikit-learn's to 1e-4

- [ ] **Step 3 - Inputs and counts.** Add
  `app/backtest/tennis_model_comparison.py` with:
  - Study A rows read from the exported CSV
  - Study B rows from `load_valuebetennis` and `build_cases`, with form and
    head-to-head added from `HistoryIndex`, strictly before each match date
  - `--count`, the default mode, which prints rows per window, tour and exclusion
    reason, and never prints or tallies a winner
  - a read-only count of settled 2026 ATP and WTA predictions stored without a
    market price, by tour, to show how often v6 matters

  Then run the export once from `api/`:
  `python train_model.py --export-only --csv data/tennis-model-comparison/export.csv`.
  Add that folder to `.gitignore`. Record its SHA-256 and the six Valuebetennis
  hashes.

  *Done when:*
  - a test changes a match's own result and same-day results, and that match's
    inputs do not change
  - a test shows that each input is mirrored correctly when players swap
  - a test shows `--count` output is the same with every winner flipped
  - the live counts and hashes are recorded under Results

- [ ] **Step 4 - Arms and development runs.** Add the five arms, `--dev-a` and
  `--dev-b`. Development modes drop 2026 rows before anything is fitted.
  LightGBM uses a fixed seed, one thread and deterministic mode. Its prediction
  averages `p(x)` with `1 - p(mirrored x)`.

  *Done when:*
  - a test shows development output is unchanged when every 2026 result is
    flipped
  - a test shows `market_lgbm` with zero rounds returns the close
  - a test shows each fold's fit rows all precede its predicted season
  - two runs give identical output
  - both development reports, the chosen settings and Study B's gate result are
    recorded under Results and committed before Step 5

- [ ] **Step 5 - Verdict runs, once each.** Add `--verdict-a` and `--verdict-b`.
  Each requires `--confirm-read-2026`. Both refuse to run when an input hash
  differs, when the settings do not match the committed ones, or when `api/app`
  has uncommitted changes. `--verdict-b` also refuses when no arm passed its gate.
  **Each real run needs a separate yes in chat.**

  *Done when:*
  - tests cover every refusal
  - each approved run is made once, and its full output, date and commit are
    recorded under Results
  - a table states each rule's result and the follow-up from `follow_up`

- [ ] **Step 6 - Write-up.** Add the commands, data sources, read history and
  verdict to `docs/commands.md`. Update the LightGBM passages in the local
  interview guide if it exists on this machine.

  *Done when:* the docs state the verdict in plain words, including what was not
  shown; the Verify command passes; and `git diff --stat master` lists no file
  under `api/models/`, `api/app/services/`, `api/app/ml/`, `api/app/routers/`,
  `web/` or `.github/`.

## Files / areas

| File | Change |
|---|---|
| `api/app/core/tennis_model_comparison.py` | new: rules and verdict functions |
| `api/app/core/offset_logistic.py` | new: solver |
| `api/app/backtest/tennis_model_comparison.py` | new: rows, arms, CLI |
| `api/tests/test_tennis_model_comparison.py`, `test_offset_logistic.py` | new |
| `.gitignore`, `docs/commands.md`, `blueprint/build-plan.md` | one entry each |

**Reused, not copied:** `load_valuebetennis`, `build_cases` and `exclusion`
(26c); `paired_loss_difference`, `score_component` and `calibration_bins`;
`HistoryIndex` and `EloIndex`; `hand_set_blend`; and `train_model.py`'s export
and mirroring.

## Data / contracts

- No schema change, no stored row, no new dependency.
- **Inputs, Study A:** v6's features without the five scraped-ELO ones.
- **Inputs, Study B:** computed ELO (overall and surface), experience, rest days,
  matches in 10 and 30 days, streak, win rates and head-to-head.
- **Logistic arms** use only inputs that flip sign when players swap. A missing
  difference is 0, and head-to-head percentage is centered on 0.5. Surface,
  round, tier and `best_of` are left out: alone, they cannot favor either player.
- **LightGBM arms** keep missing values as NaN and may use the context inputs.
- **Downloaded files stay in the main checkout.** Worktrees do not have
  `api/data/`, so the CLI takes `--data-dir`, for example
  `C:/dev/SportAppV2/api/data/valuebetennis`.

## Testing

- The test gate is on. Steps 1 to 5 ship tests; new `app/core/` logic is written
  test first.
- Tests use synthetic matches only, never the downloads or the database.
- Run `cd api && .venv\Scripts\python.exe -m pytest`, then the full Verify
  command before `/complete`.

## Notes for the AI

- **Never print a 2026 result, score or accuracy before Step 5**, including while
  debugging. If it happens, record it under Results.
- If a bug is found after a verdict run, fix it and record the rerun as a second,
  labeled run. Never overwrite the first.
- **Merge with `--ff-only`, never squash**, so the pre-registration commit stays
  reachable.
- The export reads the shared Neon database. Run only SELECTs, and never use
  `train_model.py` without `--export-only`: it would write a model bundle.
- `lgbm_recipe` uses computed ELO, while the app's no-price blend uses
  TennisAbstract ELO. Study A measures the recipe, not the exact live number. Say
  so in the write-up.
- Credit Valuebetennis (CC BY 4.0) in the CLI header.
- Write results in terms of the rules. Development numbers are not evidence.
- No em dashes, no `Any`, `X | None` in new code, comments only for the why.

## Results

- **Pre-registration:** `b55d6137` (2026-12-25), before any arm was fitted
  or scored. No verdict yet.
