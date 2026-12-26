# Feature: Tennis model comparison

**From build-plan:** feature 75
**Build attempt:** 1
**Status:** verified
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
- **Amendment (approved 2026-12-25, before any 2026 score):** neither arm uses
  `d_rank_log`, because the stored rankings are later ones (see Step 4 under
  Results). The windows, grids and pass marks are unchanged.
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
For Study A, also the same comparisons without March to May 2026 (see Results).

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

- [x] **Step 3 - Inputs and counts.** Add
  `app/backtest/tennis_model_comparison.py` with:
  - Study A rows read from the exported CSV
  - Study B rows from `load_valuebetennis` and `build_cases`, with form and
    head-to-head added from `HistoryIndex`, strictly before each match date
  - `--count`, the default mode, which prints rows per window, tour and exclusion
    reason, and never prints or tallies a winner
  - a read-only count of settled 2026 ATP and WTA predictions stored without a
    market price, by tour, to show how often v6 matters

  Then run the export once from `api/`:
  `python train_model.py --export-only --csv data/tennis-model-comparison/export-best-copy-ranked.csv`.
  Add that folder to `.gitignore`. Record its SHA-256 and the six Valuebetennis
  hashes.

  *Done when:*
  - a test changes a match's own result and same-day results, and that match's
    inputs do not change
  - a test shows that each input is mirrored correctly when players swap
  - a test shows `--count` output is the same with every winner flipped
  - the live counts and hashes are recorded under Results

- [x] **Step 4 - Arms and development runs.** Add the five arms, `--dev-a` and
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

- [x] **Step 5 - Verdict runs, once each.** Add `--verdict-a` and `--verdict-b`.
  Each requires `--confirm-read-2026`. Both refuse to run when an input hash
  differs, when the settings do not match the committed ones, or when `api/app`
  has uncommitted changes. `--verdict-b` also refuses when no arm passed its gate.
  **Each real run needs a separate yes in chat.**
  The clean check also covers `api/models/` and `api/train_model.py`. A run also
  refuses when its result file exists: each run saves its output to
  `api/data/tennis-model-comparison/verdict-a.txt` or `verdict-b.txt` before
  printing it, so neither can be repeated by accident.

  *Done when:*
  - tests cover every refusal
  - each approved run is made once, and its full output, date and commit are
    recorded under Results
  - a table states each rule's result and the follow-up from `follow_up`

- [x] **Step 6 - Write-up.** Add the commands, data sources, read history and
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
| `api/tests/test_tennis_model_comparison.py`, `test_tennis_model_comparison_inputs.py`, `test_offset_logistic.py` | new |
| `api/app/backtest/tennis_model_verdicts.py`, `api/tests/test_tennis_model_verdicts.py` | new: the one-time 2026 runs and their refusals |
| `api/app/core/tennis_match_repeats.py`, `api/tests/test_tennis_match_repeats.py` | new: which stored copy of a match counts |
| `api/train_model.py` | export only: drop repeated copies, add player ids |
| `.gitignore`, `docs/commands.md`, `blueprint/build-plan.md` | one entry each |

**Reused, not copied:** `load_valuebetennis`, `build_cases` and `exclusion`
(26c); `paired_loss_difference`, `score_component` and `calibration_bins`;
`HistoryIndex` and `EloIndex`; `hand_set_blend`; and `train_model.py`'s export
and mirroring.

## Data / contracts

- No schema change, no stored row, no new dependency.
- **Inputs, Study A:** v6's features without the five scraped-ELO ones.
- **Inputs, Study B:** computed ELO (overall and surface), experience, rest days,
  matches in 10 and 30 days, streak, win rates and head-to-head. The LightGBM arm
  also gets tour, surface, Grand Slam, Masters, round code and `best_of`.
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

### Step 3 counts (2026-12-25, no result read out)

