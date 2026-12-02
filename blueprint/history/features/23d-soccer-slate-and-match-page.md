# Feature: Soccer slate and match page

**From build-plan:** feature 23d
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/soccer-slate-and-match-page`
**Worktree:** `.claude/worktrees/sharp-elbakyan-f84efc` (the main folder stays
on `master` for other sessions; 23c is specced in parallel in
`.claude/worktrees/quirky-poincare-ee699d` on `feature/soccer-three-way-odds`)

## Goal

Put soccer in front of the user on the NHL team-sport pattern: a `soccer`
entry in `SPORTS`, `SPORT_PAGES` and `SPORT_STATUS`, a table-first slate at
`/soccer` for one Eastern date across 23a's five leagues, and a match page at
`/soccer/match/:id` that shows the Pinnacle home/draw/away price, its de-vigged
probabilities and that match's own pre-kick-off price movement. Everything is
gray reference: no model, edge, pick or signal color. Odds come from 23c's
`moneyline_3way` rows in `sport_game_odds`; until 23c lands there are none, so
every market surface has an explicit "no prices stored yet" state and the
feature is complete and verifiable without them, except the last step.

23a's decisions (`blueprint/history/features/23a-soccer-data-sourcing.md`;
`blueprint/project-plan.md` "Soccer data (23a)") are not reopened: one `soccer`
sport, `sport_games.competition` holds the ESPN slug, ESPN ids for games and
teams, 90-minute scores, and pinnodds' display terms.

**Prerequisites met:** 23b is on `master` (`a1e8b0f0`, `0e5627ae`; this
worktree is at `0e5627ae`): migration `0060` is applied, soccer games and teams
are stored, `game_date` is the Eastern date (`eastern_game_date`). Feature 22
defined `moneyline_3way` (`app/core/game_odds.py` `THREE_WAY_MONEYLINE`,
migration `0059`: `draw_odds` and `draw_market_prob` filled exactly for that
market, `line` null).

## In scope

- **Pure market helpers `app/core/soccer_market.py`** (test first): orient a
  stored `moneyline_3way` row to home, draw and away by `first_side`, and
  reduce an ordered snapshot history to the points where any of the three
  prices changed.
- **Reads in a new module `app/repositories/soccer_slate.py`** (not
  `soccer.py`, which 23c also edits): slate dates, games on a date, one game,
  the latest three-way row per game and one game's three-way history, every
  join and filter on `sport = 'soccer'`.
- **API `app/routers/soccer.py`** registered at `/soccer`, with
  `app/services/soccer/` and `app/schemas/soccer.py`: `GET /soccer/slate?date=`
  and `GET /soccer/matches/{game_id}`, both read-only.
- **Price display gate** (owner decision 2026-12-02): production hides
  soccer prices for everyone until the owner has pinnodds' written OK and
  sets `SOCCER_PRICES_PUBLIC`; the owner sees prices locally.
- **Win-draw-loss records on the slate** (owner decision 2026-12-02): each
  team's W-D-L in that match's competition and season, from final matches
  dated before the slate date.
- **Web registries:** `SPORTS`, `SPORT_PAGES`, `SPORT_STATUS`, `SLATE_LEGENDS`
  and the other `Record<Sport, ...>` maps the type checker names
  (`home.ts` `PLURAL`, `slateCommand.ts` `EVENT_NOUN`).
- **Slate page `SoccerSlatePage`:** table-first, one Eastern date with the
  shared period control and date picker, a competition filter, finals in the
  closed window, `/` search over the date's matches, empty states.
- **Match page `SoccerMatchPage`:** the shared game-page frame without a
  Player props tab, a hero with team names and the 90-minute score, the
  three-way market panel and the price-movement chart.

## Out of scope

- The pinnodds ingest, name map, migration `0061`, the `PINNODDS` provider
  constant and every write to `sport_game_odds` (23c owns them).
- Any model, team rating, fair price, edge, pick, ranking or signal color
  (23e is a backtest; serving comes later).
- Soccer on the home page (`/`), the Watchlist, Ask Lineform starters or
  tools, a Props or Model view, player pages, team logos, standings
  tables, points or goal difference, and a record on the match page hero
  (records are on the slate only). Each is a later item if wanted.
- Totals, handicaps and closing prices (23c Open questions 1 and 2).
- Any export, download, bulk or raw-odds endpoint (23a terms).
- A `report_snapshots` copy of the slate (see Data / contracts: not needed).
- Migrations and Neon writes of any kind.

## Build loop

Build one step at a time, never the whole feature at once.

1. Plan the step before writing code.
2. The AI builds just that step, with its tests.
3. It shows the diff (not full files) with a short summary; you read it.
4. You approve, then choose in `/implement` whether to commit a checkpoint or
   roll straight on. Checkpoints are a per-step choice, never automatic;
   `/complete` makes the real feature commit.

There is no `blueprint/config.json`, so review is per step and checkpoints are
the per-step choice above.

## Build steps

- [x] **Step 1 - Three-way market helpers (test first).** In
  `api/app/core/soccer_market.py`, pure, no I/O:
  - `three_way_prices(row) -> ThreeWayPrices`: from a stored row's
    `first_side`, `first_odds`, `draw_odds`, `second_odds`,
    `first_market_prob`, `draw_market_prob`, `second_market_prob`, return
    `home_odds`, `draw_odds`, `away_odds` (American) and `home_probability`,
    `draw_probability`, `away_probability`, swapping first and second when
    `first_side` is `away`. A row whose market is not `moneyline_3way`, or
    with a draw value missing, raises `ValueError` (the `0059` check makes
    that a data error, never a display case).
  - `price_history_steps(rows) -> list[PriceStep]`: rows ordered by
    `fetched_at`, one book; keep the first row and every row where any of the
    three American prices changed, each step carrying `fetched_at` and the
    oriented prices and probabilities.

  *Done when:* `pytest tests/test_soccer_market.py` passes after being shown
  failing first, with cases for a home-first row, an away-first row (swapped),
  probabilities that sum to 1 after orientation, a non-three-way row and a
  missing draw raising, an unchanged run collapsing to one step, and an empty
  history.

  Also, in `api/app/core/soccer_records.py`:
  `team_records(results, season, competition, before) -> dict[str, SoccerRecord]`
  (`wins`, `draws`, `losses`), counting only `final` `REG` matches of that
  season and competition dated before `before`, by the stored 90-minute
  score (23a: league play, no extra time). A team with no such match reads
  0-0-0. Tests (failing first): a win, a draw and a loss for each side, a
  match on `before` itself excluded, another competition's match excluded
  (a promoted team's old league), another season excluded, and a
  non-final match excluded.

- [x] **Step 2 - Reads, service, schemas, router and the price gate.**
  - `api/app/repositories/soccer_slate.py`: `get_game_dates`,
    `get_games_on(date)`, `get_game(game_id)` (game id, season, week,
    competition, `game_date`, `start_utc`, status, both scores, both teams'
    `team_code` and `name`), `get_latest_three_way(game_ids)`,
    `get_three_way_history(game_id)`, and `get_final_results(seasons)`
    (season, competition, `game_date`, both `team_code`s and scores of
    `final` `REG` soccer matches, for the records). Odds reads filter `o.sport = 'soccer'`,
    `o.provider = 'pinnodds'`, `o.book = 'pinnacle'`,
    `o.market = 'moneyline_3way'`, `g.game_type = 'REG'` and
    `o.fetched_at < g.start_utc`, on the `repositories/nhl.py` `_CHOSEN_ODDS`
    shape. The provider is a literal until 23c's `PINNODDS` constant is on
    `master`; if it is by then, import it instead.
  - `api/app/schemas/soccer.py` (wire shape under Data / contracts),
    `api/app/services/soccer/slate.py` (a `SerialBuildCache` with NHL's
    5-minute TTL, `slate_date` and `adjacent_dates` from
    `app/core/slate_dates.py`) and `api/app/services/soccer/match_detail.py`.
  - `api/app/routers/soccer.py`, included in `app/main.py` at `/soccer`: 404
    with a message for an unknown match id, 503 when the cached build fails,
    as NHL does.
  - The gate: `Settings.soccer_prices_public: bool = False`. When
    `is_production(settings.api_env)` and the flag is off, the response
    carries `prices_shown: false` and every market and history field empty;
    otherwise prices are served. The gate is applied after the cached build,
    so one cache serves both.
  - Records: the slate service computes `team_records` once per
    (season, competition) on the slate date and attaches `home_record` and
    `away_record` to each slate game. The match detail reuses the slate
    game, so it carries them too, but the page does not show them.
  - Tests: the service's pure assembly (games plus market rows and records to
    the slate schema; a game with no rows reads `market: null`; records are
    the two teams' own in that competition), the gate both ways, and
    the router's 404 through the existing test client pattern.
  *Done when:* the API tests pass, and a local API (the selector-loop launcher;
  read-only against Neon) returns, for a stored 2026-27 matchday,
  `GET /soccer/slate?date=<that date>` with every match, its competition,
  both records and `market: null` (two teams' records checked by hand against
  their stored finals), and `GET /soccer/matches/<id>` with an empty history; the
  responses are shown.

- [x] **Step 3 - Web registries and the slate page.**
  - `web/src/types/soccer.ts`, `web/src/api/soccer.ts`,
    `web/src/hooks/useSoccer.ts` (query keys
    `['soccer', 'slate', date]` and `['soccer', 'match', id]`, `SLATE_STALE_MS`).
  - `SPORTS` gains `{ code: 'soccer', label: 'Soccer', prefix: '/soccer/',
    views: { slate: '/soccer' }, details: ['match'] }` (no Props or Model
    view); `SPORT_PAGES.soccer` has the slate and the match route;
    `SPORT_STATUS.soccer` and `SLATE_LEGENDS.soccer` say "No soccer picks",
    that prices are Pinnacle's via pinnodds with the margin removed, that
    scores are the 90-minute result, and nothing stronger; every other
    `Record<Sport, ...>` the compiler flags gets its soccer value.
  - `web/src/utils/soccerSlate.ts` (pure, tested beside it): competition
    labels for the five slugs (`eng.1` Premier League, `esp.1` LaLiga,
    `ger.1` Bundesliga, `ita.1` Serie A, `fra.1` Ligue 1), the row model
    (state, kick-off, teams by name, each team's record as `W-D-L` under
    its name, score when final, home/draw/away
    probability cells or the empty marker), the competition filter, and the
    summary the period line reads.
  - `SoccerSlatePage` and `components/soccer/SoccerSlateTable.tsx`, on
    `NhlSlatePage`: Match, Competition, Kick-off, Home, Draw, Away (each the
    de-vigged probability with the American price beneath), all in the gray
    text color; rows open the match page. Search registers command rows.
  - States: loading (`TableSkeleton`), error (`ErrorState` with retry), a
    date with no matches (with the next date link), a filter with no matches,
    no prices stored (each price cell shows the empty marker and the legend
    says "No prices stored yet"), and prices hidden by the gate (one line:
    "Prices are not shown on the public demo yet").
  *Done when:* the new web tests pass, `npm --prefix web run build` passes,
  and in the browser against the local API the Soccer tab appears in the
  sidebar and phone bar, `/soccer` shows a stored date's matches with each
  team's W-D-L under its name and the competition filter working, the no-prices state is visible, the empty date
  and the error state are shown, and the other sports' tabs still work
  (screenshots).

- [x] **Step 4 - Match page.**
  - `GamePageShell` accepts `soccer` and an optional props panel: with none,
    only the Matchup content renders (no empty Player props tab). NFL, NBA
    and NHL pages are unchanged.
  - `SoccerMatchPage` at `/soccer/match/:matchId`: crumb back to that date's
    slate, a hero with both team names (no logo, as `TeamLogo` has no soccer
    set) and the 90-minute score once final, a meta line (competition,
    season, kick-off, state).
  - `components/soccer/SoccerMatchMarket.tsx`: home, draw and away with the
    American price, the de-vigged probability and the snapshot time, in gray;
    an explicit "No prices stored for this match yet" state, and the gate's
    hidden state.
  - `components/soccer/SoccerPriceMovement.tsx`: the three de-vigged
    probabilities over time from the history steps (opening and latest beside
    the chart), with "No pre-kick-off price history is stored for this match"
    when there are fewer than two steps. A pure helper in
    `web/src/utils/soccerMatch.ts` shapes the series and is tested with
    fixed timestamps.
  - Not found (bad id, 404), loading and error states through
    `GameNotFound`, `GamePageState` and `ErrorState`.
  *Done when:* the helper tests pass, the build passes, and in the browser a
  stored upcoming match and a stored final both open from the slate, show
  the empty market and empty movement states, a bad id shows not found, and
  an NHL game page still shows its Player props tab (screenshots).

- [x] **Step 5 - Real prices and movement (gated: 23c merged to `master`).**
  Start only after 23c is merged to `master`, merged into this branch, and its
  ingest has stored `pinnodds` rows (more than one snapshot for some
  upcoming match). Replace the provider literal with `PINNODDS` if not done.
  Then, read-only against Neon: the slate shows each priced match's three
  probabilities summing to 100% (rounding aside) and matching a direct
  `sport_game_odds` read for two matches; a match page shows the latest price
  and a movement chart with at least two points matching the stored
  snapshots; a match without rows still shows the empty state; with
  `API_ENV=production` and the flag off locally, both endpoints return
  `prices_shown: false` and no prices. Update the local interview guide if
  present (never staged).
  *Done when:* those checks are shown with screenshots and the read-only
  query output, and Verify passes.

- [x] **Step 6 - Repair the independent review's F-102 and F-103.** Restore
  `web/src/pages/howItWorksContent.ts` and `web/src/utils/slateLegend.ts` to
  their `ce518327` lines for the other sports, re-adding only the `soccer`
  entries, and say the soccer model "will be backtested" (23e has not
  started). F-104 stays `unverified` (a lead, not a defect).
  *Done when:* `git diff ce518327` on both files shows added lines only,
  Verify passes, and a fresh independent review of the new checkpoint passes.

## Files / areas

- New (API): `api/app/core/soccer_market.py`, `api/app/core/soccer_records.py`,
  `api/app/repositories/soccer_slate.py`, `api/app/services/soccer/__init__.py`,
  `api/app/services/soccer/slate.py`, `api/app/services/soccer/match_detail.py`,
  `api/app/schemas/soccer.py`, `api/app/routers/soccer.py`,
  `api/tests/test_soccer_market.py`, `api/tests/test_soccer_records.py`,
  `api/tests/test_soccer_slate.py`.
- Changed (API): `api/app/main.py` (router), `api/app/config.py`
  (`soccer_prices_public`), `api/app/core/rate_limits.py` and
  `api/tests/test_rate_limits.py` (`/soccer/slate` joins the other slates'
  heavy limit, since it builds one date at a time behind the same cache).
- New (web): `web/src/types/soccer.ts`, `web/src/api/soccer.ts`,
  `web/src/hooks/useSoccer.ts`, `web/src/utils/soccerSlate.ts` and
  `.test.ts`, `web/src/utils/soccerMatch.ts` and `.test.ts`,
  `web/src/pages/SoccerSlatePage.tsx`, `web/src/pages/SoccerMatchPage.tsx`,
  `web/src/components/soccer/SoccerSlateTable.tsx`,
  `web/src/components/soccer/SoccerMatchMarket.tsx`,
  `web/src/components/soccer/SoccerPriceMovement.tsx`, page CSS as needed.
- Changed (web): `web/src/utils/sportNav.ts`, `web/src/routes/sportPages.tsx`,
  `web/src/pages/howItWorksContent.ts`, `web/src/utils/slateLegend.ts`,
  `web/src/utils/home.ts`, `web/src/utils/slateCommand.ts`,
  `web/src/utils/slateCommandRows.ts`,
  `web/src/components/shared/GamePageShell.tsx`, and their existing tests
  where a sport list is asserted.
- **Ownership with 23c.** 23c owns `app/repositories/soccer.py`,
  `app/core/odds_providers.py`, migration `0061`, the pinnodds ingest and
  name map, and every soccer write to `sport_game_odds`. 23d touches none of
  those: its reads live in `soccer_slate.py`. Both edit `app/config.py`
  (different fields) and may touch `AGENTS.md`; whichever lands second
  merges by hand. 23d adds no command, so it does not edit
  `docs/commands.md`.
- Read for patterns: `api/app/services/nhl/slate.py`,
  `api/app/services/nhl/game_detail.py`, `api/app/repositories/nhl.py`
  (`_CHOSEN_ODDS`, `_served_games`), `api/app/services/serial_build_cache.py`,
  `web/src/pages/NhlSlatePage.tsx`, `web/src/pages/NhlGamePage.tsx`,
  `web/src/components/nhl/NhlSlateTable.tsx`,
  `web/src/components/nhl/NhlGameMarket.tsx`, `api/app/core/nhl_records.py`,
  `web/src/components/nfl/NflLineMovementChart.tsx`.

## Data / contracts

**`GET /soccer/slate?date=YYYY-MM-DD`** (date optional; the nearest stored
Eastern date, as NHL):

```json
{
  "date": "2026-11-29", "previous_date": "2026-11-28", "next_date": "2026-12-02",
  "prices_shown": true,
  "games": [{
    "game_id": 123, "competition": "eng.1", "season": 2026, "week": 13,
    "game_date": "2026-11-29", "start_utc": "2026-11-29T14:00:00Z",
    "status": "scheduled", "home_score": null, "away_score": null,
    "home_team": "359", "home_team_name": "Arsenal",
    "away_team": "363", "away_team_name": "Chelsea",
    "home_record": { "wins": 9, "draws": 2, "losses": 1 },
    "away_record": { "wins": 6, "draws": 4, "losses": 2 },
    "market": null
  }]
}
```

`market`, when a pre-kick-off `moneyline_3way` row exists and prices are
shown: `{ "book": "pinnacle", "fetched_at", "home_odds", "draw_odds",
"away_odds", "home_probability", "draw_probability", "away_probability" }`
(American odds as integers, probabilities in 0..1 summing to 1). Keys are
shown in snake case for reading; on the wire they are camel case
(`gameId`, `homeProbability`, `pricesShown`), because the schemas extend a
`_CamelModel` like `app/schemas/nhl.py` does.

**Records**: each team's wins, draws and losses in that match's
competition and season, from `final` matches dated before the slate date
(the Eastern `game_date`), by the stored 90-minute score. Shown on the slate
as `W-D-L` (for example `9-2-1`), in gray.

**`GET /soccer/matches/{game_id}`**: one slate game plus `price_history`, the
`price_history_steps` output (`fetched_at` and the six oriented values per
step), empty when prices are hidden or none are stored. 404 for an unknown or
non-soccer id.

**Statuses** follow 23b (`soccer_status`): the page maps them through the
shared `gameState` labels; postponed matches sit with upcoming ones as the
NHL slate does.

**Price gate.** `Settings.soccer_prices_public` (env
`SOCCER_PRICES_PUBLIC`, default false), read only through `Settings`. Off in
production: `prices_shown: false`, `market: null`, `price_history: []`.
Turning it on is a Render dashboard value the owner sets after pinnodds
agrees; never committed as true.

**Terms (23a).** Only per-match prices, derived probabilities and that match's
own movement from our snapshots. No endpoint returns more than one date's
slate or one match's history; no export, download or Ask Lineform tool.

**Snapshot decision: none.** The slate is a few reads over at most about 45
matches on a full weekend date and their latest row; a match history is one
row per 6-hourly snapshot (about 30 a week). That is far below the NFL and
NHL builds that needed `report_snapshots`, so a `SerialBuildCache` with NHL's
TTL is enough, and no ingest has to refresh a stored copy.

## Testing

Test gate on. Test first for `app/core/soccer_market.py` and
`app/core/soccer_records.py`. Service assembly
and the price gate get pytest cases without a database; the router's 404 uses
the existing test-client pattern. Web pure helpers (`soccerSlate.ts`,
`soccerMatch.ts`) get Vitest tests with fixed timestamps; components and
routing are checked in the browser, not unit-tested. The repository SQL is
checked by the Step 2 local read against Neon (read-only). Final gate is
Verify: `npm --prefix web run verify && cd api && python -m pytest`.

Baseline at `0e5627ae` (2026-12-02, this worktree, before any change):
Verify passed. The web half (typecheck, 1,971 Vitest tests, build) exited 0,
and 6,929 API tests passed with the main folder's `api/.venv` and this
worktree's own `api/app/.env` (no test connects).

## Notes for the AI

- **No spend, no writes.** No pinnodds, The Odds API, Odds-API.io or
  PrizePicks call in this item; every Neon access is a read. Never run a
  migration.
- **Never edit 23c's worktree**; read its spec only. Step 5 waits for 23c on
  `master`.
- **Local API** needs the selector-loop launcher on Windows (memory note).
  This worktree has `api/app/.env`; use the main folder's `api/.venv`.
- **Invariants:** every soccer read filters `sport = 'soccer'` on every
  joined `sport_*` table and the odds provider and book explicitly; the
  pre-kick-off filter (`fetched_at < start_utc`) applies to both the latest
  row and the history. Run `/invariants-review` before `/complete`.
- **Gray only.** Use the theme's muted text variables; no green, red or
  amber for any soccer number, and no LOCK or VALIDATED labels.
- **Team display.** `team_code` is a numeric ESPN id, so every visible label
  uses `sport_teams.name`; the id is never shown.
- **Interview guide** (local, never staged): soccer gains a read-only slate
  and match page with stored Pinnacle prices (Step 5), gray, no model; keep
  soccer "in progress".
- Writing: no em dashes in code comments, docs, Findings or commits.

## Decisions (owner, 2026-12-02)

1. **Prices before pinnodds agrees:** the default stands. Production hides
   soccer prices for everyone until `SOCCER_PRICES_PUBLIC` is set; the owner
   sees them locally.
2. **Match route:** `/soccer/match/:id`, with API `/soccer/matches/{id}`.
3. **Records:** win-draw-loss on the slate, per competition and season
   (Step 1 helper, Step 2 API, Step 3 display); not on the match page hero.

## Findings

- **Step 2 evidence (2026-12-02).** The done-when was checked by calling the
  services from a scratchpad script in a read-only Neon transaction, not
  through a running API, because `/implement` starts no server. The route,
  the 404 and the production gate are covered by the TestClient tests.
  - 2026-11-29: 20 matches across all five leagues, all final, previous date
    2026-11-28 and next 2026-11-30, every `market` null (no `pinnodds` rows
    yet).
  - Udinese's 1-3-8 going into 2026-11-29 matches a direct count of their
    Serie A 2026 finals before that date.
  - With no date requested, the slate picks 2026-12-02 (10 matches). The
    detail for match 184298 (Real Sociedad v Real Madrid) has both records,
    `market` null and an empty `priceHistory`. An unknown id returns None,
    which the route turns into a 404.
  - API suite: 6,958 passed.
- **Step 3 evidence (2026-12-02).** Local API from this worktree (port 8000,
  read-only against Neon) and the `web-dev` preview (3011). The app routes by
  hash, so pages live at `/#/soccer`.
  - `/#/soccer?date=2026-11-29`: 20 finals with "Full time", the 90-minute
    score and both records, the "No prices stored yet" note, all five
    leagues in the filter. LaLiga filters to 4 matches and adds
    `&league=esp.1`.
  - `/#/soccer` picks 2026-12-02: 10 matches, a started match reads "Kicked
    off", and nine matches show gray prices. A `?league=fra.1` with no
    Ligue 1 match that day shows the per-league empty state, 2026-07-01 shows
    the empty date with "Next slate: Sat, Aug 15", and with the API stopped
    the page shows the error with Retry.
  - Phone (375 px): two-line rows, with league and H/D/A prices on line 2.
  - The NHL slate still loads, and a slate row opens the match frame
    (`/#/soccer/match/184299`, back link to its date).
