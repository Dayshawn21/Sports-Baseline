# Lineform - Project Overview

<!-- blueprint:source-hash b1f2ca9e27610a817bc48a9ced2aa07004f077ad3b235c776462fad1ebf776c1 -->

> A single-owner sports betting intelligence app (formerly SportApp V2): it ingests
> tennis, NFL, NBA and NHL schedules, odds, stats and PrizePicks props, models
> outcomes, compares them to the market, and grades every stored prediction so the
> edge is measured rather than assumed. Soccer has schedules and odds, with no model.

Compact consolidation of `blueprint/project-plan.md` and `blueprint/build-plan.md`.
Item-level history lives in the build plan and `blueprint/history/`; operational
commands live in `AGENTS.md` and `docs/commands.md`.

## Problem

Betting markets are efficient enough that casual bettors lose, but not every line
is priced right. Finding the mispriced ones by hand means reconciling form,
ratings, matchups and live odds across many sites for dozens of games a day.
Lineform automates that reconciliation and shows where its projections disagree
with the de-vigged market. Only a signal that passed a pre-registered check is
called validated; tennis also shows picks from the model's own estimates, some
with no sportsbook price behind them. It also stores
predictions before each start and grades them, so no signal is trusted until a
pre-registered check says so. Placed bets are tracked outside the app, in Pikkit.

## Users

- **The owner (only user).** Uses the admin surface with one credential
  (`ADMIN_API_KEY`, item 37a). No sign-up, no other accounts.
- **Anonymous visitors.** Read-only access to the hosted portfolio demo (item 37).

Accepted design decisions, not debt: no stored row carries a user id, no per-user
scoping, multi-user is out of scope until about 2028 (project plan sections 2 and
6). Do not add accounts, auth or scoping to any spec unless section 2 changes.

## Features

Build-plan order, grouped by section. `[x]` shipped, `[ ]` open.

**Shipped before adoption (1-12):** match ingest, cross-source player identity,
ELO, rolling stats, odds ingest, the tennis ensemble (headline feature), slate UI,
best picks, props pipeline, bankroll builder, bet tracking (removed 2026-10-15),
admin surface.

**Next**

- [x] 13-15 - test dependencies, one-off script cleanup, tennis accuracy pass.
- [ ] 16 - props coverage; only **16f set-handicap** open, parked for lack of lines.
- [x] 26 - tennis validation: grading and CLV, PrizePicks settlement, historical
  closing-line backtest, market-anchored `ensemble-v3`, box-score join key, prop
  projection snapshots.
- [x] 40 - WTA 125 blend group: tested, kept pooled Challenger coefficients.
- [ ] 41 - TennisMyLife data: 41a box scores and 41b in-house ELO shadow shipped;
  **41c serve in-house ELO** was replaced by two pre-registered checks: ATP and
  WTA serve our own ELO, and men's Challenger the 41b ratings
  (`docs/tennis-own-elo-plan.md`, `docs/challenger-elo-plan.md`).
- [x] 48 - tennis prop rebuild: `props-v3` bias fixes, Pinnacle total-games source,
  tiers retired, `props-v4` match-simulation shadow, forward check (48e, 3 SE
  gate) and adoption store (48g). 48d2/48d3 parked (no sportsbook player props).
- [ ] 66 - tennis shrinkage toward the market: 66a `shrink-v1` shadow shipped;
  **66b serve** waits on a forward pass per slice (ATP+WTA, Challenger).

**Sports expansion**

- [x] 17 - multi-sport foundation: shared `sport_*` tables, sport-agnostic prop
  pipeline, sport registries in web and API.
- [x] 18, 19 - NFL sourcing and support (schedule, stats, props, book odds,
  projection, matchup, usage, anytime TD, red zone, rosters, injuries, depth, snaps).
- [x] 24, 28 - NFL game-line model (team ELO, efficiency, totals context), display
  only; CLV check.