| Study A window | ATP scored | WTA scored | ATP missing ELO | WTA missing ELO |
|---|---:|---:|---:|---:|
| Fit, through 2024 | 7,858 | 7,485 | 653 | 683 |
| Development, 2025 | 3,963 | 3,832 | 113 | 131 |
| Verdict, 2026 | 3,939 | 4,109 | 75 | 162 |

| Study B season | ATP scored | WTA scored |
|---|---:|---:|
| 2022 | 1,706 | 1,561 |
| 2023 | 2,327 | 2,149 |
| 2024 | 1,792 | 1,673 |
| 2025 | 2,096 | 2,031 |
| 2026 | 1,311 | 1,314 |

**How often LightGBM can matter:** of 1,340 settled 2026 ATP and WTA matches with
a pre-start prediction, 353 (26%) had no two-sided moneyline when last predicted
(ATP 208 of 636, WTA 145 of 704). LightGBM had a number for all 353.

**Input SHA-256**

| File | SHA-256 |
|---|---|
| `export-best-copy-ranked.csv` (33,003 rows, 2023-01-01 to 2026-12-13) | `33961ef4afb326d3657accf193c876399710a5c0319004ee45cd68f24231a7ef` |
| `export-best-copy.csv` (third export, **superseded, never fit**) | `a10b63ab072791f728eea7d827dc1005d91e846cd8aa5c33cf8f6fe0f72eaa9c` |
| `export-no-repeats.csv` (second export, **superseded, never fit**) | `ca3ef786f791325be7e606aa3c362d62b3d767703bde273e9147156d845957fe` |
| `export.csv` (first export, **superseded, never fit**) | `3c66b1b984d796196c2a7ccee0d7436158aee9dd7582974352081cb2a46d7242` |
| Valuebetennis 2021 | `818f722eecdfdfd4f7c1f0020623334755b44678a7a931888fa27e2005d51d34` |
| Valuebetennis 2022 | `649b349712bbb975bfa5df4229345df44d67309e22bf281496bae5f064212ca8` |
| Valuebetennis 2023 | `667cd498423a13c05634c42b43c4238803d2356f5b1999d4db3910eaaa98e882` |
| Valuebetennis 2024 | `19e6252a8019b85afa69c75ab812a96649a1e2dd76db6a947dfc46f4064c1eab` |
| Valuebetennis 2025 | `08204555cfb8cf0b6dac600bbdc57e109813671aecdc70c39830b636c1d62b3a` |
| Valuebetennis 2026 | `985a861542c83c31e5b5edea297e2e953699f5a9e17d1c7e134118d8fc8a817c` |

### Repeated matches in the export (Study A)

- **Found:** the first export held 1,229 matches from 2026 that repeat the same
  two players within one day (271 same day, 958 a day later), nearly all from
  March to May, and 19 from 2023. A copy dated a day later has the match's own
  result in its inputs. No model was fitted or scored on that file.
- **First fix, replaced:** keeping the earlier-dated copy. Of its 1,247 pairs, the
  kept copy had a finished score in 662 and the dropped one in 1,050; 19 pairs
  disagreed on the winner and 81 on the surface; and 5 were real rematches. No
  model was fitted on that export either.
- **Current rule (approved 2026-12-25):** two rows are one match when the same
  players start within 12 hours. The copy with a finished score is kept, then the
  lowest id (`app/core/tennis_match_repeats.py`). `train_model.py --export-only`
  applies it to the rows and to the history behind every input. It dropped 1,246
  matches and kept all 5 rematches. The CLI refuses an export that still holds a
  repeat.
- **Rankings (approved 2026-12-25):** the kept copies often lack them, which left
  `d_rank_log` missing in 25.8% of 2026 rows. A missing rank is now taken from the
  same player in the dropped copy. That filled 1,214 rows, replaced none and
  changed no other column. 11.2% of 2026 rows still have no value (34% in April).
- The live app's rule (`not_a_repeat`, merged to `master` in #96) uses the same
  12-hour window and favors the same feed.