- **pinnodds rows already in Neon (read-only count, 2026-12-02).** 23c's
  session stored one board at 18:29 UTC: 58 `pinnodds` rows over 58 matches
  (eng.1 19, esp.1 11, fra.1 9, ger.1 9, ita.1 10). The 2026-12-02 slate
  reads nine of them, and each one's three probabilities sum to 1. Step 5
  still waits for 23c on `master` and for more than one snapshot per match.
- **Beyond the spec in Step 3.** Soccer's own state rule (`final` and
  `abandoned`, which the shared rule would read as "Result pending"), the
  `boardRecord.ts` and `sportPages.tsx` type fixes for a sport with no Props
  or Model page, the sport-list tests in `sportNav.test.ts` and
  `shellShortcuts.test.ts`, and a minimal `SoccerMatchPage` frame so slate
  links resolve before Step 4.
- **Step 4 evidence (2026-12-02).** Same local servers.
  - `/#/soccer/match/184299` (Manchester City v Leeds, priced): home on the
    left, "Kicked off", the meta line (Premier League, 2026-27 season,
    kick-off, state), Market 59.0% -155 / 22.6% +330 / 18.5% +425 with the
    Pinnacle snapshot time, and "No pre-kick-off price history is stored" (one
    snapshot only).
  - `/#/soccer/match/184274` (Udinese v Fiorentina, final): 1-0, "Full time ·
    90 minutes", "No prices stored for this match yet".
  - Ids `999999999` and `abc` show "Match not found" with the Soccer crumb;
    an NHL game page still shows Matchup and Player props tabs and "← NHL
    slate". The phone layout stacks the three outcomes.
  - The chart itself has not drawn on real data yet (one snapshot per match);
    `soccerMatch.test.ts` covers its geometry, and Step 5 checks it live.
  - Web: 1,996 tests and the build pass.