- [x] 29, 30, 43 - NFL game notes, team stats, matchup and usage context (display).
- [x] 31, 32, 33 - web redesign; tennis and NFL detail and model pages.
- [ ] 25 - market-relative anytime-TD rating: **25c adopt** passed its gate on the 2026-11-03 run, by a small margin; not built.
- [ ] 27 - NFL prop probability model: grading, harness, inputs, P(over), frozen
  predictions, forward check, kicker projection shipped; **27h adopt in ranking**
  blocked until a 27j slice reads `adopt`.
- [x] 34, 35, 36 - more NFL lines stored, line-only display, best line beside
  Pinnacle fair price.
- [x] 39 - NFL Rec Targets (`nfl-targets-v1`), gray, own forward sample.
- [x] 49 - NFL market-anchored receptions model (`nfl-volume-v1`), frozen, graded.
- [x] 37 - public read-only demo: owner login, How it works, CI, Render, public repo.
- [x] 47 - Ask Lineform: Claude chat over tool results with guardrails and evals.
- [x] 20, 42, 44, 65 - NBA support, prop board, second P(over) method (nothing
  passed), injury-aware minutes (rejected).
- [x] 45 - NHL support: data, props, odds, slate, injuries and goalies.
- [ ] 21 **WNBA** - not started.
- [x] 22 - three-way markets: n-way de-vig, `outcome_blend`, `moneyline_3way`.
- [ ] 23 **soccer**, top five European leagues: 23a sourcing, 23b schedule and
  results, 23c pinnodds three-way odds, 23d slate and match page, 23e
  team-strength backtest (`no candidate`, stays gray), 23f PrizePicks props
  (in progress), 23g MLS (`usa.1`) as a sixth competition (not started).

**Lineform redesign**

- [x] 38 - command-bar shell, table-first slates, props as rows, `/` search.
- [x] 50-54 - props on player pages for every sport, shared `PlayerPageShell`.
- [x] 55 - cross-sport home page at `/`.
- [x] 56 - NHL prop board, `nhl-reference-v1` projection, P(over) in four
  markets, frozen predictions, ranking check and Model page.
- [x] 57 - one slate shape for every sport; 58 team logos; 59 record strip.
- [x] 60 - projection history charts (tennis, NHL); 61 calculators page.
- [x] 62-64 - prop row polish, tennis Why over / Why under, context filters.
- [x] 67 - NHL opposing-goalie arm: `beta = 0` everywhere, nothing served.
- [x] 68, 69 - interface polish; NBA teammate-out split on the player page.
- [x] 70 - injury-aware NFL: 70a role-change guard and 70b backtest shipped;
  the 2025 holdout rejected every market, so 70c/70d were dropped unbuilt and
  70a stays permanent.
- [ ] 71 - Ask Lineform retrieval (71a-71d): `search_docs` over pgvector
  `doc_chunks` with Voyage `voyage-4`; measured 2026-11-29 (recall@4 10/10;
  search 9/10 answer checks at $0.00066 a question; full context 10/10 at
  $0.00132); not enabled in production.
- [x] 77 - Ask Lineform NHL answers: games, players, validated picks and record.
- [ ] 81 - tennis prop evidence drawer: `GET /tennis/props/prizepicks/{prop_id}/reasons`
  also returns `evidence`, the inputs that stat's projection used, worked out
  when asked. Display only. Built; not merged yet.

**Content analysis:** [x] 46 - `analysis/` notebooks for the Numbers Behind the
Game account, read-only, own venv, never part of the app.

### Load-bearing rules

- **An unvalidated number is context, never a pick.** It may sit beside the
  market but never colors a row, drives an edge, sets a rank or reaches a board.
  Green only after a held-out or pre-registered forward check passes; grading
  numbers stay gray unless they clear their baseline by more than 2 SE.
- **Pre-register, then score once.** Rules are committed before data is read;
  holdouts are read once with a separate yes; a reject is final for that version.
