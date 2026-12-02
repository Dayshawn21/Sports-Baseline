# Feature: Soccer team-strength backtest

**From build-plan:** feature 23e
**Build attempt:** 1
**Status:** verified - all steps done 2026-12-02 (Step 6 skipped by the rule); verdict `no candidate`; Verify passed; invariants review clean; ready for `/complete` (merge `--ff-only`)
**Branch:** `feature/soccer-team-strength-backtest`
**Worktree:** `.claude/worktrees/sharp-elbakyan-f84efc` (cut from `master` at
`c099edc9`, which holds 23a to 23d)
**Pre-registration commit:** `632f6574c742fe4afff7415c0b221ad0d00d0d0d` (Step 1; rule, seasons, grid and gates, before any loader or scoring code)
**Freeze commit:** `9c585c6ca87b4f79a9521de5cdf657a33920613c` (Step 5; pick, weights and the failed development gate)

## Goal

Find out, under a rule fixed in its own commit before any match is scored,
whether a goal-based team rating adds information to Pinnacle's closing
home/draw/away price in the five leagues. The rating produces three-way
probabilities, `outcome_blend.log_linear_pool` blends them with the de-vigged
close using weights fitted on development seasons, and the blend is scored
once against the close alone on a held-out season.

Backtest only. Nothing is stored, served, frozen or shown; no route, page,
table or signal color changes. Soccer edges stay gray whatever the verdict:
an `adopt` here is the evidence a later serving sub-item needs, not a
serving change.

## Seasons (settled here)

From 23a Step 3: football-data.co.uk carries full Pinnacle closing three-way
prices (`PSCH`, `PSCD`, `PSCA`) in all five leagues for 2022-23, 2023-24 and
2024-25 (about 1,750 matches a season), half of 2025-26 (to mid-January 2026)
and none of 2026-27. 23b stored 90-minute results for 2021-22 onward.

| `sport_games.season` | Role | 23e reads it |
|---|---|---|
| 2021 (2021-22) | warm-up: rating inputs only, never scored; the history floor | results only |
| 2022 (2022-23) | development: grid choice and blend-weight fit | results and closing odds |
| 2023 (2023-24) | development: grid choice and blend-weight fit | results and closing odds |
| 2024 (2024-25) | **holdout, scored once**, only with `--holdout` and a separate yes in chat | results and closing odds, in the one holdout run only |
| 2025 (2025-26) | reserved for a later check (half-season Pinnacle coverage) | **no** |
| 2026 (2026-27) | live, pinnodds forward prices | **no** |

This is 23a's suggested split. Two development seasons give the blend fit
about 3,500 matches, and the holdout is the last full Pinnacle season. The
half-season 2025-26 stays unread so a later item can use it for a fresh
check (Open question 1).

## Pre-registered rule (frozen by Step 1; never edited after it)