- **Step 5 progress (2026-12-02, after 23c reached `master` as `ce518327`).**
  `master` is merged into this branch (clean, not yet committed), and the
  odds reads now take 23c's `PINNODDS` constant. Read-only checks through
  the real app against Neon:
  - 2026-12-06: 16 matches, all priced, each one's three probabilities sum
    to 1. Genoa v Torino (126 / 221 / 262; 0.4295 / 0.3024 / 0.2681) and
    Osasuna v Elche (111 / 254 / 265; 0.4600 / 0.2742 / 0.2659) match the
    latest `sport_game_odds` row to four decimals.
  - Production with `SOCCER_PRICES_PUBLIC` off: the slate returns
    `pricesShown: false` with no market on any of the 16, and match 184338
    returns no market and an empty history. With the flag on, all 16 show.
  - At that point only one pinnodds run was stored (58 rows at 18:29 UTC),
    so the movement check waited for a second run (below).
  - API suite after the merge: 7,024 passed.
- **Step 5 movement (2026-12-02).** With the owner's yes, one real
  `python -m app.ingest.pinnodds_soccer` run at 20:17 UTC (this branch's
  merged 23c code, the key passed from the main folder's `.env` as an
  environment variable, never printed): 1 request, 88 matched, 88 written,
  exit 0. Neon now holds two runs (58 and 88 rows).
  - Seven upcoming matches have two different pre-kick-off prices. Osasuna v
    Elche (184339): the API's two steps (111 / 254 / 265 at 18:29, then
    110 / 254 / 267 at 20:17, probabilities 0.4600 / 0.2742 / 0.2659 to
    0.4618 / 0.2740 / 0.2642) match the stored rows exactly, and the page
    draws three gray lines with "Pinnacle · 1 change" and 46.0% → 46.2%,
    27.4% → 27.4%, 26.6% → 26.4%.
  - Tottenham v Fulham (184308) has two snapshots with the same price, so it
    collapses to one step. Its note said "No pre-kick-off price history is
    stored", which was wrong for a stored, unchanged price, so the panel now
    says "The price has not changed since it was first stored". A match
    with no rows (Udinese v Fiorentina) keeps the original note.
  - Local interview guide (untracked) updated: soccer's slate and match page
    built on a branch, not merged or deployed.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":27858,"specSha256":"1adc4dec24bc6a8910af9d7380154aae3fb74392c58c4aa6f13fca9c4a613245","branch":"refs/heads/feature/soccer-slate-and-match-page","head":"3276f8e7c7e6a6482daf49d3a0991799df6c7836","baseRef":"refs/heads/master","baseCommit":"ce51832775900f7cd230888f2001058124796a81","sourceTree":"1655445086cc8fa71043d9991b59b0195785e927","landing":"local-merge","absentOptional":[]} -->

