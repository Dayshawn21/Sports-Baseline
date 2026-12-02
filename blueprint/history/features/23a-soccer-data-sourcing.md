# Feature: Soccer data sourcing

**From build-plan:** feature 23a
**Build attempt:** 1
**Status:** verified - all six steps done; Verify passed 2026-12-02; ready for `/complete`; 2 of 3 pinnodds requests spent
**Branch:** `feature/soccer-data-sourcing`
**Worktree:** `.claude/worktrees/23a-soccer-data-sourcing` (the main folder
stays on `master` for other sessions)

## Goal

Choose the leagues and sources soccer will be built on, and make the
structural decisions 23b to 23e depend on, before any ingest exists. This is
what 45a did for NHL: the source decides the schema.

Three things are already settled and are not reopened here:

- **Odds source: pinnodds** (owner's choice, 2026-12-02). This item only
  measures it: markets, period rules, request cost, and what its terms let the
  public demo show.
- **Draw storage: `moneyline_3way`** in `sport_game_odds` (feature 22,
  migration `0059`, applied on Neon 2026-12-02).
- **Blend: `app/core/outcome_blend.py`** (feature 22) for any later model.

## In scope

- **Leagues.** A short list of candidates with coverage evidence from Steps 1
  to 3, for example the English Premier League alone, a few top European
  leagues, or MLS. The owner picks; the spec does not.
- **Fixture and result sources.** Evaluate each candidate on: free (and
  whether a key or account is needed), coverage of the candidate leagues for
  2023-24 through the live 2026-27 season, final scores, kickoff times in UTC,
  postponed and abandoned matches, stable team and match ids, freshness after
  full time, team-stat columns (goals, shots, shots on target, xG if any),
  whether it works from GitHub Actions runners, and terms. Candidates:
  - football-data.co.uk season CSVs (results, and historical odds columns)
  - football-data.org v4 API (free tier needs a registered key)
  - ESPN's public site API (`.../soccer/<league>/scoreboard`, `summary`), as
    NBA and NHL use for injuries
  - openfootball JSON (community, public domain)
  - API-Football's free tier, FBref and Understat: record terms and access;
    reject them for ingest when terms or scraping rule them out
- **pinnodds soccer probe.** At most three requests in total across the whole
  item, using `PINNODDS_API_KEY` from `api/app/.env` (never printed or logged).
  Record:
  - soccer's `sport_id`, and the league names and ids for the candidate leagues
  - whether the full-game moneyline has a draw price, and its field names
  - which period (`num_0` or otherwise) is regulation time (90 minutes plus
    stoppage), as opposed to extra time or penalties
  - totals and handicap lines (including Asian quarter lines), and whether
    opening and closing prices appear
  - the response size and requests per run for one refresh of the chosen
    leagues
- **Request budget (binding).** pinnodds is a trial key with 100 requests a
  day, shared with the tennis coverage probe (`fix/tennis-odds-coverage-probe`,
  1 request a run) and any tennis ingest that follows it. Propose a soccer
  refresh schedule with its daily count and at least 20 requests of headroom.
  If none fits, give the owner the options with their cost (fewer runs, fewer
  leagues, a paid plan) and do not choose for them.
- **Display terms.** pinnodds' terms forbid making "the raw feed or bulk data
  available to third parties" without written agreement. Record the rule 23c
  and 23d must follow on the public demo (per-match prices and derived
  probabilities only; no bulk export, raw endpoint or Ask Lineform tool
  returning odds tables), and whether the owner should ask pinnodds first.
- **Historical closing odds.** pinnodds is "not an odds archive", so 23e needs
  another history source. Check football-data.co.uk's Pinnacle closing columns
  (`PSCH`, `PSCD`, `PSCA` and the closing totals columns) for each candidate
  league and season: column presence, missing-value rate, and terms. Name the
  fallback if coverage is thin (forward collection from 23c only).
- **PrizePicks soccer probe.** One bounded leagues read and one board read
  through the app's own helpers, honoring `Retry-After` on a 429. Record the
  soccer league names, posted stat names with line counts, and odds types.
  Record only; soccer props are a later sub-item, not part of 23.
- **The Odds API, as the fallback only.** From the free `/sports` list,
  confirm the candidate leagues' `soccer_*` keys and that the head-to-head
  market is three-way. **Spend no credits.**
- **Structural decisions** for 23b to 23e (Step 5).
- **Record the decision** in `blueprint/project-plan.md`'s soccer data-sources
  row after showing the exact edit for approval, then regenerate
  `project-overview.md` with the `overview` skill.

## Out of scope

- Any ingest, migration, `sports` seed row, `Settings` field or app code
  (23b onward). Probes are throwaway scripts in the session scratchpad, never
  under `api/`.
- Spending The Odds API credits, starting a paid trial, or creating any
  account or key. If a candidate needs one (football-data.org, API-Football),
  record that and leave sign-up to the owner.
- Changing the tennis probe, tennis ingest, or any other sport's schedule.
- Soccer props ingest, injuries, lineups, and any model work (23e and later).
- Cup competitions with extra time, unless Step 5 decides otherwise.

## Build loop

Build one step at a time, never the whole feature at once.

1. Plan the step before running anything.
2. The AI runs just that step's probes and writes its Findings.
3. It shows the diff (not full files); you read it.
4. You approve, then choose whether to commit a checkpoint or roll straight
   on. Checkpoints are optional; `/complete` makes the real feature commit.

There is no `blueprint/config.json`, so review is per step and checkpoints
are the per-step choice above.

## Build steps

Each step records its evidence under **Findings** below, so the archive
carries it.

- [x] **Step 1 - Leagues, fixtures and results** - probe each fixture and
  result candidate for one completed 2025-26 matchday and one 2026-27
  matchday in each candidate league, including one postponed match if one
  can be found. *Done when:* Findings has a comparison table with a row per
  candidate and every column filled or marked unknown with a reason, a
  recommended source and a fallback, and a league shortlist with each
  league's coverage across sources.
- [x] **Step 2 - pinnodds soccer probe and budget** - at most three
  requests. *Done when:* Findings names the soccer `sport_id` and the
  candidate leagues' ids, shows one sample match's three-way prices with
  field names, states which period is regulation time, lists the totals and
  handicap markets seen, records requests spent, and gives a daily budget
  table (tennis probe, proposed soccer schedule, headroom) or the owner's
  options. It also states the display rule from the terms.
- [x] **Step 3 - Historical closing odds and the fallback** - football-data.co.uk
  CSVs for the shortlisted leagues, 2022-23 through 2025-26, and The Odds
  API's free `/sports` list. *Done when:* Findings gives a per-league,
  per-season table of Pinnacle closing three-way coverage (rows, missing
  rate) and closing totals, the terms note, and the `soccer_*` keys, with
  `x-requests-remaining` unchanged before and after.
- [x] **Step 4 - PrizePicks soccer probe** - one leagues read and one board
  read. *Done when:* Findings lists the soccer league names, every posted
  stat name with its line count, and the odds types, or records that no
  soccer board was posted.
- [x] **Step 5 - Structural decisions** - each with a one-paragraph rationale.
  *Done when:* Findings settles:
  - **League representation.** `sport_games` has no league column today
    (`sport`, `season`, `week`, `game_type`, `game_date`, `start_utc`, team
    ids, scores, `status`, NHL's `end_period`). Choose between one `soccer`
    sport with a new competition column, reusing `sport_teams.conference`,
    or one sport code per league, and say what 23b's migration adds.
  - **Id keys.** Which source ids become `source_game_id` and `team_code`,
    and how pinnodds and the history source's team names map to them
    (a stored alias table or a pure name map).
  - **Season convention** (start year for August to May leagues; MLS if
    shortlisted), and which seasons 23b backfills as development, holdout and
    prior.
  - **Regulation time.** Scores stored as the 90-minute result; league
    matches only, or how cup extra time and penalties would be kept apart.
  - **Postponed and abandoned matches**, and the status values 23b stores.
  - **Week unit** for later per-period checks (matchweek, or the
    Monday-to-Sunday Eastern week NBA and NHL use).
- [x] **Step 6 - Record in the plan** - show the exact `project-plan.md`
  edit (the soccer data-sources row, plus any sentence Step 5 needs), apply it
  on approval, and regenerate `project-overview.md`. *Done when:* the plan's
  soccer row names the chosen sources, the overview matches, `git diff`
  touches only `blueprint/` files, and Verify passes.

## Files / areas

- `blueprint/context/current-feature.md` - this spec and its Findings.
- `blueprint/project-plan.md` - the soccer data-sources row (Step 6).
- `blueprint/context/project-overview.md` - regenerated (Step 6).
- `blueprint/build-plan.md` - 23a to 23e were added with this spec.
- Read only: `api/app/db/migrations/versions/0039_shared_team_sport_tables.py`,
  `0049_nhl_games_and_box_scores.py`, `0059_sport_game_odds_three_way.py`,
  `api/app/core/outcome_blend.py`, the PrizePicks helpers in `api/app/ingest/`,
  and, for pinnodds request and response shape, the tennis probe in
  `.claude/worktrees/fix-tennis-odds-coverage-probe/api/app/core/pinnodds_tennis.py`
  (`GET https://pinnodds.com/kit/v1/prematch/fixtures?sport_id=<id>`, header
  `x-portal-apikey`).
- Scratchpad only: probe scripts and raw responses. Raw pinnodds bodies are
  never committed (terms), only counts, field names and one sample match.

## Data / contracts

No contract changes. Step 5's decisions become 23b's contract:

- `sports` gets `soccer` (or per-league codes) in 23b, not here.
- `sport_game_odds` already accepts `moneyline_3way` with `draw_odds` and
  `draw_market_prob`, filled exactly for that market and with `line` NULL.
  23c writes it through the shared writer; nothing changes here.

## Testing

No app code, so no new tests. Verify runs once at Step 6 as the final gate:
`npm --prefix web run verify && cd api && python -m pytest`. Baseline on
`master` at `f99e117d` (2026-12-02): passed, with web typecheck and build,
1,971 web tests and 6,873 API tests.

## Notes for the AI

- **Secrets.** Read `PINNODDS_API_KEY` from `api/app/.env` inside the probe
  script. Never echo it, put it in a URL you print, or write it to a Findings
  line. Reduce a failed request to a category (`http_429`, `network_error`).
- **Request discipline.** Count every pinnodds and PrizePicks request in
  Findings. Stop at three pinnodds requests even if a step is incomplete, and
  report what is missing.
- **Probes are throwaway.** They live in the scratchpad, per coding standards
  ("one-off diagnostic scripts do not belong in `api/`").
- **Keep soccer off Odds-API.io.** From 2027-01-05 its free plan is 100
  requests a day, already shared by tennis, NFL and NHL.
- **Owner decisions** (leagues, any sign-up, a paid plan, asking pinnodds
  about display) are presented with evidence and left to the owner.
- **Interview guide.** A source choice for a new sport is an architecture and
  data-provider change: update `docs/SportApp-Employer-Interview-Guide.md`
  (local, untracked, never staged) at Step 6 if it exists, describing soccer
  as planned, not shipped.
- Writing rules: no em dashes in Findings or plan edits.

## Findings

Filled in by Steps 1 to 5.

### Step 1 - Leagues, fixtures and results

Probed 2026-12-02 from this PC. Matchdays: 2025-26 on 14-15 March 2026, and
2026-27 on 28-29 November 2026 (MLS: 13 September 2025 and 18 October 2026),
plus spot checks of 2023-24 and 2024-25. Requests: about 50 to ESPN, about 20
to football-data.co.uk, 10 to openfootball on GitHub, 1 anonymous request each
to football-data.org and API-Football. No pinnodds, PrizePicks or The Odds API
requests.

| Candidate | Free, key | Seasons | Scores, kickoff | Postponed | Ids | Team stats | Freshness | GitHub Actions | Terms |
|---|---|---|---|---|---|---|---|---|---|
| **football-data.co.uk** season CSVs (`mmz4281/<yyyy>/<E0,SP1,D1,I1,F1>.csv`; MLS in `new/USA.csv`) | yes, keyless | every candidate league back to the 1990s; 2023-24 and 2024-25 E0 had 380 rows each; 2025-26 complete (380/380/306/380/306); 2026-27 through 29-30 Nov (EPL 120 rows = 12 full matchdays) | `FTHG`, `FTAG`, `FTR`, half time; `Date` (dd/mm/yyyy) and `Time` in **UK local time** (12:30 on 22 Aug 2026 = 11:30Z on ESPN) | played matches only; a postponed fixture appears once, on the date it is played | **none**: team names only (`Man United`, `Nott'm Forest`) | shots, shots on target, fouls, corners, cards; **`HxG`/`AxG` from 2026-27** (not in 2025-26) | next morning: 2026-27 EPL file modified 30 Nov 08:54 UTC after the 29 Nov games | not tested; plain static HTTPS file | free download; no API terms page; see Step 3 |
| **ESPN site API** (`site.api.espn.com/apis/site/v2/sports/soccer/<eng.1,esp.1,ger.1,ita.1,fra.1,usa.1>/scoreboard?dates=YYYYMMDD`, `summary?event=`) | yes, keyless, unofficial | 2023-24 through 2026-27 all returned events; `season.year` is the start year (2025 for 2025-26; 2026 for MLS 2026) | competitor `score`, `date` in UTC (`2026-11-28T15:00Z`); status `STATUS_FULL_TIME` | 20 EPL team schedules for 2025 showed 646 matches, all `STATUS_FULL_TIME`: a rearranged match keeps one event id, dated when played. No live postponed event found in the probe windows, so the pre-match status name is unknown | numeric event ids (`401879227`), team ids (`357` Leeds), team `abbreviation` (`LEE`) | `summary` boxscore per team: shots, shots on target, possession, saves, corners, cards, passes, tackles; **no xG** | live (scoreboard 0.06-0.3 s) | already used from Actions for NBA and NHL injuries; soccer not tested | undocumented; same as the existing ESPN feeds |
| openfootball `football.json` (GitHub raw) | yes, keyless, public domain | 2025-26 incomplete (EPL 353 of 380 with a score); 2026-27 stops at matchday 5 (EPL 45 scored) | `score.ft`, date and local time | none | **none**: names (`Manchester United FC`) | none | stale (weeks behind) | yes (GitHub raw) | public domain. **Rejected**: stale and incomplete |
| football-data.org v4 | free tier needs a registered key (anonymous request returned 403, `x-authenticated-client: anonymous`) | not probed without a key | per its pricing page: 12 competitions, 10 calls a minute, **scores delayed** | unknown (no key) | its own ids | not in free (Statistics is a paid add-on) | delayed on free | unknown | registration required. **Not recommended**: needs sign-up, adds nothing over ESPN |
| API-Football | free tier needs a key (403 `Missing application key`) | free plan limits the available seasons | n/a | unknown | its own ids | yes (paid depth) | live | unknown | 100 requests a day, no card. **Not recommended**: needs sign-up; the season limit blocks a backfill |
| FBref / Understat | free to browse | n/a | n/a | n/a | own ids | FBref lost its Opta advanced data in January 2026; Understat has no API (JSON embedded in pages) | n/a | n/a | scraping only. **Rejected** for ingest |

**Recommendation.**

- **Fixtures, kickoff times, results and ids: ESPN's site API.** It is the
  only free keyless source with stable match and team ids, UTC kickoffs and
  upcoming fixtures, and the repo already calls ESPN from GitHub Actions. One
  scoreboard call per league per date. Date ranges (`20250801-20260531`)
  return nothing for soccer, but a month (`dates=202603`) works (32 EPL events),
  so a season backfill is about 10 calls per league.
- **Fallback, and the history and xG source: football-data.co.uk.** Complete
  results back to the 1990s, shots and, from 2026-27, xG, plus odds history
  for 23e (Step 3). No ids, and UK local times, so it joins to ESPN by date and
  a team-name map (Step 5).
- **Throttle ESPN.** After about 40 soccer calls in a few seconds, `fra.1`
  returned 403 twice and recovered within minutes. 23b should pace calls (for
  example one a second) and treat 403 as retryable.

**Pinnacle history warning (detail in Step 3).** The 2026-27 football-data.co.uk
files carry no Pinnacle columns (`PSH`, `PSCH` and so on are gone; the books
listed are Bet365, Betfair, BetVictor, Betway, Paddy Power, Sky Bet, Betfair
Exchange and the max and average). 2023-24 and 2024-25 E0 have `PSCH` on all
380 rows. Step 3 found that 2025-26 stops in mid-January 2026, so Pinnacle
closing history ends there, and pinnodds (from 2026-11-18) is the only Pinnacle
source after it.

**League shortlist** (for the owner to choose; Step 2 adds pinnodds coverage
and request cost):

| League | ESPN slug | football-data.co.uk | Season shape | Coverage note |
|---|---|---|---|---|
| English Premier League | `eng.1` | `E0`, full columns | Aug-May, 380 matches | complete in both; the deepest betting market |
| La Liga | `esp.1` | `SP1` | Aug-May, 380 | complete in both |
| Bundesliga | `ger.1` | `D1` | Aug-May, 306 | complete in both |
| Serie A | `ita.1` | `I1` | Aug-May, 380 | complete in both |
| Ligue 1 | `fra.1` | `F1` | Aug-May, 306 | complete in both |
| MLS | `usa.1` | `new/USA.csv` (results and closing odds only, no shots; 540 rows in 2025, 528 in 2026) | calendar year, Feb-Dec, playoffs | thinner history columns; a calendar-year season and playoff rules differ from the European five |

The five European leagues are equal on source coverage, so the choice comes
down to pinnodds cost (Step 2), how much there is to show, and backtest
sample size: one league gives 380 matches a season, all five about 1,750.

### Step 2 - pinnodds soccer probe and budget

Probed 2026-12-02 with the trial key from `api/app/.env`. **pinnodds requests
spent: 2 of the 3 allowed.** Raw bodies stay in the session scratchpad and
are not committed. The probe meant to print rate-limit headers but printed
a literal instead, so none were captured. The docs say no remaining-count
header exists: limits show only as a `429` with `Retry-After` and a body
naming the window.

| Request | Result |
|---|---|
| `GET /kit/v1/prematch/fixtures?sport_id=1` | 200, 3.15 MB, 4.8 s. 1,388 soccer events across 181 leagues, `starts` in UTC (`Z`) |
| `GET /kit/v1/closing?sport_id=1&status=closed&from=2026-11-28T00:00:00Z&to=2026-11-30T23:59:59Z&limit=500` | 200, 3.5 MB. 500 events, sorted by start, all `closed`, with a `next` cursor. The page covered only 28 Nov 00:00Z to 15:00Z |

**Leagues on the board** (one call returns every league; there is no league
filter):

| League | `league_id` | Matches with a three-way price | Two-way child events | Starts covered |
|---|---|---|---|---|
| England - Premier League | 1980 | 19 | 38 | 2 to 6 Dec |
| Spain - La Liga | 2196 | 22 | 24 | 2 to 14 Dec |
| Germany - Bundesliga | 1842 | 18 | 18 | 4 to 13 Dec |
| Italy - Serie A | 2436 | 20 | 20 | 4 to 14 Dec |
| France - Ligue 1 | 2036 | 18 | 18 | 4 to 13 Dec |
| USA - Major League Soccer | present by name | (not counted; MLS is in its playoffs) | | |

Corners and Bookings come as separate leagues (`England - Premier League
Corners`, id 5487), so league id alone selects the main market.

**Markets (parent events, `parent_id` null).** Sample: EPL Hull City v
Nottingham Forest, event `1640911844`, 2026-12-02T19:30Z.

- `periods.num_0` is `"description": "Game"` and the docs call it regulation.
  `money_line` is `{"home": 4.15, "draw": 3.52, "away": 2}` in decimal odds,
  so the three-way price is in one object.
- `num_1` is the first half, with its own three-way price.
- `spreads` are keyed by handicap, including quarter lines (`-0.25`, `0.75`),
  as `{"hdp", "home", "away", "max"}`.
- `totals` are keyed by points (`1.5` to `2.75`, quarters included), as
  `{"points", "over", "under", "max"}`.
- `team_total` is also present.
- **Child events** (`parent_id` set, same team names) carry a two-way
  `money_line` with `draw: null` and no totals. They are specials, not the
  match result, so 23c reads parents only and requires `draw`.
- **Extra time.** No event on the board had a `num_3`. An EFL Cup tie
  carried `num_8` (`"Half 8"`), a two-way price with no draw, which reads as
  "to qualify". `num_0` stays a three-way regulation price in cups too.

**Closing prices.** `/kit/v1/closing` returns `open`, `close`, `close_fair`
(pinnodds' own de-vigged price) and `move_pct` per side, per market and
period, plus `closed_at` (18 s after kick-off in the sample). On the probed
page, 392 of 500 events had a three-way moneyline and 491 had totals. `open`
was filled on 378, but on **none** of the eight top-five-league matches seen
(for example Man United v Brentford closed 2.30 / 3.86 / 3.01, `open` null).
History starts 2026-11-18, per the docs.

**Request cost.** The board is one request for every league, so the number
of leagues does not change the cost. Closing prices are not filtered by
league, and a busy Saturday fills 500 events in about 15 hours, so a day
of closings is 1 to 3 pages. The alternative is one request per match by
`event_id`, about 7 a day for all five leagues.

**Daily budget** (trial key: 100 a day, 100 an hour, 20 a minute, shared):

| Consumer | Requests a day | Note |
|---|---|---|
| Tennis coverage probe | 0 to 2 | manual runs, 1 each |
| Tennis ingest, if it adopts pinnodds | not decided | for example every 4 hours plus a closing page would be about 8 |
| **Soccer board, every 6 hours** | **4** | one call covers every league |
| **Soccer closing, once a day** | **1 to 3** | yesterday's pages; more on weekends |
| Total with soccer and a possible tennis ingest | about 15 to 17 | at least 80 left as headroom |

**Proposal.** Board every 6 hours, closing once a day. That leaves room for
the tennis ingest and fits the 20-request headroom many times over. A
pre-kick-off capture closer to kick-off can be added without risk.

**Display rule (from the terms).** pinnodds forbids making "the raw feed or
bulk data available to third parties" without written agreement. For 23c and
23d:

- Show per-match prices, de-vigged probabilities and that match's own line
  movement from our snapshots.
- Never offer a bulk export or download, a raw-odds endpoint, or an Ask
  Lineform tool that returns odds tables.
- **Owner decision:** the public demo's slate API returns a day's odds as
  JSON, which a third party could read. Asking pinnodds in writing before the
  public demo shows soccer prices is the safe route. Until then, 23d could
  show soccer only to the owner login.

**Names for Step 5.** pinnodds uses its own forms: `Manchester United`,
`Bayern Munich`, `FC Koln`, `Hamburger SV`, `Nottingham Forest`. ESPN uses
`Manchester United` and `Nottingham Forest`, and football-data.co.uk uses
`Man United` and `Nott'm Forest`, so a three-source name map is needed.

### Step 3 - Historical closing odds and the fallback

Probed 2026-12-02. About 30 football-data.co.uk downloads and 2 free The Odds
API `/sports` calls. No pinnodds request (2 of 3 still spent).

**Pinnacle closing three-way (`PSCH`, `PSCD`, `PSCA`) in football-data.co.uk.**
Each cell is matches with all three closing prices / matches in the file.
Closing totals (`PC>2.5`, `PC<2.5`) and closing Asian handicap (`PCAHH`,
`PCAHA`) track the three-way count within a few rows.

| League | 2022-23 | 2023-24 | 2024-25 | 2025-26 | 2026-27 (to 30 Nov) |
|---|---|---|---|---|---|
| EPL `E0` | 380/380 | 380/380 | 380/380 | 210/380 (last 8 Jan 2026) | 0/120 |
| La Liga `SP1` | 380/380 | 380/380 | 380/380 | 188/380 (last 12 Jan) | 0/139 |
| Bundesliga `D1` | 306/306 | 306/306 | 306/306 | 149/306 (last 14 Jan) | 0/99 |
| Serie A `I1` | 380/380 | 380/380 | 380/380 | 198/380 (last 14 Jan) | 0/130 |
| Ligue 1 `F1` | 380/380 | 306/306 | 306/306 | 153/306 (last 4 Jan) | 0/108 |
| MLS (`USA.csv`, calendar year) | 489/489 (2022) | 521/521 (2023) | 522/522 (2024) | 525/540 (2025, last 6 Dec 2025) | 0/528 (2026) |

- Pinnacle columns stop in early to mid January 2026 in every league, which
  fits Pinnacle closing its public API in July 2025 and the feeds behind
  football-data.co.uk drying up after it. Missing rows are missing whole: the
  2025-26 gaps are the second half of the season, not scattered.
- Average closing overround on the full seasons is 2.4% to 3.1%, so the
  three-way prices are sharp and de-vig cleanly.
- **Other closing columns** cover the gap but are not Pinnacle: the market
  average (`AvgCH`, `AvgCD`, `AvgCA`) is complete for 2023-24 through 2026-27
  in all five leagues, and Betfair Exchange closing (`BFECH`, `BFECD`,
  `BFECA`) is complete from 2024-25 (2025-26: 287 to 359 rows per league;
  2026-27: every row so far). 2023-24 has no Betfair Exchange closing.
- **pinnodds closing** (Step 2) starts on 2026-11-18, so the Pinnacle gap
  runs from mid-January 2026 to 17 November 2026.

**What this means for 23e.**

- Full-season Pinnacle closing three-way history exists for 2022-23,
  2023-24 and 2024-25 (and earlier) in all five leagues, about 1,750 matches
  a season. That is enough for development and a held-out season inside
  that range, for example develop on 2022-23 and 2023-24 and hold out
  2024-25.
- The first half of 2025-26 (about 900 matches) can serve as a second
  holdout or a check against drift. 2026-27 Pinnacle closing accrues forward
  from pinnodds only.
- Betfair Exchange closing is a candidate second benchmark from 2024-25 on.
  23e decides that, not this item.

**Terms.** No data licence or terms of use appear in football-data.co.uk's
`notes.txt` or on its disclaimer page. The files are a free download meant for
betting-system development. Rule for 23b and 23e: use them for ingest of
results and for internal backtests, credit the site wherever results are
described, and never republish the CSVs or their odds columns in bulk.

**The Odds API fallback (free calls only).** Two `/sports?all=true` calls:
`x-requests-remaining` read 485 before and after, and `x-requests-last` was 0
on both, so no credits were spent. Keys, all `active`:

| League | Key |
|---|---|
| EPL | `soccer_epl` |
| La Liga | `soccer_spain_la_liga` |
| Bundesliga | `soccer_germany_bundesliga` |
| Serie A | `soccer_italy_serie_a` |
| Ligue 1 | `soccer_france_ligue_one` |
| MLS | `soccer_usa_mls` |

68 `soccer_*` keys in total. The Odds API documents its soccer `h2h` market
as three outcomes (home, away and `Draw`). That comes from the docs and was
not probed, since an odds call spends credits. As a fallback, Pinnacle alone
(`bookmakers=pinnacle`) costs 1 credit per league per call. Five leagues
once a day would be about 150 credits a month, a large share of the shared
500, so it stays a fallback only.

### Step 4 - PrizePicks soccer probe

Probed 2026-12-02 through the app's own helpers (`_fetch_leagues`,
`_fetch_projections`, `_parse_projections` in `app/ingest/prizepicks.py`).
**PrizePicks requests: 2** (one leagues read, one board read), no 429. The raw
board stays in the scratchpad.

**Soccer leagues in the catalog** (all `active`; `projections_count` from the
catalog):

| Id | Name | Parent | Lines |
|---|---|---|---|
| 82 | `SOCCER` | none | read below: 4,777 |
| 14 | `EPL` | none | 3,620 |
| 6 | `MLS` | none | 1,190 |
| 533 / 534 / 535 | `Bundesliga` / `Serie A` / `Ligue 1` | none | 0 today |
| 79 | `UCL` | none | 0 |
| 242, 243 | `SOCCER1H`, `SOCCER2H` | `SOCCER` | 0 |
| 529, 530 | `EPL1H`, `EPL2H` | `EPL` | 0 |
| 539 to 550 | `<league> 1H` and `2H` for Bundesliga, Serie A, Ligue 1, UCL, MLS | that league | 0 |
| 262 | `SOCCERSZN` | none | 0 |

There is no separate La Liga league. The half segments follow the
`SportPropConfig` pattern, with a league prefix and `1H` or `2H`.

**`SOCCER` board (league 82).** 4,777 lines across 19 games, 2 to 3 December.
`SOCCER` is a catch-all: its 50 teams are mostly Brazilian Serie A, Saudi Pro
League and German clubs (Dortmund, Leverkusen, Kaiserslautern, Bochum) plus
Juventus, Como, Cremonese and Sassuolo. The competition is not a field; only
team names identify it. Game ids are PrizePicks' own (`SCR_game_...`).

| Stat type | Lines | Proposed market key |
|---|---|---|
| Shots | 1,404 | `shots` |
| Shots On Target | 1,015 | `shots_on_target` |
| Goals | 751 | `goals` |
| Goal + Assist | 528 | `goals_assists` |
| Assists | 417 | `assists` |
| Fouls | 256 | `fouls` |
| Tackles | 232 | `tackles` |
| Goalie Saves | 76 | `goalie_saves` (goalie only) |
| Passes Attempted | 54 | `passes_attempted` |
| Outfield Fantasy Score | 30 | (fantasy; skip) |
| Goalie Fantasy Score | 14 | (fantasy; skip, goalie only) |

**Odds types:** `demon` 3,948, `goblin` 694, `standard` 135. Standard lines
are only 3% of the board, and almost none are goals or shots (Passes
Attempted 54, Outfield Fantasy 30, Shots 18, Goalie Saves 16, Goalie Fantasy
14, Shots On Target 3). Any later soccer prop item works mostly with
non-standard lines, or must wait for richer `EPL` boards.

**Settlement data:** ESPN's match boxscore (Step 1) is team-level only. A
later props item needs per-player shots, goals, assists, tackles and saves,
which none of the Step 1 sources cover freely. Record only; props are not part
of item 23.

### Step 5 - Structural decisions

**Owner decision (2026-12-02): the top five leagues** - EPL, La Liga,
Bundesliga, Serie A and Ligue 1. MLS stays out of 23.

Evidence gathered for this step: 5 ESPN `teams` calls (96 teams, paced 1 s),
plus reads of migrations `0039`, `0040`, `0043` and `0049`,
`app/ingest/hoopr_nba.py` and `app/core/nhl_names.py`.

**League representation: one `soccer` sport plus a per-match competition
column.** 23b seeds one `sports` row, `soccer`, and adds
`sport_games.competition` (text, the ESPN league slug: `eng.1`, `esp.1`,
`ger.1`, `ita.1`, `fra.1`). A check requires it filled for soccer and null for
every other sport, the same pattern as NHL's `end_period` in `0049`.

- The other options were reusing `sport_teams.conference` or one sport code
  per league.
- **Why not `conference`:** league belongs to the match, not the team.
  Promotion and relegation move teams between leagues every season (Coventry,
  Hull and Ipswich are in the 2026-27 EPL; Paderborn and Elversberg in the
  Bundesliga), and a team row holds only one current value.
- **Why not five sport codes:** that means five rows in `SPORTS`,
  `SPORT_PAGES` and `SPORT_STATUS`, five slates, and odds and model code
  keyed five ways for what is one market type. A later cup or Champions
  League match between two leagues' teams would also have no home.
- One sport keeps a single slate that can filter by competition and one odds
  pipeline. The ESPN slug doubles as the ingest key, so no translation
  table is needed.

**Id keys.**

- `sport_games.source_game_id` is the **ESPN event id** (`401879227`). It is
  stable across a postponement (Step 1), so a rearranged match updates in
  place.
- `sport_teams.team_code` is the **ESPN team id** as text (`357` Leeds; at
  most 5 characters, within `String(8)`), unique per sport through
  `uq_sport_teams_code`. ESPN abbreviations are not usable: three collide
  across the five leagues today (`BRE` Brentford / Brest, `MON` Monza / AS
  Monaco, `PAR` Parma / Paris FC). `sport_teams.name` holds ESPN's
  `displayName`. Whether 23d needs a short display label is 23d's call.
- **Team names from other sources** (pinnodds, football-data.co.uk) resolve
  to the ESPN team id through a committed, pure name map in `app/core/`
  (for example `soccer_names.py`, after `nhl_names.py`). Accents are folded
  first, as `fold_name` does. Each provider spelling maps to one ESPN id:
  `Man United` and `Manchester United` both go to Manchester United's id, and
  `Nott'm Forest` to Nottingham Forest's. An unmapped name is counted and
  logged, never guessed. The map is about 130 entries for five seasons of
  five leagues and changes once a season with promotion, so it does not
  justify a stored alias table. 23b builds it with a test; 23c and 23e
  reuse it.

**Seasons.** `sport_games.season` is the **start year** (2026 for 2026-27),
matching ESPN's `season.year` and the NBA and NHL convention. 23b backfills
**2021-22 through the live 2026-27** for all five leagues:

- 2021-22 is a ratings warm-up season, so a team rating has history before
  the first scored season.
- 2022-23 to 2024-25 are the full Pinnacle-closing seasons (Step 3), from
  which 23e pre-registers its development and holdout split.
- 2025-26 has Pinnacle closing for its first half only.
- 2026-27 is live, with pinnodds closing from 18 November.

That is about 9,700 matches. ESPN's month query costs about 10 calls per
league-season, so about 300 paced calls. 23b confirms that ESPN serves
2021-22, which this item spot-checked only back to 2023-24.

**Regulation time.** All five competitions are league play, where a match
always ends after 90 minutes plus stoppage, so the stored
`home_score`/`away_score` is the 90-minute result. That is the result
pinnodds' `num_0` three-way price settles on. `game_type` is `REG`. Cups,
the Champions League and any match with extra time or penalties are out of
23. If one is added later, it needs its own `game_type` and a rule that the
90-minute score is stored, with extra time kept apart, before any three-way
price is graded against it.

**Postponed, cancelled and abandoned matches.** 23b reuses NBA's ESPN
status map in `hoopr_nba.py`: `STATUS_POSTPONED` is `postponed`,
`STATUS_CANCELED` is `canceled`, a finished match with scores is `final`, and
anything else is `scheduled`. A postponed match keeps its ESPN event id and
is re-dated by the next refresh, because the upsert key is
`source_game_id`, not the date. Two names are unknown until 23b sees one
live: ESPN's status for an abandoned match, and the status shown before a
postponed match is replayed. 23b logs unknown status names, stores no score
for them, and keeps them out of grading. `sport_game_odds.insert_snapshot`
already stores odds only for `scheduled`, unstarted games, so a postponed
match collects no odds until it is re-dated.

**Week unit.** `sport_games.week` uses the **Monday-to-Sunday US Eastern
week**, as NBA and NHL do. Week 1 is the week holding the season's first
match in any of the five leagues (mid-August). League matchweek numbers are
not used: they differ between leagues, and postponed matches are played out
of order. The Monday-to-Sunday week holds a weekend round plus any midweek
round, so a later per-period check can count whole weeks across all five
leagues with one rule.

### Step 6 - Record in the plan

Applied on the owner's approval (2026-12-02):

- `blueprint/project-plan.md`: the WNBA / Soccer data-sources row is split,
  with a soccer row naming the chosen sources; a new section 4 paragraph,
  "Soccer data (23a)"; and one cost-paragraph sentence on pinnodds.
- `blueprint/context/project-overview.md`: regenerated for the soccer
  passages (roadmap, `sport_games`, data sources, cost, open questions) with
  a new `blueprint:source-hash`. The plans had not changed since the last
  overview (`2928d38b`), so no other passage drifted. 17,140 bytes, under
  the 20,000 cap.
- `docs/SportApp-Employer-Interview-Guide.md` (local, untracked, never
  staged): soccer is described as planned with its sources chosen.

Verify passed on `master` at `f99e117d`: web typecheck and build, 1,971 web
tests and 6,873 API tests. The branch changes only `blueprint/` files, so the
code Verify ran is identical.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":36363,"specSha256":"f9aa3522b0cbeba92a5a7d956d5efe4152cf51c41b57e22aff62d7bb2011fb46","branch":"refs/heads/feature/soccer-data-sourcing","head":"f99e117de08e0fd7860fa3a4f6892a591465a030","baseRef":"refs/heads/master","baseCommit":"f99e117de08e0fd7860fa3a4f6892a591465a030","sourceTree":"4bb634eb595656603167a14767454e9926a4ba10","landing":"local-merge","absentOptional":[]} -->
