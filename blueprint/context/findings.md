# Findings

### F-83 [P3] unverified - A provider error mid-stream still counts only finished rounds

**File:** api/app/services/ask/answer_stream.py:55
**Found:** 2026-11-29 by /audit (scope: commits 9089f261 + de801eac; lenses: quality, security, performance, tests)
**Why it matters:** The cut-off-round rule applies only to `stop == "cancelled"`. If the stream fails after generating tokens (for example a connection drop or an overloaded error mid-response), the task ends with `stop == "error"` while `round_in_flight` is still set, and that round's possibly billed tokens are not counted. A client cannot easily trigger this, so it is a lead, not a confirmed bypass. Whether Anthropic bills a stream that errors mid-response is not verified.
**Suggested fix:** Confirm billing for a mid-stream provider error. If it is billed, apply the same partial-round settle when the error arrives after the stream opened (any `round_in_flight` stop other than an error raised on open, such as a 429 before the first event).
**Resolution:**

### F-09 [P3] unverified - Derived and serve-edge confidence is not validated by the existing grading

**File:** api/app/services/tennis/best_picks.py:513; api/app/services/tennis/best_picks.py:595; api/app/services/tennis/best_picks.py:681; web/src/utils/tennisPropBoard.ts:142
**Found:** 2026-10-18 by /audit (scope: tennis prediction system and consumers; lenses: calibration, tests)
**Why it matters:** Serve Edge puts first-serve points-won rate into `model_prob`
and a raw-probability confidence tier; it is not a probability of a defined bet
winning. Derived BO5 estimates use match win probability cubed and other
heuristics; BO3 uses the existing fitted `set_outcomes` curve with an additional
dominance boost. Win-a-set board rows can retier these estimates at .70/.62.
They remain unpriced, and neither 26a moneyline grading nor 26f PrizePicks
snapshots grades these selections. This is a calibration/evidence limitation,
not proof that their forecasts are wrong. The 26d follow-up explicitly left
derived and serve-edge picks unchanged; no rejected signal should be revived
under the guise of repairing them.
**Suggested fix:** Do not retune from this audit. If pursued after the confirmed
bugs, choose one precisely defined derived event, freeze its current prediction
before start, and pre-register a forward comparison and adoption rule before
reading outcomes. Serve metrics should be identified as descriptive unless a
defined outcome is being forecast. Modelling changes require forward evidence;
unit tests alone cannot establish calibration or edge.
**Resolution:** Unverified modelling follow-up. No new verdict, fit or adoption.
Downgraded P2 to P3 on 2026-10-18 review: no defect to repair; a candidate
build-plan item rather than a bug.

### F-12 [P2] unverified - Served P(over) runs below observed over rates in 2026, most on goblin lines

**File:** api/app/services/nfl/slate.py:48; api/app/core/nfl_over_probability_fit.py; web/src/utils/nflSignal.ts:47
**Found:** 2026-10-18 by /audit (scope: NFL prediction system and consumers; lens: calibration)
**Why it matters:** The public `/nfl/model/prop-lines?season=2026` read
(27a snapshot, graded 2026-10-16 20:42 UTC) scores `nfl-pover-v1` against
settled lines:

| Odds type | Scored | Mean P(over) | Over rate | Gap |
|---|---|---|---|---|
| standard | 1,104 | 0.427 | 0.469 | +0.042 (about 2.8 SE) |
| goblin | 3,018 | 0.543 | 0.650 | +0.107 |
| demon | 5,097 | 0.240 | 0.238 | -0.003 |

Reliability bins: predicted 0.10 / 0.31 / 0.49 / 0.67 against observed
0.15 / 0.36 / 0.53 / 0.68. The pre-registered 27g display rule passed on the
2025 cross-fit; this forward read suggests overs are under-predicted at lines
below the projection. **Not confirmed as a served defect:** 27a replays
today's code rather than reading frozen rows, ladder rungs of one player-game
are correlated (so nominal SEs overstate certainty), and no endpoint reports
calibration of the frozen P(over) that 27j grades. Consequence if real: the
drawer's "Over N% · Under M%" text is biased toward under, and standard-under
picks (p_under >= 60.7%) become more numerous; 27j's rule will judge that
slice as registered.
**Suggested fix:** Change nothing in the fit, the display gate or the ranking
rule from this read. If pursued, add a reporting-only frozen-row calibration
to the model page (no new verdict). Any refit or method change is a new
`nfl-pover-v2` under a rule fixed before reading its outcomes, validated
forward, never on the 2025 holdout again.
**Resolution:** `load_projection_inputs` now raises `ValueError` when the games span more than one date and reads the history with the real date (no type ignore); its docstring records why history is read before the context. Two tests cover the guard and the degraded context read. Closed 2026-11-04 by /audit (scope: current; lens: all): re-read the repaired `load_projection_inputs`; the guard fires before any read, the date is a real `dt.date`, and the repair introduced no new defect.

## Full audit evidence, 2026-11-06