## Findings

### 23d/F-102 [P3] closed - Unrelated quote churn adds redundant `\'` escapes to other sports' copy

**File:** web/src/pages/howItWorksContent.ts:18-19; web/src/pages/howItWorksContent.ts:28; web/src/pages/howItWorksContent.ts:34; web/src/utils/slateLegend.ts:24; web/src/utils/slateLegend.ts:49; web/src/utils/slateLegend.ts:79
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The 23d diff rewrote six existing tennis, NFL, NBA and NHL strings from single to double quotes but kept the `\'` escape inside them. The rendered text was unchanged, but the change was outside the feature's scope and read as an editing slip.
**Suggested fix:** Revert those lines to their `ce518327` form and keep only the new `soccer` entries.
**Resolution:** Fixed 2026-12-02 in 23d Step 6: both files restored from `ce518327` and only the `soccer` entries re-added. Closed 2026-12-02 by /audit independent (fresh subagent, target 3276f8e7): both diffs are additions only, and no existing string changed.

### 23d/F-103 [P3] closed - The soccer How it works copy said a model "is being backtested" before 23e had started

**File:** web/src/pages/howItWorksContent.ts:40
**Found:** 2026-12-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** 23e is unchecked in the build plan, so public copy describing the backtest as in progress was a small overclaim.
**Suggested fix:** Say it is planned.
**Resolution:** Fixed 2026-12-02 in 23d Step 6: the copy reads "None yet. A team-strength model will be backtested against closing prices before anything is shown." Closed 2026-12-02 by /audit independent (fresh subagent, target 3276f8e7).