| | |
|---|---|
| **Version** | `SOCCER_RATING_VERSION = "soccer-rating-v1"` |
| **History floor** | `SOCCER_RATING_FIRST_SEASON = 2021`; every results read passes explicit seasons at or after it |
| **Population** | league matches (`game_type = 'REG'`, `status = 'final'`, both scores) in `eng.1`, `esp.1`, `ger.1`, `ita.1`, `fra.1`, joined to a football-data.co.uk row with all three of `PSCH`, `PSCD`, `PSCA` above 1.0. Every match in a scored season counts; none is dropped for early-season thinness |
| **Market** | the close de-vigged by `devig_n_way(1/PSCH, 1/PSCD, 1/PSCA)`, home, draw, away order (23c's method) |
| **Model** | the rating below, with the grid point picked on development |
| **Candidate** | `log_linear_pool(market, model, a, b)` with `a`, `b` fitted by maximum likelihood on development matches and frozen before the holdout run |
| **Baseline** | the de-vigged close alone |
| **Loss** | three-way log loss, `-log p(actual outcome)`, paired per match |
| **Development gate (decides whether the holdout is read)** | the fitted model weight must satisfy `b - 2 * SE(b) > 0`. Otherwise the verdict is `no candidate`, the holdout is never read, and the item closes |
| **Minimum holdout sample** | 1,000 scored holdout matches; fewer is `insufficient` and no loss is computed |
| **Adoption** | candidate minus baseline, paired three-way log loss over the holdout: `mean + 2 * SE < 0` is `adopt`; otherwise `reject` |
| **Context only, never decisive** | the rating alone against the close, per-league tables, Brier score, calibration by outcome (draw calibration above all), the first five weeks of a season as a slice, flat-stake ROI at the close |

One candidate and one pooled verdict across the five leagues, so 2 SE (40a
used 2.5 only because it tested two candidates). Per-league samples (300 to
380 a season) are too thin to decide on and are context only.

## Rating `soccer-rating-v1` (the model; its grid is frozen by Step 1)

A dynamic Poisson attack and defense rating, updated match by match. Pure
math, standard library plus the installed `numpy`; no optimizer.

- Each team has an attack `att` and a defense `dfn` on the log-goal scale,
  both 0 when the team is first seen in the warm-up season.
- For a match in competition `c` on date `t`: `lambda_home = H_c * exp(att_home - dfn_away)`
  and `lambda_away = A_c * exp(att_away - dfn_home)`, where `H_c` and `A_c`
  are the mean home and away goals of competition `c` over its stored matches
  from the history floor up to (not including) date `t`. Until 50 matches of
  that competition exist (early in the warm-up season), fixed starting means
  `H0 = 1.5` and `A0 = 1.2` are used instead.
- Probabilities: independent Poisson goal counts on a 0 to 10 grid with the
  Dixon-Coles low-score adjustment `tau(rho)` on 0-0, 1-0, 0-1 and 1-1,
  summed into home, draw, away and renormalized to sum to 1.
- After a date's results: for every match that date, with goals `g`,
  `att_home += k * (g_home - lambda_home)`, `dfn_away -= k * (g_home - lambda_home)`,
  `att_away += k * (g_away - lambda_away)`, `dfn_home -= k * (g_away - lambda_away)`
  (the Poisson log-likelihood gradient). All matches on one date are
  predicted before any of that date's results update the ratings, so
  same-day matches never see each other.
- Season start: every team's `att` and `dfn` are multiplied by the carry
  factor `c`. A team with no match in that competition the season before
  (promoted) starts at `att = -p`, `dfn = -p`.
- **Grid (pinned in Step 1):** `k` in {0.02, 0.04, 0.06, 0.08}, carry `c` in
  {0.6, 0.8, 1.0}, promoted offset `p` in {0.0, 0.15, 0.30}, Dixon-Coles
  `rho` in {0.0, -0.05, -0.10}: 108 points. The point with the lowest
  three-way log loss of the rating alone over 2022-23 and 2023-24 is picked;
  ties go to the earlier point in that listed order.

## Decisions for the owner (defaults shown; change before Step 1's commit)

1. **Seasons** as in the table above (develop 2022-23 and 2023-24, hold out
   2024-25, 2025-26 reserved).
2. **The grid values, `H0`/`A0` and the 50-match warm-up**, which are
   reasonable starting values, not tuned ones.
3. **Thresholds:** `b - 2 SE > 0` to read the holdout, 1,000 holdout
   matches, `mean + 2 SE < 0` to adopt.
4. **Merge style.** Step 1's hash (and Step 5's freeze hash) are cited in
   code and in this spec, so `/complete` merges this branch fast-forward
   only (or squash plus a pushed `prereg/23e` tag), never a plain squash.

After Step 1 is committed none of these can change; a change is a new
version and a new pre-registration.

## In scope

- **Step 1 pre-registration**, committed alone before any loader, replay or
  scoring code exists.
- **football-data.co.uk loader** for `E0`, `SP1`, `D1`, `I1`, `F1`, 2022-23
  to 2024-25 (15 keyless files, paced one a second), saved under the
  gitignored `api/data/football-data/`, mapped to ESPN team ids through
  23c's `soccer_team_id`, and joined to stored games.
- **A count mode** with no outcome, probability or loss printed.
- **The rating replay** and **the blend-weight fitter**, pure, tests first.
- **A harness CLI** `python -m app.backtest.soccer_team_strength` with
  `--count`, `--develop` and `--score --holdout`.
- **One development run**, frozen constants in their own commit, then (only
  past the development gate, and only with a separate yes in chat) **one
  holdout run**.
- Docs: `AGENTS.md` Ingest line, `docs/commands.md`, the build-plan record,
  and the local interview guide.

## Out of scope

- Serving, storing or freezing a soccer probability, any route, page, Ask
  Lineform tool, signal color or edge (a later serving sub-item, on `adopt`
  only, and checked forward against pre-kick-off pinnodds prices rather than
  the close).