- **Version everything.** Any projection, probability or ranking change ships under
  a new version, so forward samples never pool logic.
- **History floors.** A model's history reads carry an explicit lower season bound.
- **Sport and provider filters.** Every `sport_*` read names its `sport`; every
  `sport_game_odds` read names its `provider`.
- **Context never moves a number.** Injury, depth, goalie and teammate-out data
  warns and filters but never changes a projection, edge or rank (70a's guard
  removes picks, it does not change math).

## Data model

PostgreSQL 15+ via Alembic, sequential migrations, latest `0058`. Primary keys are
`BigInteger`; timestamps are `TIMESTAMPTZ`. NULL in stat columns means not loaded
or did not play, never zero.

### Tennis (locked two-player shape, outside item 17)

- **`players`** - `name`, `name_norm` (unique), `tour`, `ta_slug`, `ta_id`,
  `livetennis_id`, `sofascore_id`, `hand`, `country`, `birth_date`.
- **`player_aliases`** - `canonical_player_id` -> players, `alias_name_norm`
  (unique), `source`.
- **`matches`** - `match_key` (unique, re-ingest key), `match_date`, `start_utc`,
  `tour`, `surface`, `tournament`, `round`, `best_of`, `p1_id`/`p2_id`/`winner_id`
  -> players, ranks, `score`, `status`.
- **`match_odds`** - `match_id`, `book`, `market` (`moneyline` | `total_games` |
  `set1_winner`), `p1_odds`/`p2_odds` (American), `line`, `fetched_at` (staleness).