F-104 [P3] (each uncached match-page request reads a season of final results the page does not show) stays `unverified` in the live ledger as a lead.

## Independent review

**Status:** passed
**Target commit:** 3276f8e7c7e6a6482daf49d3a0991799df6c7836
**Base commit:** ce51832775900f7cd230888f2001058124796a81
**Base ref:** refs/heads/master
**Spec hash:** 1adc4dec24bc6a8910af9d7380154aae3fb74392c58c4aa6f13fca9c4a613245
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-02T21:23:19Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-02T21:26:46Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

A first review of checkpoint `d84d1456` (2026-12-02T21:17:48Z) also passed and raised F-102, F-103 and F-104; Step 6 repaired the first two and this second, full review of the new checkpoint closed them.

### Commands

- `git rev-parse HEAD`: pass (equals Target commit)
- `git merge-base refs/heads/master HEAD`: pass (equals Base commit)
- `sha256sum blueprint/context/current-feature.md`: pass (equals Spec hash; spec is tracked, no snapshot field)
- `git status --porcelain --untracked-files=all`: pass (only `blueprint/context/review.md` and `blueprint/context/findings.md` differ)
- `git diff ce518327 3276f8e7` (44 files, +2199/-32): reviewed in full
- `npm --prefix web run verify`: pass (typecheck, 133 files / 1,996 Vitest tests, build)
- `api/.venv python -m pytest` from `api/`: pass (7,024 passed)