**Scope:** full, all four lenses, on `claude/audit-d40214` at `eaa95078` (equal to `master`; no active feature, clean tree). **Coverage was partial**, not a complete full-project audit: four parallel reviewers covered API security, API performance and quality, the web app, and ingest plus the API tests, reading hot paths in full and the rest by grep and AST scan. Not read in depth: NBA and NHL board builders and track records (beyond prizepicks-rerun-snapshots/F-14's repair), the `nflverse*`, `hoopr_nba`, `nhl_api`, `tennismylife`, `tennis_elo*` bodies, `app/ml`, `backtest`, `evals`, most NBA, NFL and NHL web components, Ask core helpers past their entry points, git history for secrets, and dependency CVEs. Excluded: `blueprint/`, `analysis/`, `.claude/`, `.agents/`, `.impeccable/`, `api/models/`, `node_modules`, build output.
**Signals:** web verify (typecheck, 81 test files / 1,235 tests, build) passed. API `pytest` passed, 5,799 tests, run with a dummy `DATABASE_URL` because this worktree has no `api/app/.env` (the first run failed at collection on the missing setting, an environment gap, not a code defect). No lint command exists. No skipped, focused or xfail tests found on either side.
**Clean:** no SQL injection (every `text(f"...")` interpolates module constants; values are bound), admin key compared with `hmac.compare_digest`, production settings refuse weak keys and wildcard CORS, workflows use `contents: read` and no `pull_request_target`, no tracked secret, Ask output renders only allowlisted internal links, no `any` or `@ts-ignore` in the web, `app/core` has no I/O, dry runs guard their writes.
**Ledger:** added prizepicks-rerun-snapshots/F-19 to F-33; closed prizepicks-rerun-snapshots/F-14, prizepicks-rerun-snapshots/F-17 and prizepicks-rerun-snapshots/F-18.

### F-42 [P3] open - Windows checkouts made before the eol=lf rule keep CRLF registry CSVs until they are checked out again

**File:** .gitattributes:9; api/tests/test_tennis_elo_identities.py:177
**Found:** 2026-11-06 by /audit (scope: current; lenses: all)
**Why it matters:**

- Git only applies a new `eol` attribute when it writes the file. In an existing Windows checkout (the main `C:\dev\SportAppV2` and the sibling worktrees), a merge rewrites `tennis_elo_identities.csv` but leaves an unchanged `tennis_elo_local_overrides.csv` as CRLF.
- There, the new LF test and the committed-pin test fail, and any pins derived on that checkout would be wrong again. CI on Linux is unaffected.
**Suggested fix:** after merging, delete both registry CSVs in each existing checkout and run `git checkout --` on them. The data README already says to re-check them out before deriving pins.
**Resolution:** Still open after a byte check on 2026-11-06.
- CRLF registry CSVs were found only in `.claude/worktrees/sports-drawer-pages-747c69` (re-checked out to LF; its 59 registry tests pass), `.claude/worktrees/55-home-page` and the leftover `fix-f26-ask-spend-cap-ae1ff5` worktree. The main checkout and the other worktrees were already LF.
- The last two are on commits without the `eol=lf` rule (`2ce4cf00`, `c0728da0`). Their `tennis_elo_identities.csv` differs from `master`, so a merge rewrites it as LF, but their `tennis_elo_local_overrides.csv` is byte-identical to `master` in git and still CRLF on disk (11 CR bytes each), so a merge leaves it CRLF: the exact case this finding describes.
- To close: after either checkout next merges `master`, delete its `tennis_elo_local_overrides.csv` and run `git checkout -- api/app/ingest/data/tennis_elo_local_overrides.csv`, or remove the leftover worktree. Not done here, since both checkouts belong to other work.

### F-47 [P3] open - The NBA slate digest waits for the board, then re-renders the page

**File:** web/src/pages/NbaPropBoardPage.tsx:37
**Found:** 2026-11-13 by /audit (scope: NBA and NHL prop pages; lens: performance)
**Why it matters:** `useNbaSlateGaps(board.data?.date ?? null)` only starts once the board has rendered (measured start at 907-943 ms, done about 65 ms later), and its arrival triggers a second 57-84 ms task that re-renders the whole page including the table. NHL's goalie slate query waits the same way but is needed for its filter.
**Suggested fix:** when the URL carries a date, start the gaps query with it at mount; memoize the market table so the digest update does not re-render it.
**Resolution:**

### F-48 [P3] unverified - The API re-gzips the 3 MB NBA board on every request

**File:** api/app/main.py:102; api/app/services/nba/prop_board_cache.py:27
**Found:** 2026-11-13 by /audit (scope: NBA and NHL prop pages; lens: performance)
**Why it matters:** the cache holds uncompressed bytes and `GZipMiddleware` compresses each response, on the 0.5-CPU Render plan. Warm TTFB was 0.15-0.37 s against about 0.13 s for the tiny ranking route, so some of that gap may be compression. Not profiled on the server.
**Suggested fix:** time a warm request with and without `Accept-Encoding: gzip` first. If compression is the gap, cache the gzipped body beside the raw one. F-46 shrinks this either way.
**Resolution:**

### F-50 [P2] open - `repositories/nfl.py` is 2,832 lines with ten separable areas

**File:** api/app/repositories/nfl.py
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** the largest file in the project mixes writes, model inputs, baselines, slate lines, ranking and replay readers. `_slate_line_rows` (1893) is 144 lines. It also has two helpers doing the same job (`_optional_float` 1454, `_float_or_none` 1884) and about 51 bare `dict` returns.
**Suggested fix:** first move the shared fragments (`_player_teams_cte`, `MODELLED_MARKET_FILTER`, `NOT_OTHER_MODEL`, `_LATEST_LINES_CTE`, about 1266-1360) into a small shared module, then split by seam: context 42-240, writes 242-815, model inputs 816-1030, baselines 1146-1500, slate lines 1888-2242, line-only 2242-2360, ranking 2361-2650, replay 2653-2762, leaving games/week/profile in `nfl.py`. Keep public names re-exported so callers do not change in the same step.
**Resolution:**

### F-51 [P2] fixed - Frozen-ranking SQL is copied across five repositories

**File:** api/app/repositories/nba.py:649-737; api/app/repositories/nhl.py:629-794; api/app/repositories/nfl.py:2554-2650; api/app/repositories/nfl_targets_ranking.py:12-68; api/app/repositories/nfl_volume_ranking.py:34-91
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** `get_frozen_gradeable_lines`, `get_finished_weeks` and `get_frozen_coverage` are the same shape in each sport, and the targets and volume CTEs are textually the same apart from market, odds types, prediction identity and two columns. The copies have already drifted (F-52), and the market filter is written two different ways (preformatted string in NBA, expanding bindparam in NHL).
**Suggested fix:** after F-52 is decided, factor one SQL builder for the eligible/frozen/coverage CTEs that takes sport, market predicate, settle-table join and prediction-identity predicate as required arguments (no defaults for the sport or model filters).
**Resolution:** Fixed 2026-12-22 on `fix/shared-frozen-prediction-sql`: `app/repositories/frozen_props.py` holds the frozen and coverage SQL for NBA, NHL (and its projection chart) and NFL v4; `app/repositories/nfl_side_model_ranking.py` holds the stricter SQL for targets and volume. Two builders, because the families count coverage differently on purpose. Sport, market and model filters are required arguments. `get_finished_weeks` stays per sport (F-52). Awaiting /audit re-review.

### F-54 [P2] open - The served NBA/NHL game-type filter is retyped as a literal in about 13 queries

**File:** api/app/repositories/nhl.py:200; api/app/repositories/nhl.py:491; api/app/repositories/nhl_context.py:43; api/app/repositories/nba.py:203; api/app/repositories/nba.py:264; api/app/repositories/nba_injuries.py:87; api/app/core/nhl_projection_backtest.py:33
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** NHL has `SERVED_GAME_TYPES = ("REG","PST")` in core, but only nhl.py:491 uses it. `IN ('REG', 'PST')` is retyped at nhl.py 200, 224, 240, 255, 298, 374, 475 and nhl_context.py 43, 157, 228. NBA's `_SERVED_GAME_TYPES` is private and restated at nba.py:203 and nba_injuries.py:87. This is a load-bearing invariant, and one missed edit would split the served set.
**Suggested fix:** expose one public SQL fragment per sport built from the core tuple, and use it at every site.
**Resolution:**

### F-56 [P2] open - The Odds API client lives inside the NFL script, and NBA and tennis import its privates

**File:** api/app/ingest/nba_odds.py:21; api/app/ingest/tennis_totals.py:22-24
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** `nba_odds` imports `BASE_URL, _bookmaker_sets, _free_remaining, _odds_params, _provider_key, _remaining_requests, credit_gate` from `nfl_odds`, and `tennis_totals` gets `credit_gate` through `nba_odds` plus `_insert_odds` and `_load_upcoming` from `odds_api`. Tennis depends on NBA, which depends on NFL, and underscore names act as the public API.
**Suggested fix:** move the shared helpers into `app/ingest/the_odds_api.py` (the pure credit gate may go to `core/`) and import from there.
**Resolution:** Re-examined 2026-12-02 by /audit independent on `fix/shared-game-odds` at `5f8a8528`, status unchanged: the The Odds API part is addressed there (public helpers in `app/ingest/game_odds_the_odds_api.py`, `credit_gate` in `app/core/game_odds.py`; `nba_odds` no longer imports `nfl_odds`, and `tennis_totals` and `nfl_prop_odds` import the public names). Still open: `tennis_totals.py:24` imports the private `_insert_odds` and `_load_upcoming` from `odds_api`. Not moved to fixed because that branch is not merged and the tennis half remains.

### F-57 [P2] open - Ingest scripts run SQL inline instead of through repositories

**File:** api/app/ingest/odds_api.py:677-699; api/app/ingest/livetennis.py:690-715; api/app/ingest/livetennis.py:1012; api/app/ingest/player_stats.py:518-535; api/app/ingest/player_stats.py:742-764
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** these break "repositories own SQL". `player_stats.run` builds its player-selection query by string concatenation. `_insert_odds` is a pass-through over `repositories.matches.upsert_odds`. Backtests set read-only transactions inline (`nhl_over_probability_fit.py:247`, `nhl_projections.py:262`) while `tennis_elo` uses the repository helper.
**Suggested fix:** move the four queries into `repositories/matches.py` and `repositories/players.py`, drop `_insert_odds`, and use one shared read-only-transaction helper in every backtest.
**Resolution:**

### F-58 [P2] fixed - Four ingest scripts hand-roll 429 retry loops with different rules

**File:** api/app/ingest/livetennis.py:156-200; api/app/ingest/prizepicks.py:47-120; api/app/ingest/nhl_context.py:36-84; api/app/ingest/player_stats.py:164-185
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** the standard says to use tenacity for transient retry, and 6 ingest files do. These four each have their own attempt count, Retry-After parsing and backoff. Some carry provider rules (the livetennis daily quota, fatal 4xx), so they cannot be swapped blindly.
**Suggested fix:** add one tenacity-based retry helper beside `log_config.py` that honors Retry-After, and keep provider-specific stop conditions as `retry_if_*` predicates.
**Resolution:** Fixed 2026-12-08 on `fix/ingest-retry-helper`: `app/ingest/http_retry.py` holds one Retry-After parser, a `wait_retry_after` tenacity wait and a `log_retry` hook. livetennis, prizepicks, nhl_context and player_stats now retry through tenacity, keeping their own attempt counts and stop rules (livetennis daily quota and fatal 4xx, the PrizePicks catalog error, the NHL run-wide cooldown). Awaiting /audit re-review.

### F-62 [P2] open - Cross-sport shared code lives under `nfl_` names in core and web utils

**File:** api/app/core/nfl_over_probability_calibration.py; api/app/core/nfl_resolution.py; web/src/utils/nflPlayer.ts; web/src/utils/nbaGame.ts:5
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** NBA and NHL import calibration and player resolution from `nfl_*` core modules. On the web, `FROM_BOARD`, `arrivedFromBoard`, `playerSearch` and `propSectionIds` live in `nflPlayer.ts` and are used by 9 NBA, NHL and tennis files, and 10 NBA/NHL files import `nfl-*.css`. `nbaPlayerTabs`/`nhlPlayerTabs` are identical and return `string[]`, which forces `as` casts in `NhlPlayerPropTabs.tsx:12,15`.
**Suggested fix:** move the generic modules to neutral names (`core/calibration.py`, `core/player_resolution.py`, `~/utils/playerPage.ts`), keeping re-export shims at the old Python paths because generated and pre-registered files hard-code them. Make the tab helper generic to remove the casts.
**Resolution:** Partly fixed, still open. The web part landed in `86d381cd` (2026-11-16; pushed to master 2026-11-18): `FROM_BOARD`, `arrivedFromBoard`, `playerSearch` and `propSectionIds` moved to `utils/playerPage.ts` with generic `playerTabs` and `selectedMarket`, so no non-NFL file imports `utils/nflPlayer` and the NHL casts are gone. Remaining: the API `core/nfl_*` calibration and resolution modules and the `nfl-*.css` imports.

### F-63 [P2] open - Over-probability verdict, normal-Brier and cross-fit code is copied per sport

**File:** api/app/core/nfl_over_probability_calibration.py:99; api/app/core/nba_over_probability.py:82; api/app/core/nhl_over_probability.py:81; api/app/core/nfl_targets_over_probability.py:144; api/app/core/nba_over_probability_v2_crossfit.py:131-139; api/app/core/nhl_over_probability_crossfit.py:163-207
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** there are four near-identical display-verdict functions, and the normal-Brier sum is repeated in 7 places. NHL `evaluate` guards empty input. NBA `evaluate` divides by `len(lines)` unguarded (its current caller probably never passes an empty list).
**Suggested fix:** add one `display_verdict(...)` and one `normal_brier(lines)` to the shared calibration module. Each sport passes its own pre-registered constants so no result changes. Add the empty guard to NBA.
**Resolution:**

### F-64 [P2] open - Odds-feed game matchers and number parsers are copied with different hardening

**File:** api/app/core/nba_odds.py:43; api/app/core/nhl_odds.py:62-89; api/app/core/nfl_odds.py:35-55; api/app/core/nfl_odds_io.py:21
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** all three matchers use the same unique-candidate loop, but only NHL rejects home == away, non-int game ids and naive datetimes. NBA and NFL call `int(str(game["game_id"]))` unchecked. NHL's `_number` rejects `bool` and the NFL copies accept `True` as 1.0.
**Suggested fix:** add a shared `finite_number` (NHL semantics) and `unique_game_match(home, away, games, within)`. Per-sport code then supplies only team mapping and the time window.
**Resolution:**

### F-65 [P2] open - The pre-0007 split-column fallback is repeated across `players.py`

**File:** api/app/repositories/players.py:123; api/app/repositories/players.py:328-710
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** every rolling-stats reader and the upsert catch `ProgrammingError` and rerun a legacy query for databases without migration 0007 (migrations are at 0054). The 26-column list is written out 10 times. The upsert fallback calls `db.rollback()`, which would discard earlier writes in the caller's transaction if it were ever reached.
**Suggested fix:** drop the fallback branches and `tests/test_players_repository_split_columns.py`, and share one `_ROLLING_COLUMNS` constant.
**Resolution:**

### F-71 [P3] open - Dead code across both apps

**File:** api/app/ingest/api_sports_nfl.py:37-53; api/app/config.py:24; api/app/repositories/players.py:436-493; api/app/scripts/seed_elo.py; api/app/ingest/elo.py:289; api/app/routers/tennis.py:494-502; web/src/utils/nflLabels.ts:27-81
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** `api_sports_nfl.py` has no importer, workflow or doc entry, and its `completed_game_players(self, ...)` sits after a `return` inside a module function, so it can never run. `get_rolling_stats_batch` has no callers. `seed_elo.py` reads the old pre-V2 repo and is the only caller of `ingest_from_csv`. `/tennis/parlays/suggested` has no web caller. On the web, `segmentRank` and `SEGMENT_COLORS` are unused, and about 12 exports are used only by their own tests (`kickoffLabel`, `formatTime`, `summarizePricedEdges`, `summarizeBaselineMix`, `describeBaselineMix`, `spreadMoveLabel`, `totalMoveLabel`, `playerInitials`, `groupNflSlateLinesByPosition`, `filterNflSlateLinesByPeriod`, `DEFAULT_BOARD_VIEW`, `matchProps`).
**Suggested fix:** delete each with its tests and the `api_sports_nfl_key` setting. Confirm no external consumer of the parlays endpoint first. Leave `backtest/nfl_anytime_td.py` (the record of the 19j/19m/19n evaluations) and `core/nba_over_probability_v2_fit.py` (the frozen 44a fit) in place.
**Resolution:** Partly fixed, still open. PR #46 (`08bf91e8`, 2026-11-18) removed `/tennis/parlays/suggested` after the user confirmed no external consumer; a test pins the 404. The web part landed in `3f152da5` (2026-11-16; pushed to master 2026-11-18): the unused exports listed above are deleted with their tests. Remaining: `api_sports_nfl.py` and `api_sports_nfl_key`, `get_rolling_stats_batch`, `seed_elo.py` and `ingest_from_csv`.

### F-72 [P3] open - Small helpers duplicated across files

**File:** api/app/schemas/*.py (`_CamelModel` x7); api/app/core/prop_ev.py:75; api/app/core/odds.py:85-92; api/app/services/tennis/best_picks.py:60-82; api/app/core/nba_names.py:23; api/app/core/nhl_names.py:14; web/src/pages/ParlaysPage.tsx:15; web/src/pages/AdminPage.tsx:23; web/src/utils/tennisMatch.ts:96-110; web/src/utils/tennisPlayer.ts:110-122
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** `_CamelModel` is defined in 7 schema modules. `american_to_decimal` exists in `prop_ev` and `odds`, `decimal_to_american` in 3 places with different invalid-input behavior, `_normal_cdf` and `_f` 3 times each, `fold_name` twice. `TOUR_COLORS` exists twice and only the Parlays copy has Challenger. The tennis date formatters exist twice and only one slices ISO timestamps. `CENTRAL = 'America/Chicago'` is declared 5 times. `tennisPropBoard.ts:226-232` restates the odds math in `oddsMath.ts`.
**Suggested fix:** one shared definition each (`schemas/base.py`, `core/odds.py`, `format.ts`, `oddsMath.ts`, a `tourColor` util), imported at every site.
**Resolution:** Partly fixed, still open. PR #45 (`79b68881`, 2026-11-17) made `core/prop_probs.normal_cdf` and `core/prop_projection.opt_float` public and removed the `_normal_cdf` and `_f` copies in `best_picks` and `prop_enrichment`. The web part landed in `dd5c3d9c` (2026-11-16; pushed to master 2026-11-18): one `CENTRAL` constant and day key, one tennis date formatter, `tennisPropBoard.ts` on `oddsMath.ts`, and one tour-colour helper for Parlays and Admin. Remaining (API only): `_CamelModel`, the odds converters, `fold_name` and `ingest/elo._f`.

### F-73 [P3] open - Oversized functions in services, core and ingest

**File:** api/app/core/prop_projection.py:255-366; api/app/services/tennis/best_picks.py:179-354; api/app/services/tennis/best_picks.py:404-604; api/app/services/tennis/bankroll_builder.py:204-465; api/app/ingest/livetennis.py:922; api/app/ingest/player_stats.py:716; api/app/ingest/odds_api.py:710
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** these run 107-200 lines against the roughly 50-line guideline. `compute_stat_avg` repeats the ace and double-fault formulas inside its fantasy branch. `odds_api.run` loads, pairs, fetches, parses and writes in one body.
**Suggested fix:** split into named stages or per-market functions. In `compute_stat_avg`, keep the inline unclamped sets formula: switching to the clamped `expected_sets_from_win_prob` would change props-v3/v4 output and needs a versioned change, not a refactor.
**Resolution:** Partly fixed, still open. PR #45 (`79b68881`, 2026-11-17) split `generate_market_odds_picks`, `generate_derived_picks`, `_generate_set_picks` and `_generate_total_picks` into named helpers (37-44 lines each), pinned by 53 golden cases written on the unsplit code. Remaining: `compute_stat_avg` (keep its unclamped sets formula), and `livetennis`, `player_stats` and `odds_api.run` in ingest.

### F-74 [P3] open - Flat `core/` (148 modules) and `utils/` (115 modules) directories

**File:** api/app/core/; web/src/utils/
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** filename prefixes already form groups (core: nfl 51, tennis 21, nba 20, nhl 17, prop 9, ask 7; utils: nfl 35, tennis 12, nba 9, nhl 9, slate 8, ask 6). Navigation and ownership are harder than they need to be.
**Suggested fix:** do this last, after F-62, as a mechanical move per sport (`core/nfl/`, `utils/nfl/`, and a `shared/`). Keep Python re-export shims for paths hard-coded in generated or pre-registered files. Approve it separately because it touches most imports.
**Resolution:**

### F-75 [P3] open - Layering leaks and stale docs

**File:** api/app/repositories/nfl.py (ingest dataclass imports); api/app/repositories/matches.py:484-733; api/app/db/pool.py; api/app/security.py:3-6; api/app/ingest/prizepicks_nfl.py:3; api/app/ingest/prizepicks_props.py:17-22; docs/commands.md
**Found:** 2026-11-15 by /audit (scope: full; lens: quality)
**Why it matters:** repositories import ingest dataclasses, which forces lazy imports in `hoopr_nba`, `nflverse` and `nhl_api` to avoid cycles. `matches.py` runs the win/loss streak loop in Python twice. `get_db` is typed `-> AsyncSession` but is a generator. The shared PrizePicks pipeline imports private functions from the tennis module, and the three team CLIs are copies. `security.py` says the app runs on localhost. The `prizepicks_nfl` docstring names API-Sports as the source. `nfl_weather`, `nfl_team_elo`, `nba_prop_predictions`, `nfl_odds_io` and `nfl_prop_odds` are scheduled but missing from `docs/commands.md`.
**Suggested fix:** move transfer types into core, the streak loop into core, and the PrizePicks HTTP/parse layer into a neutral `prizepicks_client.py`. Fix the `get_db` type and the stale docstrings, and add the missing commands.
**Resolution:**

### F-76 [P3] open - The documented NBA board contract still says each line carries `recent` and `injury`

**File:** api/app/routers/nba.py:45; blueprint/context/project-overview.md:328-340
**Found:** 2026-11-24 by /audit (scope: current; lens: quality)
**Why it matters:** `/nba/props` returns `board_json`'s bytes, which omit each line's `recent` and `injury` and add `playerRecent` (F-46), but the route still declares `response_model=NbaPropBoardResponse`, so OpenAPI (`/docs`) lists both fields as required on every line. The project overview's "NBA prop board response" block describes the old shape too. Nothing generates code from either today, so nothing breaks, but the next reader (or an Ask tool) is told the wrong contract.
**Suggested fix:** point the route's `response_model` at a wire schema (lines without the two fields), or note the omission in the route docstring; refresh the overview block at the next `/overview` run.
**Resolution:**

### F-78 [P3] unverified - Later NBA board batches may still be long tasks on phone-class CPUs

**File:** web/src/utils/rowBatches.ts:4; web/src/hooks/useRowBatches.ts:15
**Found:** 2026-11-24 by /audit (scope: `bb37a99c`; lens: performance)
**Why it matters:** At 4x CPU throttle each 25-row follow-up batch measured 310-412 ms (local production build, quiet machine), and the first task 376-618 ms. That is far better than the single 1.1-1.2 s task before, but every batch is still several times the 50 ms long-task line, so a slow phone may still feel input lag while the board fills. The fixed batch size also means a faster device does more batches than it needs. Separately, the under-150 ms desktop figure was measured only on a local build: the production re-trace ran on a loaded machine and showed only the ratio (median 339 vs 746 ms against the pre-fix code).
**Suggested fix:** First re-trace production on a quiet machine, desktop and 4x, to confirm the desktop figure. If phone-class batches matter, size batches by time (add rows until about 30-40 ms of work, then yield) instead of a fixed 25, keeping the pure batching rule in `rowBatches.ts` with tests. The fixed cost of about 110 ms (filter bar Selects, cssinjs, pills, strips) is a separate lever.
**Resolution:**

### F-95 [P3] open - The game-odds characterization test types its run factories as `Any`

**File:** api/tests/test_game_odds_characterization.py:22; api/tests/test_game_odds_characterization.py:166-185
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `coding-standards.md` says "No `Any`". The new test imports `typing.Any` for `_run_nfl`, `_run_nba`, `_run_nfl_io`, `_run_nhl` and the `SCENARIOS` table; it is the only one of the 416 API test files that does. Each factory returns a coroutine of `dict[str, int]`, so a concrete type exists. Cosmetic; no behavior is affected.
**Suggested fix:** Type the factories as `Callable[[], Coroutine[object, object, dict[str, int]]]` (or `Awaitable[dict[str, int]]`) and drop the `Any` import. No current requirement is lost.
**Resolution:**

### F-100 [P3] open - A missing `PINNODDS_API_KEY` exits 2 through argparse, outside the documented 0 / 1 / 75 exit codes

**File:** api/app/ingest/pinnodds_soccer.py:126; api/app/ingest/pinnodds_soccer.py:152-153; docs/commands.md:286
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's exit-code contract (Data / contracts) is 0 done, 1 failed request or database error, 75 rate-limited, and `docs/commands.md` lists only those. `run()` raises `ValueError` for a missing key with games to price, and `_main()` turns every `ValueError` into `parser.error(...)`, which prints a usage line and exits 2. The first scheduled `soccer-odds.yml` run before the owner adds the repository secret will fail with exit 2 and an argparse usage banner, which reads as a bad command line rather than a missing secret. The key value is never printed (the message names only the variable), so this is cosmetic: the job still fails visibly and nothing is written or spent.
**Suggested fix:** Either document exit 2 for a missing key (and a bad `--days-ahead`) in the `docs/commands.md` entry, or catch the missing-key case separately in `_main()`, log the same safe message and `raise SystemExit(1)`. No current requirement is lost.
**Resolution:**

### F-101 [P3] unverified - The 20-hour soccer odds freshness rule may fire early in an international break

**File:** api/app/core/data_freshness.py:52-53; api/app/ingest/pinnodds_soccer.py:34-37
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** Writes stop at the last pre-break kick-off (the writer refuses started games), while the freshness check keeps soccer active for 72 hours after that match. The feed stays fresh only if Pinnacle has already posted the next round, roughly 12 to 13 days out, within about 20 hours of the last write. The 14-day default window (a documented Step 5 deviation) covers the stored side, and the Step 1 board priced matches about 12 days out, but no break has been observed with the feed running, so whether the next round is on the board in time is not verified. If it is not, `data-freshness.yml` would raise a false alert for up to about two days per break.
**Suggested fix:** No change now. Watch the first international break (March 2027 at the latest) in `data-freshness.yml`; if `soccer odds` alerts while the board simply lacks the next round, widen `max_age` to cover the gap or count soccer odds as active only when a priced game is in the window. No current requirement is lost.
**Resolution:**

### F-104 [P3] unverified - Each match-page request rebuilds season-wide records the page does not show

**File:** api/app/services/soccer/match_detail.py:29; api/app/services/soccer/slate.py:77; api/app/repositories/soccer_slate.py:34-46
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `build_match_detail` reuses `assemble_games`, so every uncached `GET /soccer/matches/{id}` (default rate bucket, no `SerialBuildCache`) reads every final REG match of that season across all five leagues (up to about 1,900 rows at season end) to compute two records the match page deliberately does not display. The spec chose this reuse ("The match detail reuses the slate game, so it carries them too"), and the read is bounded by one season, so this is a lead, not a defect: no timing was measured, and at 512 MB with the default limit it is unlikely to matter.
**Suggested fix:** None now. If match-page latency shows up, filter `get_final_results` by the match's competition as well as season, or reuse the slate cache's records for that date. No current requirement is lost.
**Resolution:** Re-examined 2026-12-02 by /audit independent (target 3276f8e7): still a lead with no timing evidence. Also noted: with prices hidden, `build_match_detail` still runs `get_latest_three_way` through `assemble_games` and then drops the market, one more small indexed read per uncached request. Neither changes what is served. Status stays unverified. Re-examined 2026-12-03 by /audit independent (target 87cecb72, 23g1): `get_final_results` filters by season only, so MLS rows now join that read wherever the season numbers coincide (MLS 2026 adds about 510 rows to a 2026-27 European match page, and the reverse). Records stay correct because `team_records` keys on competition; the read grows by roughly a quarter. Still no timing evidence; status stays unverified.

### F-105 [P3] fixed - With Sentry on, every outgoing request carries Sentry trace headers to third parties

**File:** api/app/core/error_tracking.py:44-54; api/app/main.py:48-54
**Found:** 2026-12-25 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `sentry_options` never sets `trace_propagation_targets`, and the pinned SDK defaults it to `['.*']`. The auto-enabled httpx integration therefore adds `sentry-trace` and `baggage` to outgoing calls even with tracing off. Reproduced with a fake transport: a GET to another host carried the environment, release commit, DSN public key, org id and trace id. In production that covers Anthropic and Voyage calls. No visitor data or full DSN was in them (a visitor's own `baggage` was not forwarded), so the harm is low, but the spec's list of what leaves the process does not include it.
**Suggested fix:** Add `trace_propagation_targets: []` to `SentryOptions` and `sentry_options`, with an assertion in `test_error_tracking.py`. No current requirement is lost: nothing downstream reads these headers.
**Resolution:** `sentry_options` sets `trace_propagation_targets` to an empty list. A subprocess test with an in-memory transport checks that outgoing httpx calls carry no `sentry-trace`, `baggage` or `traceparent`; it failed first. Fixed 2026-12-25, awaiting re-review.

### F-106 [P3] fixed - A malformed `SENTRY_DSN` stops the API from starting

**File:** api/app/main.py:48; api/app/core/error_tracking.py:43-45
**Found:** 2026-12-25 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `sentry_sdk.init` raises `BadDsn` on an unparsable value, and `configure_error_tracking()` runs at import. Reproduced with `SENTRY_DSN=not-a-dsn`: `import app.main` fails. The DSN is pasted by hand into the dashboard, so an optional monitoring setting can fail a deploy. The failure is immediate and names the DSN, and only a bad value triggers it.
**Suggested fix:** Catch `sentry_sdk.utils.BadDsn` around `init`, log an error without the value and continue with tracking off; or keep failing fast and say so in the `docs/commands.md` setup steps. No current requirement is lost.
**Resolution:** `configure_error_tracking` parses the DSN first; a bad one logs an error without the value and leaves tracking off. Startup also logs whether tracking is on and the project id. Tests failed first. Fixed 2026-12-25, awaiting re-review.

### F-107 [P3] fixed - Nothing in the suite exercises the Sentry wiring

**File:** api/app/main.py:38-57; api/tests/test_error_tracking.py:13-49
**Found:** 2026-12-25 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The tests cover the option values and `scrub_event` on a hand-built event, but no test calls `configure_error_tracking`. Dropping the `integrations=` argument (so 503s report again), or an SDK upgrade that renames an option or adds a new event field, would leave the suite green. Both leaks in the spec's Evidence (frame locals and access-log breadcrumbs) were found only by running the real SDK by hand. The spec chose not to unit-test startup and delivery, so this is a follow-up, not a broken contract.
**Suggested fix:** Add one test that runs the init with an in-memory transport in a subprocess (as `test_api_install.py` does), then asserts that a 500 reports without marker headers, body or locals and a 503 does not. CI already installs `sentry-sdk` through `requirements.txt`. No current requirement is lost.
**Resolution:** `tests/test_error_tracking_startup.py` runs the real init in a subprocess with an in-memory transport: 500 and 502 report, 503 and 404 do not, and no visitor marker is in the events. Fixed 2026-12-25, awaiting re-review.

### F-108 [P3] open - Database error messages carry bound SQL parameters into events

**File:** api/app/core/error_tracking.py:31-37; api/app/db/pool.py:4-9; docs/commands.md:599-603
**Found:** 2026-12-25 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** SQLAlchemy puts `[parameters: ...]` in a statement error's text, and `scrub_event` keeps exception messages. Reproduced: a marker bound to a failing statement appeared in the event. The values reachable today are low risk: slate dates and ids, an admin route's public `ta_slug`, and a truncated piece of the `search_docs` query's embedding, never the question text. But the docs say request bodies are kept out, and a later query that binds visitor text would leak it with no warning.
**Suggested fix:** Set `hide_parameters=True` on the engine in `pool.py` (it also cleans the Render log), or state in `AGENTS.md` and `docs/commands.md` that exception messages can hold SQL parameters. The first loses parameter values when debugging; no current requirement is lost.
**Resolution:**

### F-109 [P3] fixed - The coverage JSON can say `PASS` for all tours when the check did not pass

**File:** api/app/core/tennis_serve_coverage_report.py:31; api/app/core/tennis_serve_coverage_report.py:58
**Found:** 2027-01-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `to_json` builds the `ALL` row from `total_check(checks).verdict`, while the terminal table and the exit code use `overall_verdict`, which also refuses a pass when every eligible row of one tour was refused. Reproduced with synthetic rows: ATP proven, WTA refused for `score_mismatch`. The JSON held `source_check_verdict: INSUFFICIENT EVIDENCE` beside an `ALL` row with `verdict: PASS`; the terminal row said `INSUFFICIENT EVIDENCE`. The top-level verdict, the printed report and the exit code are right, so only someone reading the `ALL` row in a saved file is misled.
**Suggested fix:** Give the `ALL` row `overall_verdict(checks)` in `to_json`, as `_check_lines` does, and assert it in `test_a_tour_whose_rows_were_all_refused_blocks_an_overall_pass`. No current requirement is lost.
**Resolution:** The `ALL` row now takes `overall_verdict(checks)`, as the printed table does. The named test asserts all three JSON rows; it failed first. Fixed 2027-01-02, awaiting re-review.

### F-110 [P3] fixed - The spec says `--until` defaults to today, but it has no default end

**File:** blueprint/context/current-feature.md:113; api/app/ingest/tennismylife.py:192
**Found:** 2027-01-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** With no `--until`, the ingest keeps an event dated after today. That is the better behavior, because qualifying is played before its event's start date, and it keeps the daily run as it was; `docs/commands.md` and a test both state it. Only the spec still says "default today", and it is about to be archived as the record. Following it later would drop those qualifying rows.
**Suggested fix:** Change "default today" to "default no end" in the spec. Leave the code alone. No current requirement is lost.
**Resolution:** The reviewed spec is archived unchanged, and the archive's "Corrections to the spec above" section says `--until` has no default end. Fixed 2027-01-02, awaiting re-review.