- **Still there, a known limit:** a name-similarity check found 99 more likely
  repeats in 2026, a few of them real, separate matches. They sit behind
  duplicate player records, such as `Roberto Bautista Agut` and
  `Roberto Bautista-Agut`. That is about 1% of the verdict rows, and every arm
  sees the same rows, so fuzzy name matching was not added. The context run
  without March to May shows whether it matters.
- Study B is not affected: its files hold 2 repeats across all seasons.
- These checks were read-only and selected no winner or score.

### Step 4 development (2026-12-25, no 2026 match fitted or scored)

Development numbers choose settings. They are not evidence.

**Study A: the stored rankings are not point in time, so they were dropped.** In 4,275
meetings of the same two players through 2025, the ranking gap was unchanged from
their previous meeting in all but one, even a year or more apart. It starts to move
only in late August 2026, so matches before then carry a later ranking, which
already reflects their results. That covers the fit and development windows and
about two thirds of the 2026 window. No other input is frozen this way, except the
age gap, which should be.

| 2025 log loss, no-price forecast | ATP | WTA | Pooled minus ELO |
|---|---:|---:|---:|
| ELO alone | 0.6599 | 0.6522 | |
| LightGBM, leaked ranking | 0.6324 | 0.6229 | -0.0284 +/- 0.0018 |
| Logistic, leaked ranking | 0.6323 | 0.6216 | -0.0291 +/- 0.0019 |
| **LightGBM, no ranking (used)** | 0.6388 | 0.6309 | -0.0212 +/- 0.0017 |
| **Logistic, no ranking (used)** | 0.6385 | 0.6288 | -0.0224 +/- 0.0018 |

Logistic minus LightGBM, pooled: -0.0007 +/- 0.0007 with the leaked ranking and
-0.0012 +/- 0.0009 without it. C = 1 is chosen on both tours either way.
The saved settings are from the run with no ranking, and a second run matched it.
The served v6 models were trained with the leaked ranking; that is out of scope here.

**Study B** (folds 2023 to 2025, n = 12,068, close log loss 0.5858):

| Arm | Chosen | Minus the close | 2023 | 2024 | 2025 | Gate |
|---|---|---:|---:|---:|---:|---|
| Market logistic | C = 0.001 | +0.0000 +/- 0.0002 | -0.0002 | -0.0001 | +0.0004 | failed |
| Market LightGBM | 4 leaves, 100 rounds | -0.0002 +/- 0.0003 | -0.0008 | -0.0002 | +0.0005 | passed |

The gate asks only for a mean below zero. The pass is inside one standard error,
is the best of eight settings, and was behind the close in 2025.

### Step 5 Study A verdict (2026-12-25, commit `a9258db6`, scored once)

| Rule | Difference, n = 8,048 | Result |
|---|---:|---|
| A1, LightGBM helps | -0.0186 +/- 0.0016 | passes |
| A2, logistic helps | -0.0193 +/- 0.0016 | passes |
| A3, logistic is as good (margin 0.005) | -0.0007 +/- 0.0007 | passes |

**Follow-up from the decision table:** replace LightGBM with the logistic model for
no-price matches. Study B does not change this. That needs its own spec and
approval. Nothing served has changed.

- Logistic is shown to be as good, not better.
- Both arms were retrained without the ranking input. The served v6 files, which
  use it, were not scored.
- A pass on 2026 makes a candidate, not an adoption (see holdout honesty).
- Leaving out March to May gives the same picture, so the remaining repeats do not
  drive the result.

Output file SHA-256
`e3368f4c285c33e822bce06352ec1aeec28aec435333c9a4935bb9e528344b19`. In full:

```text
Tennis model comparison (75) - VERDICT, Study A, 2026 scored once
  commit a9258db67e61cfeae7805921c3a08680684c9e40
  settings {"logistic_c": {"ATP": 1.0, "WTA": 1.0}}
  Study B data: Valuebetennis open data (valuebetennis.com), CC BY 4.0.

Study A, no price: 2026, ATP+WTA, n=8048 (log loss, negative favors the first)
  A1 LightGBM helps       -0.0186 +/- 0.0016  PASS
  A2 logistic helps       -0.0193 +/- 0.0016  PASS
  A3 logistic is as good  -0.0007 +/- 0.0007  PASS
  Follow-up: replace LightGBM with logistic

Context only, never decisive
  group         n                  elo LL / Brier                 lgbm LL / Brier             logistic LL / Brier
  ATP+WTA    8048                 0.6399 / 0.2247                 0.6213 / 0.2167                 0.6206 / 0.2164
  ATP        3939                 0.6380 / 0.2238                 0.6219 / 0.2168                 0.6199 / 0.2161
  WTA        4109                 0.6417 / 0.2255                 0.6208 / 0.2165                 0.6213 / 0.2167
  ATP, n=3939
    lgbm - elo       -0.0162 +/- 0.0023
    logistic - elo   -0.0181 +/- 0.0023
    logistic - lgbm  -0.0020 +/- 0.0010
  WTA, n=4109
    lgbm - elo       -0.0209 +/- 0.0023
    logistic - elo   -0.0204 +/- 0.0024
    logistic - lgbm  +0.0005 +/- 0.0010
  without March to May, n=5367
    lgbm - elo       -0.0186 +/- 0.0020
    logistic - elo   -0.0192 +/- 0.0019
    logistic - lgbm  -0.0006 +/- 0.0009
Calibration (bin, mean predicted / actual p1 win rate)
  elo: 0.0-0.1 0.07/0.11 (n=71)  0.1-0.2 0.16/0.23 (n=354)  0.2-0.3 0.25/0.36 (n=733)  0.3-0.4 0.35/0.40 (n=1144)  0.4-0.5 0.45/0.49 (n=1318)  0.5-0.6 0.55/0.56 (n=1466)  0.6-0.7 0.65/0.63 (n=1218)  0.7-0.8 0.75/0.71 (n=953)  0.8-0.9 0.84/0.80 (n=591)  0.9-1.0 0.93/0.90 (n=200)
  lgbm: 0.0-0.1 0.08/0.11 (n=38)  0.1-0.2 0.16/0.12 (n=182)  0.2-0.3 0.26/0.27 (n=572)  0.3-0.4 0.35/0.38 (n=1103)  0.4-0.5 0.45/0.46 (n=1644)  0.5-0.6 0.55/0.57 (n=1751)  0.6-0.7 0.65/0.65 (n=1320)  0.7-0.8 0.75/0.78 (n=912)  0.8-0.9 0.84/0.84 (n=389)  0.9-1.0 0.92/0.94 (n=137)
  logistic: 0.0-0.1 0.07/0.14 (n=29)  0.1-0.2 0.16/0.13 (n=229)  0.2-0.3 0.26/0.30 (n=655)  0.3-0.4 0.35/0.37 (n=1126)  0.4-0.5 0.45/0.47 (n=1503)  0.5-0.6 0.55/0.58 (n=1573)  0.6-0.7 0.65/0.64 (n=1343)  0.7-0.8 0.75/0.76 (n=977)  0.8-0.9 0.84/0.84 (n=499)  0.9-1.0 0.93/0.94 (n=114)
```

### Step 5 Study B verdict (2026-12-25, commit `e1a48909`, scored once)

| Arm | Minus the close, n = 2,625 | Result |
|---|---:|---|
| Market LightGBM | -0.0007 +/- 0.0006 | not shown to beat the close |
| Market logistic | not scored | failed its development gate |

**Combined follow-up from `follow_up`:** replace LightGBM with logistic; no 2027
shadow.

- Beating the close needed a lead of more than 2.24 standard errors. This is
  about 1.2, so a small real edge is neither shown nor ruled out.
- The WTA split (-0.0015 +/- 0.0008) and the +3.1% ROI on 72 bets are context.
  Neither was a registered test, so neither is evidence of an edge.

Output file SHA-256
`0b14ef42fe847aaf174694831a22a1c047a40a4c72d9554538c146f02c9ffe1f`. In full:

```text
Tennis model comparison (75) - VERDICT, Study B, 2026 scored once
  commit e1a489094ca8e6784cf3c851a5d6f15fec96d89d
  settings {"candidates": ["market_lgbm"], "market_lgbm": {"leaves": 4, "rounds": 100}, "market_logistic": {"c": 0.001}}
  Study B data: Valuebetennis open data (valuebetennis.com), CC BY 4.0.

Study B, against the close: 2026, ATP+WTA, n=2625 (log loss, negative beats the close)
  market_lgbm: not shown to beat the close  -0.0007 +/- 0.0006

Context only, never decisive
  group         n                close LL / Brier            served_v3 LL / Brier          market_lgbm LL / Brier
  ATP+WTA    2625                 0.5878 / 0.2023                 0.5887 / 0.2028                 0.5871 / 0.2021
  ATP        1311                 0.5877 / 0.2017                 0.5867 / 0.2013                 0.5877 / 0.2017
  WTA        1314                 0.5879 / 0.2029                 0.5907 / 0.2043                 0.5865 / 0.2024
  ATP market_lgbm - close +0.0001 +/- 0.0008
  WTA market_lgbm - close -0.0015 +/- 0.0008
Calibration (bin, mean predicted / actual p1 win rate)
  close: 0.0-0.1 0.06/0.04 (n=51)  0.1-0.2 0.16/0.11 (n=143)  0.2-0.3 0.25/0.24 (n=273)  0.3-0.4 0.35/0.34 (n=391)  0.4-0.5 0.45/0.46 (n=435)  0.5-0.6 0.56/0.55 (n=431)  0.6-0.7 0.65/0.67 (n=389)  0.7-0.8 0.75/0.75 (n=297)  0.8-0.9 0.84/0.87 (n=158)  0.9-1.0 0.93/0.93 (n=57)
  market_lgbm: 0.0-0.1 0.06/0.04 (n=57)  0.1-0.2 0.16/0.12 (n=152)  0.2-0.3 0.25/0.24 (n=272)  0.3-0.4 0.35/0.36 (n=388)  0.4-0.5 0.45/0.45 (n=433)  0.5-0.6 0.56/0.55 (n=424)  0.6-0.7 0.65/0.66 (n=394)  0.7-0.8 0.75/0.75 (n=279)  0.8-0.9 0.85/0.87 (n=168)  0.9-1.0 0.93/0.95 (n=58)
Flat stakes at the close, market_lgbm, 3+ points: bets 72  units +2.21  ROI +3.1%
```

### Known limit: 2026 price-file scores (Study B)

26c's rule drops 38.2% of priced 2026 main-draw matches as not completed,
against 13% to 19% in 2022-2025, mostly because the last set's score is cut short.
Among the best-of-3 matches kept, 36.2% went to three sets, against 35% to 36% in
earlier seasons, so there is no sign of a tilt toward easy wins. The rule stays
as registered.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":29431,"specSha256":"61e088124fc9d205c10a6bc1e38870bf81ec34a209703546e58c3018b6f9693a","branch":"refs/heads/feature/tennis-model-comparison","head":"9d6f07081ce93a004c1b59e60435a87a4aff0278","baseRef":"refs/heads/master","baseCommit":"c7cf306c0e01fe649306c40122b703e9b4b33342","sourceTree":"94a039a03eb8a8365bb7cf32a2c8ea0471e4b7b4","landing":"local-merge","absentOptional":[]} -->

## Landing note

Landed by fast-forward, not squash, so the pre-registration commit `b55d6137`
stays in `master` as proof that the rules came first.

## Try it now

From `api/` with the venv active:

```text
python -m pytest tests/test_tennis_model_comparison.py tests/test_tennis_model_verdicts.py
python -m app.backtest.tennis_model_comparison --verdict-a
```

- **Expect:** the tests pass, and the second command prints
  `Refused, nothing scored`.
- **Wrong:** any scores. Never add `--confirm-read-2026`: both runs are spent.