- **`player_elo`** - `player_id` + `as_of_date` unique; `elo`, `elo_hard`,
  `elo_clay`, `elo_grass`, `source`. TennisMyLife ratings live in `tennis_elo_snapshots`
  (served for men's Challenger) and `tennis_elo_comparisons` (41b), never here.
- **`player_rolling_stats`** - `player_id` + `stat_period` + `surface` unique
  `NULLS NOT DISTINCT`; serve, return, hold/break, opponent-allowed rates.
- **`player_match_stats`** - box scores; unique (`player_id`, `source`,
  `source_match_key`); `source` `tennisabstract` | `tennismylife`; aces, DFs,
  break points, `opponent_name`, `round`, `tournament`, `score`. Join with
  `app.core.box_score_join.join_box_score`, never on date. Grading reads
  TennisAbstract only. Four serve-point columns (80) are filled from
  TennisMyLife, NULL when not recorded, and read through `get_serve_points`.
- **`h2h`** - `p1_id < p2_id`, `surface` (NULL = all), win counts.
- **`predictions`** - `match_id`, `model_version`, `p1_elo_prob`, `p1_ml_prob`,
  `p1_market_prob`, `p1_ensemble_prob`, `ensemble_weights`, `quality_flags`,
  `feature_snapshot`. **`prediction_shadows`** holds the `shrink-v1` shadow (66a).
- **`props`** - nullable `player_id`/`match_id`, `source`, `stat_type`, `line`,
  `odds_type` (`standard` | `goblin` | `demon`), `start_time`, `raw_json`.
- **`prop_projection_snapshots`** - pre-start projection per prop and
  `projection_version` (unique pair): `p_over`, `p_under`, `p_push`,
  `break_even_pct`, flags, inputs. Served `props-v3`; `props-v4` shadow beside it.
- **`bets`** - retired, no reader; kept until a later drop migration.

### Shared team sports (`sport_*`, items 17, 20, 45)

Every table carries `sport` (FK to `sports.code`: `nfl`, `nba`, `nhl`; no default).

- **`sport_teams`** - `team_code`, `name`, `conference`, `division`.
- **`sport_players`** - `source_player_id`, `name`, `position`, `team_id`
  (last-write-wins; past games use the stat row's or weekly roster's team).
- **`sport_player_aliases`** - provider-name overrides.
- **`sport_games`** - `source_game_id`, `season` (start year), `week` (NFL week or
  the NBA/NHL regular-season week), `game_type`, `game_date`, `start_utc`, home and
  away team and score, `status`; NFL closing lines and weather; NHL `end_period`;
  soccer `competition` (ESPN league slug, planned in 23b; scores are the
  90-minute result, `team_code` is the ESPN team id).
- **`sport_prop_lines`** - PrizePicks snapshots: `provider`, `market`, `segment`,
  `odds_type`, `line`, `start_time`, `player_id`, `game_id`, `fetched_at`.
- **`sport_game_odds`** - append-only: `provider` (`the_odds_api_us`,
  `the_odds_api_eu`, `odds_api_io`), `book`, `market`, `line`, side odds,
  de-vigged probabilities, `fetched_at`.
- **`sport_prop_predictions`** - frozen pre-start rows: `prop_line_id`,
  `model_version`, `over_probability_version`, `projection`, `p_over`, `p_under`,
  `edge`, `feature_snapshot`, `generated_at`; never updated.

Shared prop pipeline: a sport supplies a `SportPropConfig` and a `SportPropSource`
(`current_period`, `freezable_games`, `frozen_lines`, `finished_periods`,
`frozen_coverage`); freezing, the ranking rule and the forward check are shared.

### Sport-specific tables

- **NFL** - `nfl_player_weekly_stats` (volume, usage, red zone, scoring
  components, PrizePicks fantasy), `nfl_player_weekly_rosters`,
  `nfl_player_injuries`, `nfl_player_depth_charts`, `nfl_player_snap_counts`,
  `nfl_player_prop_odds` (anytime TD), `nfl_team_elo`, `nfl_team_game_efficiency`,
  `nfl_game_weather_snapshots`, kicking by distance; ESPN injuries (`0055`,
  display only).
- **NBA** - `nba_player_game_stats` (one row per player-game; minutes, counting
  stats, `did_not_play`), `nba_injury_snapshots`. Readers exclude `PRE` games.
- **NHL** - `nhl_skater_game_stats`, `nhl_goalie_game_stats`, and ESPN context
  (`nhl_context_snapshots`, `nhl_player_injuries`, `nhl_goalie_observations`).
- **`report_snapshots`** - `report` + `season` key, `payload` JSONB: precomputed
  heavy responses production serves (NFL slate and home slice, NFL grading and
  ranking, NBA and NHL ranking, tennis prop adoption).
- **`doc_chunks`** (`0057`, 71b) - Ask Lineform's retrieval corpus: key
  `source`, `heading`, `chunk_index`, plus `text`, `content_hash` and
  `embedding vector(1024)` with an HNSW cosine index; filled by the manual
  `doc_chunks` ingest, never per request.

## Tech stack

- **FastAPI + Uvicorn (Python 3.11)** - API; routers, services, pure `core/`,
  repositories that own all SQL.
- **SQLAlchemy 2 async + psycopg3, Alembic** - database access and migrations.
- **Pydantic 2, pydantic-settings** - schemas and `Settings` config.
- **LightGBM, XGBoost, scikit-learn, joblib** - models and calibration.
- **httpx, requests, Playwright, tenacity** - ingest.
- **Anthropic Python SDK** - Ask Lineform's hand-written tool loop.
- **Voyage AI (`voyage-4`) + pgvector** - Ask Lineform retrieval embeddings over
  HTTP at `api.voyageai.com`, vectors in Postgres (no MongoDB database).
- **React 19, Vite 7, TypeScript strict** - SPA with HashRouter and `~/*` alias.
- **Ant Design 5, Tailwind v4** - components and utility styling.
- **TanStack Query 5, axios** - server state and transport.
- **Jupyter, pandas, matplotlib** - `analysis/` workspace only.

| Sport | Schedule | Stats | Odds | Props |
|---|---|---|---|---|
| Tennis | livetennisapi | TennisAbstract, TennisMyLife | Odds-API.io; The Odds API (totals) | PrizePicks, DraftKings |
| NFL | NFLverse | NFLverse | The Odds API (us, eu/Pinnacle); Odds-API.io | PrizePicks; The Odds API (anytime TD) |
| NBA | hoopR ESPN releases | hoopR ESPN; ESPN injuries | The Odds API | PrizePicks |
| NHL | NHL web API | NHL stats REST; ESPN injuries and goalies | Odds-API.io | PrizePicks |
| WNBA | not chosen (item 21) | not chosen | The Odds API | not chosen |
| Soccer (23a) | ESPN site API | ESPN team box scores; football-data.co.uk CSVs (results, shots, xG, Pinnacle closing to Jan 2026) | pinnodds (Pinnacle); The Odds API fallback | none in 23 |

Cost constraint: free sources first. The Odds API free plan is 500 credits a month
shared by NFL, NBA and tennis totals; Odds-API.io's free plan allows two books.
pinnodds is a 100-request-a-day trial key shared by soccer and tennis; its terms
forbid passing on the raw feed, so pages show per-match prices and derived
probabilities only, and the owner asks pinnodds before the public demo shows
soccer prices.

## Monetization

None before roughly 2028. No accounts, billing, marketing surface, pricing page or
paid-picks compliance work. Effort goes to sport coverage and model accuracy.

## UI/UX

Dark, dense, data-first. True-black background, grayscale everything, green
`#00c805` only for a validated positive, red `#ff5000` only for negatives; tour
accents ATP `#3b82f6`, WTA `#f43f7b`, Challenger `#14b8a6`. Barlow Condensed
(display), DM Sans (body), JetBrains Mono (numbers). No text below 11px. Mobile is
a real target. Goal: scan a slate and see the actionable plays without reading
everything. One command-bar shell (sport tabs, Slate / Props / Model, `/` search).

- `/` - cross-sport home: validated picks, up next, model records, gray largest-gaps table.
- `/tennis`, `/nfl`, `/nba`, `/nhl` - table-first slates with one period control.
- `/<sport>/props` - prop boards (filters in the URL).
- `/<sport>/model` - graded track records, gray until a rule adopts.
- `/tennis/match/:id`, `/<team sport>/game/:id` - match and game pages.
- `/<sport>/player/:id` - player pages: props as tabs, form chart, history.
- `/tools` - calculators; `/how-it-works` - explainer; `/admin` - owner only.

## Deployment

Render, deployed from `render.yaml` from public `Dayshawn21/Sports-Baseline`
`master` (live since 2026-10-16).

- **API** - `sportapp-api`, Python web service, always-on `0.5c-512mb`, Virginia;
  `uvicorn app.main:app --proxy-headers`; health `GET /health`.
- **Web** - `sportapp-web` static site built with `VITE_API_BASE_URL`.
- **Database** - hosted Neon Postgres (`DATABASE_URL`); migrations run by hand.
- **Jobs** - all scheduled ingest runs in GitHub Actions; Render runs no cron.
- **Env vars** - `DATABASE_URL`, `ODDS_API_KEY`, `THE_ODDS_API_KEY`,
  `LIVETENNIS_API_KEY`, `LIVETENNIS_TIER`, `ADMIN_API_KEY`, `API_ENV`,
  `CORS_ORIGINS`, `RATE_LIMIT_DEFAULT`, `RATE_LIMIT_HEAVY`, `ANTHROPIC_API_KEY`,
  `VOYAGE_API_KEY` (retrieval only; not set in production).
- **Production guards** - `API_ENV=production` refuses a weak admin key or a
  localhost or `*` CORS origin, and rate-limits per client.
- **Memory** - 512 MB; heavy reports are served from `report_snapshots` (503 when
  missing), never built per request.
- **CI** - `verify.yml` runs Verify and a pinned gitleaks scan on PRs and pushes.

## Open questions

> None between the two plans as of 2026-12-02. WNBA sources are undecided by
> design; choosing them is the first step of item 21.