### Evidence

- API reads (`repositories/soccer_slate.py`) filter `sport = 'soccer'` on `sport_games`, both `sport_teams` joins and `sport_game_odds`, plus `provider = PINNODDS`, `book = 'pinnacle'`, `market = 'moneyline_3way'`, `game_type = 'REG'` and `fetched_at < start_utc` for both the latest row and the history; SQL is parameterised.
- Price gate: `prices_shown` hides prices only in production with the flag off; it is applied after the shared `SerialBuildCache` through `model_copy`; the match route skips the history read when hidden (route test asserts it). No other served route reads soccer odds.
- `soccer_records.team_records` and `soccer_market` are pure and tested; router 404 and the production gate are covered through TestClient.
- Web: registries, slate and match pages follow the NHL pattern; prices and movement lines use muted theme variables only; team ids are never shown; pure helpers have Vitest tests with fixed timestamps; no `.only`, `.skip` or todo tests.
- `GamePageShell` keeps NFL/NBA/NHL labels and tabs unchanged; soccer renders the matchup without tabs.
- `howItWorksContent.ts` and `slateLegend.ts` diffs are additions only (F-102), and the soccer model copy is in the planned tense (F-103).

### Findings

- F-102 [P3] closed (re-reviewed: additions only)
- F-103 [P3] closed (re-reviewed: planned-tense copy)
- F-104 [P3] unverified (lead, re-examined; no timing evidence)
- No new findings; no P0 or P1 open or fixed.

### Remaining risk

- Check was not required and not run; no browser or live-API run in this review, so the repository SQL and page rendering rest on the builder's recorded Step 2-5 evidence and the unit tests.
- No lint command is configured for either app.
- F-104: uncached match-page requests read a season of final results (and, when prices are hidden, the latest market row) that the page does not display; latency not measured.

## Try it now

1. From `api/`, start the API with the Windows selector-loop launcher (plain `uvicorn` fails on this machine), then `npm --prefix web run dev` from the repo root.
2. Open `http://localhost:3001/#/soccer` (the app routes by hash). Expect the nearest stored date's matches across the five leagues, each team's W-D-L under its name, a league filter, and gray Home / Draw / Away cells showing a probability over the American price, or `--` when no price is stored.
3. Pick a priced upcoming match. Expect the market panel with the Pinnacle snapshot time, and a gray three-line movement chart once two different prices are stored (otherwise a note saying the price has not changed, or that no history is stored).
4. Wrong would be: a green or red number, an ESPN team id shown as a name, a "Result pending" label on a finished soccer match, or prices on the public demo before `SOCCER_PRICES_PUBLIC` is set.
