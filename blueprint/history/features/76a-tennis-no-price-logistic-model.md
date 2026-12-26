# Feature: Tennis no-price logistic model

**From build-plan:** feature 76a
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/tennis-no-price-logistic-model`

## Goal

Serve a logistic regression in place of the v6 LightGBM model for ATP and WTA
matches. Feature 75 found it as good as a retrained LightGBM on 8,048 matches
from 2026 (-0.0007 +/- 0.0007 log loss, margin 0.005), and the served v6 files
were trained on a ranking input that leaks later results.

This changes live win probabilities only where a match has no two-sided price:
353 of 1,340 settled 2026 ATP and WTA matches (26%). `ensemble-v3` gives this
input no weight when a price exists, so priced win probabilities stay the same.

## Plan lines

Added under 75 in `blueprint/build-plan.md`:

- **76. Tennis logistic model** - replace LightGBM for tennis matches with no price
  - **76a. Serve the logistic model** - this spec
  - **76b. Remove LightGBM** - drop the package, the old model files, the training
    code and the 75 arms that need it, after 76a has run live without a rollback

The split keeps v6 one revert away while 76a settles in.

## Decisions to review

| # | Decision | Why |
|---|---|---|
| D1 | **Serve 75's recipe unchanged:** the same 12 ATP and 13 WTA inputs, no ranking, `C = 1.0`, no intercept, a missing input read as no difference. | It is what was tested. Any tuning would be a new, unscored model. |
| D2 | **Fit on all completed ATP and WTA matches up to a fixed cutoff date**, 2026 included, from one new read-only export. | 2026 has been scored, so holding it back protects nothing. The refit itself has no held-out score, and the docs must say so. |
| D3 | **Fit after the split-player merge**, if you approve that merge. | It changes match history, and so the inputs. Fitting first would mean fitting twice. |
| D4 | **New version `ensemble-v3+logit-v1`** for ATP and WTA. Challenger stays `ensemble-v3+lgbm-none`. | Stored predictions must say which model made them. Renaming Challenger would interrupt a check that has 110 of its 400 matches. |
| D5 | **Restart the ELO source experiment as v5.** | It pins all three version strings and stops for every group when one changes. See below. |
| D6 | **Restart only the ATP+WTA slice of the shrinkage check (66a)** at the new version, recorded as amendment A3. The rule, floors and gate stay the same. | It has 1 affected match so far. |
| D7 | **`/tennis/model` opens on the new version from day one**, with nothing settled at first. The v6 record stays in its version list. | The page marks its default version as the served one, so leaving it on v6 would be wrong. The API already lists a served version with no settled matches. |
| D8 | **No shadow run of v6 beside the new model.** | 75 already compared the two recipes, and a few hundred live matches could not separate them. |

## Effect on the running experiments

Counts read on 2026-12-26, with no result read:

| Experiment | Progress | Effect of 76a |
|---|---|---|
| ELO source v4, ATP | 8 of 300 matches | restarts at 0 |
| ELO source v4, ATP Challenger | 34 of 300 | restarts at 0 |
| ELO source v4, WTA | 0 of 300 | none to lose |
| Shrinkage, ATP+WTA | 1 of 400 | restarts at 0 |
| Shrinkage, Challenger | 110 of 400 | **keeps going** |

The ELO experiment compares priced matches only, so its forecasts do not depend on
this model. It still pins the version, and past identity changes were handled by a
new experiment version (v1 to v4), so this follows that precedent rather than
loosening the pin. A new version needs a small migration, as v4 did (`0058`). The cost is lowest now, before the 2027 season adds matches.

## In scope

- A fit command, two small coefficient files, and the registry serving them.
- An exact comparison of the served inputs with the training inputs.
- The version string, the experiment restarts, web labels, docs, the interview guide.

## Out of scope

- Removing `lightgbm`, `joblib`, v4 to v6 files or training code (76b). **Both
  security alerts stay open until 76b.** GitHub lists no patched LightGBM version,
  and one alert is on `requirements.txt`, so moving the package there would not
  clear it.
- Changing `ensemble-v3`, its weights, the priced blend, or Challenger predictions.
- Any new score on 2026. Both 75 verdict runs are spent.

## Build steps

Each step stops for review.

- [x] **1. Coefficient file and loader.** Move `logistic_matrix` and its centered
  inputs from the 75 arms into `app/core/`, so testing and serving share one
  function, and point the arms at it. Define `logit_tennis_v1_{atp,wta}.json`:
  ordered inputs, coefficients, `C`, row count, fit window, export SHA-256.
  `.gitignore` drops `api/models/*.json`, so add an exception.
  **Done when** tests written first show: swapping players gives exactly `1 - p`;
  a missing input, head-to-head included, equals no difference; a file with
  unknown, repeated or missing inputs, a non-finite number, or under 5,000 rows is
  refused; and the 75 arm tests still pass.
- [x] **2. Input check.** A read-only command builds each completed match's inputs
  through `asof_features` and `build_features`, and through the training export, from
  one read of the database, then compares them. Serving reads history with no lower
  date limit, which the coding standards rule out for a validated model, so report
  the earliest match and add a named lower bound to both paths.
  **Done when** every input matches within 1e-9 for all matches, or each difference
  is explained and fixed. A test on made-up matches covers the same comparison.
  **Needs a yes:** one read-only run on the shared database.
- [x] **3. Fit.** Export once, fix the cutoff, fit both tours, write the files.
  Compare with the 75 fit (through 2025): list both sets of coefficients and how far
  probabilities move. No log loss is printed.
  **Done when** a second fit gives identical files and any coefficient that changed
  sign is shown to you. **Needs a yes:** one read-only export, after D3 is settled.
- [x] **4. Serve it.** `ModelRegistry` loads the logistic files for ATP and WTA and
  no longer imports LightGBM. Rename `predict_lgbm` and `get_lgbm_version` to
  model-neutral names. A missing or refused file means no model number and the
  existing `ml_missing` flag, never a fall back to v6.
  **Added, approved 2026-12-26:** also no model number when either player has no computed ELO
  (5% of ATP and 6% of WTA matches). 75 left those matches out of every fit and
  score, so the model is untested there.
  **Done when** tests show priced win probabilities unchanged, Challenger output and
  version unchanged, no-price ATP and WTA using the new model, and API startup not
  importing `lightgbm`.
- [x] **5. Experiments and grading.** Add experiment v5 as inactive, with its
  migration. Update the 66a pin with amendment A3 so the ATP+WTA slice starts the
  first full UTC day after the first `logit-v1` shadow row. Move the grading default
  to `logit-v1`.
  **Done when** tests show the Challenger slice's start and count unchanged, v4 pairs
  kept in the database but never counted in v5, and the grading endpoint answering
  for a version with nothing settled.
- [x] **6. Web labels.** The match page's component row says "Logistic" or "LightGBM"
  from the prediction's own version, and `/tennis/model` does the same.
  **Done when** `web/src/utils` tests cover both versions and a missing one, and both
  pages are checked in the browser, `/tennis/model` with nothing settled included.
- [x] **7. Preview, docs, Verify.** Run one slate both ways without storing anything
  and list what changed. Update `docs/commands.md`, `AGENTS.md`, `docs/glossary.md`
  and the local interview guide.
  **Done when** only no-price ATP and WTA matches changed and Verify passes.

## Rollout, after merge

Each needs its own yes.

1. Done: migration `0062` (experiment v5, from #101) was applied on 2026-12-26 in the
   session that built it.
2. Push `master`. The API and the daily predictions job both pick up the new model.
3. After the next predictions run, confirm ATP and WTA rows carry `logit-v1`,
   Challenger rows still say `lgbm-none`, and the 66a counts look right.
4. Activate ELO experiment v5 in its own commit, as v4 was. The owner decided on
   2026-12-26 that it stays off until this feature ships.

**Rollback:** revert the feature commit and push. v6 files stay until 76b. Rows
already stored keep their own version. The ELO experiment would stop again and the
66a slice would be interrupted.

## Risks

- **Not the exact live setup.** 75 used an ELO computed from match results as the
  partner forecast. Live uses the stored TennisAbstract ELO at the same weights
  (0.35 and 0.40 ATP, 0.40 and 0.45 WTA). The size of the gain may differ.
- **Never compared with the served v6 files.** The evidence is against a retrained
  LightGBM without the leaked ranking.
- **Knock-on numbers.** The win probability also feeds expected games in
  `best_picks.py` and `bankroll_builder.py`, so some picks on no-price matches can
  move. Step 7 lists them.
- **No new edge claimed.** This is a simpler model that is as good. It is not a
  reason to bet no-price matches.

## Open questions

1. Is restarting the ELO experiment (42 stored comparisons) acceptable? The
   alternative is to wait for it to finish, which has no date yet.
2. Should the fit wait for the split-player merge (D3), or go ahead without it?

## Results

### Step 2 input check (2026-12-26, one read-only run, no result read out)

`python -m app.backtest.tennis_input_check`, on 32,918 completed ATP and WTA matches:

- **Found:** 30,384 matches (92%) had a different input. Nearly all were the two
  computed ELO gaps, by a median of 0.2 points (95% under 2.2, largest 20). Streak
  and recent win rate differed for a few hundred.
- **Cause:** serving read the match history by date only, so same-day matches came
  back in no fixed order, and the ELO depends on order. The export orders by date,
  then id.
- **Fix:** `get_completed_results` now orders by date, then id. The same saved read,
  put in that order, has **0 differences** on both tours. The live query itself was
  not run again on the shared database; SQL tests cover it.
- **Lower bound:** the earliest stored result is 2023-01-01. `HISTORY_START` now holds
  both reads to that date, which drops nothing today.
- **One match keeps a different copy** (70619 in training, 70612 served). It is the
  same day and winner, so no input changes.
- The fix also reaches the served v6 model until step 4 replaces it. Only no-price
  probabilities can move, slightly.
- The player merge changed this read from the 75 export, as D3 expected.

### Step 3 fit (2026-12-26, no score read out)

- **Export:** one read-only run after the player merge and the Dedura id fix.
  `export-76a.csv`, 32,918 matches, 2023-01-01 to 2026-12-13, SHA-256
  `40a57b197fe0cb1f6150e8f7e1b78e05f8f2b3fed0c4a6444c045e06e76e14ce`. It has 85 fewer
  matches than 75's export and none that are new, as the player merge would cause.
- **Cutoff:** 2026-12-25. **Rows:** 15,723 ATP and 15,403 WTA, with 75's rule that both
  players need a computed ELO. A second fit gave identical files.

| Compared with 75's fit through 2025 | ATP | WTA |
|---|---:|---:|
| Mean change in the model's 2026 probabilities | 0.8 points | 0.9 points |
| 95% changed by less than | 2.0 | 2.4 |
| Largest change | 4.0 | 5.8 |
| Coefficients that changed sign | none | the 2 head-to-head inputs |

Both WTA head-to-head effects are close to zero in either fit (at most 0.03 in log
odds for a typical gap, against 0.65 for the ELO gap). These changes are before the
blend with ELO, which roughly halves them.

Model file SHA-256: ATP `4cb43a002a9091e0728da93a3079c5aa61b1e2734e62e7f29bc86d3353eeaa54`,
WTA `a0abb6ca149fd89b9fc63e178dda9771ad321a89363cf505c70ca3256357d007`.

### Step 4 serving (2026-12-26)

900 stored matches scored by the old and the new registry through the served blend,
with made-up prices and the computed ELO standing in for the stored one:

- **Priced ATP and WTA:** win probability and weights identical on all 900.
- **Challenger:** everything identical on all 900, version still `ensemble-v3+lgbm-none`.
- **No price, ATP and WTA:** the win probability moved by 3.0 points on average for
  ATP and 3.6 for WTA, up to 18 and 21. This compares two models, not accuracy.
- **No computed ELO (49 of the 900):** no model number and an `ml_missing` flag, on priced
  matches too, where only the shown model number and the flag change.

`lightgbm` and `joblib` can be blocked and the API and its models still start. ELO
experiment v4 now refuses to accrue, as D5 expects, until v5 (step 5).

### Step 5 experiments and grading (2026-12-26)

- **ELO experiment v5 came from `master`, not from here.** #101 closed v4 and added v5
  the same day, inactive, to rate Challenger-labelled players. No v5 row exists, so
  this feature re-pinned v5 to `logit-v1` for ATP and WTA instead of opening a v6. It
  adds no migration; v5 uses `0062`, already applied. The v5 spec is archived in
  `blueprint/history/fixes/tennis-elo-v5-challenger-links.md`.
- **Order matters:** activate v5 only after 76a is live. Activated earlier, it would
  stop on the pin guard at the 76a deploy.
- **Shrinkage check:** A3 is recorded in the 66a spec. ATP+WTA waits for its first
  `logit-v1` shadow row. Challenger's start and count come out identical before and
  after the restart in a test.
- **Grading:** `/tennis/model` defaults to `ensemble-v3+logit-v1` and answers with
  nothing settled; v6 stays in the version list.

### Step 6 web labels (2026-12-26)

- The match page and `/tennis/model` name the model from the prediction's own version:
  "Logistic" for `logit-*`, "LightGBM" for `lgbm-v*`, "ML model" when none is named.
- **API change:** the match detail response sent no version for live predictions. It now
  sends the version being served, so an upcoming match can be labeled.
- Checked in the browser on public responses, with the version changed on one finished
  match and the unsettled `logit-v1` record made up. No upcoming match existed to view;
  the live version is covered by an API test.

### Step 7 preview and docs (2026-12-26)

One read-only run, 2026-11-07, 31 finished matches, both models on the same inputs.
Nothing was stored and no result was compared.

| Matches | n | Win probability changed | Mean / largest move (points) |
| --- | --- | --- | --- |
| ATP, no price | 7 | 7 | 2.9 / 11.7 |
| WTA, no price | 2 | 2 | 1.5 / 2.3 |
| ATP and WTA, priced | 5 | 0 | 0 |
| Challenger | 17 | 0 | 0 |

No favorite changed. One priced ATP match loses its model number because a player has
no computed ELO.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":14742,"specSha256":"c43bc396e41f5713809061177ae8ba884f73bd053dc6bc5cb2fd5e4dc0473ad0","branch":"refs/heads/feature/tennis-no-price-logistic-model","head":"bde7061a55e38855be1bf4f436eac29dafcf2d2a","baseRef":"refs/heads/master","baseCommit":"5074eb1a037e95df1c01ef5f5a27933450eb1efc","sourceTree":"287d4fd12258b83dd46e534300517e61649a59d5","landing":"local-merge","absentOptional":[]} -->

## Landing note

The same commit archives two fix specs that `master` still held as current:
`tennis-elo-v5-challenger-links.md` and `tennis-box-scores-challenger.md`. The first has
one step open: activating v5.

## Try it now

From `api/` with the venv active:

```text
python -m pytest tests/test_tennis_logit.py tests/test_tennis_logit_registry.py
```

- **Expect:** the tests pass.
- **After the push and the next predictions run:** open an upcoming ATP or WTA match. The
  component table names the model "Logistic".
- **Wrong:** "LightGBM" on a new prediction, or a changed number on a Challenger match.