- Any Neon write or migration. The development and holdout runs read
  `sport_games` and `sport_teams` in a read-only session.
- Any pinnodds, The Odds API or Odds-API.io request.
- Reading 2025-26 or 2026-27 for anything.
- Betfair Exchange or market-average closing columns as a second benchmark
  (23a Step 3 named them as candidates; not needed for this verdict).
- Shots, xG or any other team-stat input (a later version could test one).
- Patching the five La Liga 2022-23 matches ESPN left `scheduled` (23b Open
  question 4). They have no stored score, so they are neither rating inputs
  nor scored; the count mode reports them.
- Republishing the CSVs or their odds columns (23a's terms rule): the data
  folder is gitignored and test fixtures are hand-built.

## Build loop

Build one step at a time, never the whole feature at once.

1. Plan the step before writing code.
2. The AI builds just that step, with its tests.
3. It shows the diff (not full files) with a short summary; you read it.
4. You approve, then choose in `/implement` whether to commit a checkpoint or
   roll straight on. Checkpoints are a per-step choice, never automatic;
   `/complete` makes the real feature commit.

There is no `blueprint/config.json`, so review is per step. Two commits are
**required**, not optional: Step 1's pre-registration and Step 5's freeze,
each with its fixed message, because their hashes are cited.

Steps 1, 3 and 4 add `app/core/` logic: tests first, shown failing before
the code.

## Build steps

- [x] **Step 1 - Pre-register the rule (own commit).** New
  `api/app/core/soccer_rating_backtest.py` holding only: the version, the
  history floor, the season constants (`WARM_UP_SEASON = 2021`,
  `DEVELOPMENT_SEASONS = (2022, 2023)`, `HOLDOUT_SEASON = 2024`), the
  competitions, the grid and its order, `H0`, `A0`, the 50-match warm-up,
  the gates (`MIN_HOLDOUT_MATCHES = 1000`, `GATE_SE = 2.0`), a
  `RatingParams` dataclass, `three_way_log_loss(probs, outcome)`,
  `paired_three_way_difference(candidate, baseline, outcomes)` (mean and SE
  on the `tennis_grading.PairedDifference` pattern), and the verdicts
  `development_gate(b, se_b)` and `soccer_adoption_verdict(diff)` returning
  `no candidate`, `insufficient`, `adopt` or `reject`. No loader, rating,
  fit or scoring. Commit it alone as
  `chore: pre-register the soccer team-strength rule (23e)` and record the
  hash at the top of this spec.
  *Done when:* `tests/test_soccer_rating_backtest.py` (written first, shown
  failing) pins every constant and the grid order, and covers each verdict
  branch, including `b - 2 SE` exactly 0, `mean + 2 SE` exactly 0, and 999 /
  1,000 holdout matches; pytest passes; `git log` shows the commit before any
  later step's code.
- [x] **Step 2 - Closing-odds loader, join and count mode.** New
  `api/app/backtest/soccer_closing_lines.py`: download the 15 files (keyless,
  one a second, `tenacity` retry on transient errors) into
  `api/data/football-data/<season>/<code>.csv` (add the folder to
  `.gitignore`); parse `Div`, `Date`, `HomeTeam`, `AwayTeam`, `FTHG`, `FTAG`,
  `PSCH`, `PSCD`, `PSCA`; map names with `soccer_team_id`; join to stored
  results on `(competition, season, home id, away id)`, which is unique in
  a double round-robin. Results come from the existing
  `soccer_slate.get_final_results(db, seasons)` (every join already filtered
  to `sport = 'soccer'`), always called with explicit seasons at or after
  the floor. `--count` prints, per league and season, file rows, rows with
  all three closing prices, joined rows, unmapped names (listed), unjoined
  rows, stored finals with no closing row, and the five unclosed La Liga
  matches; for 2022 and 2023 only, the number of joined rows whose stored
  score differs from `FTHG`/`FTAG`. For 2024 it prints row and join counts
  only (no score comparison, which waits for the holdout run). No
  probability or loss.
  *Done when:* parser and join tests on hand-built rows pass (a mapped and an
  unmapped name, a missing closing price, a price at or below 1.0, a row with
  no stored game, a duplicate key refused); one `--count` run is recorded
  under Findings with every unmapped name either added to `soccer_names.py`
  with a test or explained, at least 98% of closing rows joined per
  league-season, and zero development score mismatches (or each one listed
  and the step stopped for the owner).
- [x] **Step 3 - Rating replay (pure, test first).** New
  `api/app/core/soccer_rating.py`: competition means with the warm-up rule,
  `expected_goals`, `three_way_probabilities(lambda_home, lambda_away, rho)`,
  the update, the season-start carry and promoted prior, and
  `replay(results, params, scored_seasons) -> list[RatedMatch]` (game key and
  home, draw, away probabilities taken before the match's date is applied).
  *Done when:* tests (shown failing first) cover: probabilities sum to 1;
  `rho = 0` equals plain independent Poisson; equal ratings give a home edge
  only through `H_c > A_c`; one update moves `att` and `dfn` by the stated
  gradient; two matches on one date do not see each other; carry and the
  promoted prior at a season boundary; the warm-up means before 50 matches;
  and no warm-up match is returned as scored.
- [x] **Step 4 - Blend-weight fitter (pure, test first).** Add
  `fit_pool_weights(rows) -> PoolFit` to `soccer_rating_backtest.py`:
  multinomial maximum likelihood of `a` and `b` in `log_linear_pool`, by
  Newton's method with `numpy` (as `tennis_market_blend_fit._newton_logistic`
  does for two outcomes), returning `a`, `b`, their standard errors and n.
  *Done when:* tests (shown failing first) recover known weights from
  synthetic rows drawn from a known pool, return `b` near 0 when the model is
  noise, refuse fewer than 3 rows, and the fitted pool equals
  `log_linear_pool` with the returned weights.
- [x] **Step 5 - Harness CLI, development run and freeze (own commit).** New
  `api/app/backtest/soccer_team_strength.py`: `--count` (Step 2),
  `--develop` and `--score`. Any season outside 2021 to 2023 is refused
  unless `--holdout` is passed, and `--holdout` accepts 2024 only. Every
  report prints the pre-registration hash and the rule text. `--develop`
  replays from 2021, scores the 108 grid points on 2022 and 2023 (rating
  alone), picks the point, fits `a` and `b` on the development matches with
  that point, applies the development gate, and prints the grid table, the
  pick, the fit and in-sample log losses (rating, close, blend) labelled
  IN-SAMPLE. Run it once on Neon in a read-only session, record the output
  under Findings, and freeze the pick and the weights as module constants
  (`SOCCER_RATING_PARAMS`, `SOCCER_POOL_WEIGHTS`, `SOCCER_POOL_FIT_N`).
  Commit as `chore: freeze the soccer rating and blend weights (23e)` and
  record its hash.
  *Done when:* argument and guard tests pass (2021 to 2023 allowed; 2024
  only with `--holdout`; 2025, 2026 and `--holdout` with any other season
  refused); the CLI prints a header and tables for a stub history; the
  development output is recorded; no 2024 result was read (the seasons
  queried are stated); the development-gate verdict is recorded. On
  `no candidate`, Step 6 is skipped and the item closes with that verdict.
- [x] **Step 6 - The one holdout run (skipped: development gate failed, `no candidate`; the holdout was never read)**
  Original step: (separate yes in chat).**
  `--score --holdout --season 2024` loads 2021 to 2024 results and the 2024
  closing rows, first prints the 2024 score mismatches (and stops if more
  than 0.5% of joined rows differ), then replays with the frozen point,
  pools with the frozen weights, and prints n, the paired difference with its
  SE, the verdict and the context tables. Run once; record the full output
  under Findings; then set `HOLDOUT_SPENT = "<date>"` in the core module so
  `--holdout` refuses from then on.
  *Done when:* the verdict and full output are recorded, the holdout read
  count is 1, and the guard test covers the refusal after `HOLDOUT_SPENT`.
- [x] **Step 7 - Docs and the gate.** `AGENTS.md` Ingest line and a
  `docs/commands.md` entry (the three modes, the holdout spent, the data
  folder, no quota cost); the build-plan line records the verdict, hashes
  and archive path; the local interview guide (never staged) describes the
  backtest and its verdict.
  *Done when:* Verify passes and `/invariants-review` is clean.

## Files / areas

- New: `api/app/core/soccer_rating_backtest.py`, `api/app/core/soccer_rating.py`,
  `api/app/backtest/soccer_closing_lines.py`,
  `api/app/backtest/soccer_team_strength.py`,
  `api/tests/test_soccer_rating_backtest.py`, `api/tests/test_soccer_rating.py`,
  `api/tests/test_soccer_closing_lines.py`, `api/tests/test_soccer_team_strength.py`.
- Changed: `.gitignore` (`api/data/football-data/`), `api/app/core/soccer_names.py`
  and its test only if Step 2 finds an unmapped name, `AGENTS.md`,
  `docs/commands.md`, `blueprint/build-plan.md`.
- Reused unchanged: `app/core/outcome_blend.py` (`log_linear_pool`),
  `app/core/odds.py` (`devig_n_way`), `app/core/soccer_names.py`
  (`soccer_team_id`), `app/core/soccer_season.py` (`SOCCER_COMPETITIONS`),
  `app/repositories/soccer_slate.py` (`get_final_results`),
  `app/core/soccer_records.py` (`SoccerResult`).
- Patterns: `app/backtest/tennis_wta125_blend.py` (count mode, decide),
  `app/backtest/tennis_market_blend_fit.py` (Newton fit), `app/backtest/nhl_projections.py`
  (holdout guard, hash in the header), `app/core/tennis_grading.py`
  (`PairedDifference`).

## Data / contracts

- No schema, API, UI or stored-data change. The runs read only.
- football-data.co.uk URL: `https://www.football-data.co.uk/mmz4281/<yyyy>/<code>.csv`
  with `<yyyy>` the two-digit start and end years (`2223`, `2324`, `2425`).
  `Date` is `dd/mm/yyyy` in UK time; the join does not use it.
- Season mapping: file `2223` is `sport_games.season` 2022.
- **Load-bearing for a later serving item:** `soccer-rating-v1`, the frozen
  grid point and weights, and the history floor. Changing any of them is a
  new version with its own pre-registration.

## Testing

Pytest, per the logic-test gate; Steps 1, 3 and 4 test first. Hand-built CSV
rows and results only, never a downloaded file. The development and holdout
runs are the integration evidence, run read-only with `DATABASE_URL` from the
environment, never printed (the selector-loop launcher pattern on Windows).

Baseline Verify at `c099edc9` in this worktree (2026-12-02,
`DATABASE_URL=postgresql://localhost/ci`, the main checkout's venv):
passed. Web typecheck and build, 1,996 web tests in 133 files; 7,024 API
tests.

## Notes for the AI

- **Order is the point.** Step 1 commits before any loader, replay or
  scoring code exists. Never edit its constants afterwards, never fold it
  into another commit. Step 5's freeze commits before Step 6 runs.
- **Holdout discipline.** No 2024 result, score comparison or probability
  before Step 6. Step 2's count for 2024 is row and join counts only. Step 6
  runs once, after a separate yes in chat, and `HOLDOUT_SPENT` closes it.
  2025 and 2026 are never read.
- **History floor.** Every results read passes explicit seasons at or after
  `SOCCER_RATING_FIRST_SEASON`; no call defaults to "every season".
- **Gray stays gray.** No signal color, edge or served value, whatever the
  verdict.
- **Terms.** football-data.co.uk files stay in the gitignored folder; credit
  the site where the results are described; never commit a CSV or paste
  bulk odds into Findings.
- **No quota.** No pinnodds, The Odds API or Odds-API.io call. The 15
  football-data.co.uk downloads are keyless and free.
- **Merge:** fast-forward only (see Decisions for the owner, 4).
- Writing: no em dashes; comment only the why; ask before every commit
  except that the two cited commits' messages are fixed here.
- **Interview guide** (local, untracked): update at Step 7 if present,
  describing the verdict as validated or rejected exactly as recorded.

## Open questions

1. **2025-26 first half.** About 900 matches with Pinnacle closing remain
   after the holdout. Default: reserved and unread by 23e, so a later item
   can use it as a fresh check (for example before serving). Alternative:
   pre-register it now as a second confirmation the blend must also pass.
   Decide before Step 1's commit.

## Findings

Filled in by Steps 1 to 6.

### Step 1 - Pre-registration

Committed alone as `632f6574` on 2026-12-02. `tests/test_soccer_rating_backtest.py`
failed at collection before the module existed, then passed (15 tests). No
loader, replay, fit or scoring code exists at that commit.

### Step 2 - Closing-odds loader, join and count mode

Run 2026-12-02: `python -m app.backtest.soccer_closing_lines --download`
(15 keyless football-data.co.uk files into the gitignored
`api/data/football-data/`, one a second; then one read-only Neon read of
seasons 2022 to 2024 through `get_final_results`). No pinnodds or other
quota call. Holdout 2024 got row and join counts only.

| League | 2022-23 closing rows / joined | 2023-24 | 2024-25 (counts only) |
|---|---|---|---|
| `eng.1` | 380 / 380 | 380 / 380 | 380 / 380 |
| `esp.1` | 380 / 375 | 380 / 380 | 380 / 380 |
| `ger.1` | 306 / 306 | 306 / 306 | 306 / 306 |
| `ita.1` | 380 / 380 | 380 / 380 | 380 / 380 |
| `fra.1` | 380 / 380 | 306 / 306 | 306 / 306 |

- Every row has all three closing prices above 1.0 and every team name maps
  (no unmapped names, so `soccer_names.py` is unchanged).
- No stored final lacks a closing row.
- The only unjoined rows are 23b's five La Liga 2022-23 matches ESPN left
  `scheduled` (Almeria v Betis, Sevilla v Mallorca, Valencia v Ath Bilbao,
  Espanol v Sociedad, Real Madrid v Elche, 11 to 15 February 2023): 375 of
  380 joined, 98.7%, above the 98% bar. They are neither rating inputs nor
  scored, as the spec says.
- **Development score mismatches: 0** in 2022 and 2023 (3,573 joined rows;
  first recorded here as 3,494, an arithmetic slip corrected in Step 5).
- Holdout 2024: 1,752 joined rows with a close, above the 1,000 floor.
- Tests: `tests/test_soccer_closing_lines.py`, 13, shown failing at
  collection first, then passing.

### Step 3 - Rating replay

`app/core/soccer_rating.py`: `TeamRating`, `CompetitionGoals` (starting means
until 50 matches), `expected_goals`, `three_way_probabilities` (numpy score
grid with the Dixon-Coles adjustment), `update`, `season_start`,
`outcome_index` and `replay`. `replay` takes final `REG` matches in the five
competitions, refuses any season before the floor, predicts a whole date
before applying it, and returns `RatedMatch` rows (probabilities, outcome
index and `season_day` for the early-season slice) for the scored seasons
only. `tests/test_soccer_rating.py`: 16, failing at collection first, then
passing. A synthetic 7,400-match replay took 0.07 s, so the 108-point grid
should take seconds, not minutes.

### Step 4 - Blend-weight fitter

`PoolRow`, `PoolFit` and `fit_pool_weights` added to
`soccer_rating_backtest.py` below the pre-registered rule (no line of the
`632f6574` rule changed; the diff against it only adds). Newton's method on
the conditional-logit form of the pool, starting at `a = 1`, `b = 0`, with
the same `1e-6` input floor as `log_linear_pool`; SEs from the inverse
information. `tests/test_soccer_pool_fit.py`: 5, failing at collection first,
then passing: it recovers `a = 1.0`, `b = 0.4` within 3 SE on 20,000
synthetic rows, a noise model gets `b` within 3 SE of 0, the returned
weights beat nearby weights on `log_linear_pool`'s own likelihood, and
fewer than 3 rows or an unknown outcome is refused.

### Step 5 - Harness, development run and freeze

`app/backtest/soccer_team_strength.py` (`--count`, `--develop`, `--score`;
`--holdout` with `--score` and season 2024 only; refused once
`HOLDOUT_SPENT` is set or after a failed development gate).
`tests/test_soccer_team_strength.py`: 20 tests, failing at collection first.
69 tests across the five 23e files pass.

**Development run** (2026-12-02, about 12 s, read-only Neon transaction).
Seasons queried: results 2021, 2022 and 2023; closing files 2022 and 2023.
No 2024 result or closing row was read. 3,573 scored development matches
(the joined rows with a close: 1,821 in 2022-23, 1,752 in 2023-24).

Grid (rating alone, mean three-way log loss): best 0.98378 at `k` 0.02,
carry 1.0, promoted offset 0.30, `rho` -0.10; worst 1.00729 at `k` 0.08,
carry 0.6, offset 0.00, `rho` 0.00. The full 108-row table is reproducible
with `--develop`. The pick sits at a corner of the grid (slowest learning,
full carry, largest promoted penalty, strongest draw adjustment), so the
grid did not bracket the best rating. That is a development observation
only; the grid is frozen for this version.

```
Pick: k 0.02, carry 1.0, promoted offset 0.3, rho -0.1
Fit (n 3573): market weight a 1.1930 (SE 0.1005), model weight b -0.1114 (SE 0.1028)
Development gate b - 2 SE = -0.3171: failed, verdict 'no candidate'; the holdout is never read
IN-SAMPLE: the weights were fitted on these matches, so the losses below are not a verdict.
Context (never decisive): mean three-way log loss
  all                      3573  close 0.9643  rating 0.9838  blend 0.9633  blend-close -0.0010
  eng.1                     760  close 0.9309  rating 0.9581  blend 0.9285  blend-close -0.0023
  esp.1                     755  close 0.9650  rating 0.9833  blend 0.9633  blend-close -0.0017
  fra.1                     686  close 0.9893  rating 1.0063  blend 0.9899  blend-close +0.0006
  ger.1                     612  close 0.9702  rating 0.9873  blend 0.9707  blend-close +0.0005
  ita.1                     760  close 0.9696  rating 0.9868  blend 0.9681  blend-close -0.0015
  first five weeks          468  close 0.9601  rating 0.9883  blend 0.9583  blend-close -0.0018
  Brier: close 0.5733, rating 0.5867, blend 0.5728
  calibration (mean predicted vs actual rate):
    home  actual 0.4444; close 0.4408, rating 0.4350, blend 0.4492
    draw  actual 0.2536; close 0.2500, rating 0.2548, blend 0.2421
    away  actual 0.3020; close 0.3092, rating 0.3102, blend 0.3086
  flat-stake ROI at the close, blend edge > 0: 2179 bets, ROI +1.23%
```

**Read.** The development gate failed: the rating's fitted weight is
`b = -0.1114` (SE 0.1028), so `b - 2 SE = -0.3171`. **Verdict: `no
candidate`.** The 2024-25 holdout is never read and Step 6 is skipped. The
blend's small in-sample gain over the close (-0.0010 log loss) comes from
`a = 1.193`, which sharpens the close itself, not from the rating, which
carries no information beyond Pinnacle's closing price here. The rating
alone is 0.0195 worse than the close. Everything above is in-sample and
context only.

**Frozen** in `soccer_rating_backtest.py`: `SOCCER_RATING_PARAMS`,
`SOCCER_POOL_WEIGHTS = (1.1930, -0.1114)`, `SOCCER_POOL_FIT_N = 3573`,
`SOCCER_DEVELOPMENT_GATE_PASSED = False`; `HOLDOUT_SPENT` stays `None`
because the holdout was not read. `--score` now refuses with "no candidate".
Freeze commit: `9c585c6ca87b4f79a9521de5cdf657a33920613c` (2026-12-02).

### Step 7 - Docs and the gate

- `AGENTS.md` Ingest line and a `docs/commands.md` entry (modes, data
  folder, no quota, both hashes, the verdict and that `--score` refuses).
- `blueprint/build-plan.md`: the 23e line records the result, hashes and the
  archive path; the box is left for `/complete`.
- Interview guide (local, untracked in the main checkout, never staged):
  soccer's paragraph now says the first model was tested and did not pass,
  plus a new paragraph on the pre-registered negative result.
- `/invariants-review` (fresh subagent, diff from `c099edc9` plus the
  working tree): clean on every invariant. One optional P3: the
  holdout-spent guard ran only in argument parsing. Fixed: `score_command`
  (renamed from `_score`) now calls `check_score_season` itself, with a test
  that it refuses a spent holdout before any read.
- **Verify** (2026-12-02, `DATABASE_URL=postgresql://localhost/ci`, the main
  checkout's venv): web typecheck and build, 1,996 web tests, 7,093 API
  tests passed. After the P3 fix the API suite was rerun: 7,094 passed (web
  untouched by the fix).



<!-- blueprint:completion {"schemaVersion":2,"specBytes":29166,"specSha256":"d2ffd2f55b74be5f09b8dc1db39d5b24ff0328687ecd7302426e9257e5f1ab97","branch":"refs/heads/feature/soccer-team-strength-backtest","head":"9c585c6ca87b4f79a9521de5cdf657a33920613c","baseRef":"refs/heads/master","baseCommit":"c099edc9807a4573a5bcedaced21e5edd9b58404","sourceTree":"91dad68c7a97c36d0b0dc4e7e08c6bdc39bedbb2","landing":"local-merge","absentOptional":[]} -->
