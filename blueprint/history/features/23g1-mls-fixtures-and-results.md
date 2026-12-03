# Feature: MLS fixtures and results

**From build-plan:** feature 23g1
**Build attempt:** 1
**Branch:** `feature/mls-fixtures-and-results`
**Status:** verified - Steps 1 to 7 done; Verify passed 2026-12-03 after
the F-105 repair (web 133 files, 1,998 tests, typecheck and build; API
7,122 passed); 2,941 MLS matches stored. The review of `87cecb72` passed and
is now stale; a new checkpoint needs a fresh review. The 23g breakdown (23g1
to 23g3) is in `blueprint/build-plan.md`.

## Breakdown of 23g

23g as written (fixtures and results with a backfill, pinnodds odds, slate and
match page, and props) is four of item 23's branches in one. Proposed lettered
sub-items, following the `70b1` / `56c4` pattern:

- **23g1. MLS fixtures and results** (this spec) - ESPN `usa.1` as a sixth
  `competition` under `sport = 'soccer'`, with its own calendar-year season
  and week numbering; regular-season matches only (plus the 2027 Sprint
  Season); a 2021 to 2026 backfill and a daily refresh that stops at June
  2027; MLS labelled on the existing soccer slate and match page so
  stored MLS rows never render as `usa.1` or as a `2026-27` season. No odds.
- **23g2. MLS three-way odds** - the pinnodds `USA - Major League Soccer`
  `league_id` in `SOCCER_LEAGUES` and the MLS pinnodds spellings in
  `soccer_names.py`. No new request: the board is one call for every league
  (23a Step 2), so the 4-a-day soccer cost is unchanged. Built once a 2027
  regular-season MLS match is on the board (Pinnacle prices about two weeks
  out, so about mid-February 2027), because the id and spellings come from a
  real board.
- **23g3. MLS props** - PrizePicks league `MLS` (id 6) into 23f's props
  pipeline, only if 23f's build-or-stop gate passes; dropped otherwise.

No model, edge or signal color in any of them.

## Goal

Store MLS regular-season fixtures and 90-minute results from ESPN beside the
five European leagues, so the 2027 MLS Sprint Season (19 February to 8 May
2027) is loaded before its first match and 23g2 has stored games to attach
odds to.

## In scope

- **`usa.1` as a sixth competition** in `sport_games.competition`, `sport =
  'soccer'`, `game_type = 'REG'`. No migration: `0060`'s check only requires a
  non-null competition for soccer.
- **Season rule: `season` is ESPN's `season.year`** for every competition.
  For the European five that is the start year (2026 = 2026-27, August to
  May); for MLS through 2027 it is the calendar year (2026 = the 2026 season,
  February to December; 2027 = the Sprint Season, February to May). 23a
  Step 1 confirmed `season.year` 2026 for MLS 2026, and Step 1 below
  confirmed 2025 and 2027. MLS switches to a summer-to-spring calendar from
  July 2027; that rule is not set here (owner, 2026-12-02), see below. The same
  `season` number therefore means a different span per competition, and every
  season-keyed read already groups by `(season, competition)` (the slate's
  W-D-L records in `services/soccer/slate.py`).
- **Competition groups.** `soccer_season.py` keeps `SOCCER_COMPETITIONS` (the
  European five, unchanged) and adds `MLS_COMPETITIONS = ("usa.1",)` with:
  - `LAST_MLS_SEASON = 2027`, the last season with a known rule.
  - `current_mls_season(today)`: `today.year` (rolls over on 1 January; the
    MLS Cup final is early December, and the next season starts late
    February). From 1 July 2027 it raises a `ValueError` naming the missing
    2027-28 rule, so the daily MLS step fails loudly in Actions until a
    follow-up sets the rule once ESPN lists 2027-28.
  - `mls_season_months(season)`: `YYYY01` to `YYYY12` for 2021 to 2026, and
    `202701` to `202706` for 2027, so a 2027 run never reads a July 2027
    match of the next season (12 or 6 ESPN calls a season).
  - A group's week 1 is the Monday-to-Sunday Eastern week holding that
    group's first stored match (`regular_season_week`), so MLS weeks never
    number from a European opener.
- **Regular season only, for MLS by allow-list.** An MLS event is kept only
  when `season.slug` is `regular-season` or `sprint-season` (both confirmed
  in Step 1; the second is 2027's). Playoffs, MLS Cup, the All-Star game,
  Leagues Cup and any other slug are skipped as `not_league_match`.
  An allow-list, not 23b's `"playoff" not in slug` deny-list, because MLS
  playoff matches go to extra time and penalties, and `_parse_event` stores an
  unknown final status (for example a penalty final) as `scheduled` with no
  score: a playoff slug without the word `playoff` would otherwise store a
  finished match as upcoming. The European five keep 23b's rule unchanged.
- **Ingest CLI.** `python -m app.ingest.espn_soccer` keeps loading the European
  five by default, unchanged. A new `--group mls` loads MLS alone with MLS's
  season rule; `--season` then means the MLS year. `--competition` stays a
  dry-run subset filter inside a group. A real run still loads a whole group,
  stores only if every league in it fetched, and refuses a season outside
  `FIRST_SEASON` (2021) to the group's season in progress (for MLS also
  never past `LAST_MLS_SEASON`).
- **Backfill 2021 to 2026** (six seasons, about 72 paced ESPN calls and about
  2,900 matches; owner's yes before the Neon writes). 2021 is the ratings
  warm-up season, as for Europe; football-data.co.uk `USA.csv` carries
  Pinnacle closing odds for 2022 to 2025 (23a Step 3), the seasons a later MLS
  backtest would pre-register its split from.
- **Daily refresh.** `soccer-ingest.yml` gets a second step, `python -m
  app.ingest.espn_soccer --group mls`, after the European step, so a failure
  in one shows as its own failed step (the MLS step has `if: !cancelled()`,
  so a European failure does not skip it). 12 extra ESPN calls a day (6 in
  2027). From 1 July 2027 the step fails by design until the follow-up.
- **Web labels.** `web/src/utils/soccerSlate.ts`: `usa.1` joins
  `SOCCER_COMPETITIONS` (listed last) with label `MLS`, so the slate filter
  offers it; a pure `seasonLabel(competition, season)` returns `2026 season`
  for MLS and `2026-27 season` otherwise, used by `SoccerMatchPage.tsx`.
  `howItWorksContent.ts` names MLS beside the five. The API needs no change:
  the slate and match services read any soccer competition.
- **Docs.** `AGENTS.md` and `docs/commands.md` soccer fixtures line (the
  `--group mls` form and the 12 extra calls).

## Out of scope

- pinnodds MLS odds and the MLS spellings in `soccer_names.py` (23g2).
- PrizePicks MLS props (23g3, gated on 23f).
- The 2027-28 MLS season rule (ESPN's `season.year` for it is unknown until
  ESPN lists it): a follow-up item before July 2027.
- MLS playoffs, MLS Cup, Leagues Cup, US Open Cup, and any extra-time or
  penalty result. A later item would need its own `game_type` and a stored
  90-minute score with extra time kept apart (23a Step 5).
- An MLS backtest, model, edge or signal color; soccer stays gray.
- Data freshness changes: `soccer games` already measures the whole sport.
- Conference standings or any MLS-specific page.

## Build loop

Feature-level review (the default `workflow.stepReview`, no
`blueprint/config.json`): build the steps in order, checking each box when its
focused check passes, then one final review packet. Steps 1 and 6 still stop
for the owner's yes because they call ESPN or write to Neon. No checkpoint
commits. `/complete` makes the feature commit. No push.

## Build steps

- [x] **Step 1 - Confirm the ESPN MLS calendar (bounded probe, owner's yes
  first).** Dry-run reads only, paced one a second, every call counted:
  `usa.1` scoreboard for the 12 months of 2025 (a finished season with
  playoffs and MLS Cup) and for `202701` to `202703`. Record in this spec:
  each `season.year` / `season.type` / `season.slug` seen with counts, every
  `status.type.name` (playoff penalty finals especially), the 2025
  regular-season match count, and whether ESPN already lists 2027 fixtures
  (first 2027 match date, or none yet). About 15 calls. *Done when:* the
  Findings section below names the regular-season slug, the non-league slugs
  to skip, the 2027 status, and the call count.
- [x] **Step 2 - MLS season rules in `app/core/soccer_season.py`.** Test
  first: `MLS_COMPETITIONS`, `current_mls_season` (31 December and 1 January
  either side), `mls_season_months`, and an `is_mls_league_match(slug)`
  allow-list using Step 1's slug. *Done when:* the new tests fail before and
  pass after, and the existing European tests pass unchanged. Also tested:
  `sprint-season` kept, 2027 months stop at June, and 1 July 2027 raises.
- [x] **Step 3 - `--group mls` in `app/ingest/espn_soccer.py`.** Group-aware
  `run` and `fetch_season` (months, season in progress, league rule and
  whole-group check per group), weeks numbered within the group, summary
  lines unchanged in shape. Tests in `tests/test_espn_soccer.py`: an MLS
  payload with a regular-season match, a playoff match with a penalty status
  and a Leagues Cup slug (both skipped); MLS week 1 from the MLS opener even
  beside European rows; a real run refuses a partial group and a season out
  of range; the default run is still the European five. *Done when:* tests
  pass and `python -m app.ingest.espn_soccer --group mls --season 2025
  --dry-run` (12 calls) prints a regular-season count matching Step 1 with
  playoffs under `not_league_match`.
- [x] **Step 4 - Web labels.** `soccerSlate.ts` MLS label and `seasonLabel`,
  `SoccerMatchPage.tsx` meta line, `howItWorksContent.ts`. Tests in
  `soccerSlate.test.ts` for the MLS label, `parseCompetition('usa.1')`, and
  both season labels. *Done when:* `npm --prefix web run verify` passes.
- [x] **Step 5 - Workflow and docs.** Second step in `soccer-ingest.yml`;
  `AGENTS.md` and `docs/commands.md` soccer line. *Done when:* the workflow
  diff shows the MLS step after the European one and Verify passes.
- [x] **Step 6 - Backfill (Neon writes, separate yes in chat).** `--group mls`
  real runs for 2021 to 2026, one at a time, then one read-only count per
  season (`final`, other statuses, teams). 2027 cannot load before 1 January
  2027 (a future season is refused), so the daily step picks up the Sprint
  Season fixtures then, seven weeks before the opener.
  Check one stored 2026 MLS match on the slate and match page in the local
  web against the local API. *Done when:* per-season counts are recorded
  here and match Step 1's dry-run counts, and the match page reads `MLS` and
  `2026 season`.
- [x] **Step 7 - Repair F-105 (independent review, P3).** The All-Star
  team-name skip runs only for the MLS group (`SeasonGroup.skips_all_star_games`),
  treats a null `displayName` as empty instead of raising, and
  `docs/commands.md` names the rule. *Done when:* tests for a European
  `All-Star` name (kept), an MLS null name (stored) and the group flag fail
  before and pass after, and Verify passes.

## Files / areas

- `api/app/core/soccer_season.py`, `api/tests/test_soccer_season.py`
- `api/app/ingest/espn_soccer.py`, `api/tests/test_espn_soccer.py`
- `web/src/utils/soccerSlate.ts`, `web/src/utils/soccerSlate.test.ts`,
  `web/src/pages/SoccerMatchPage.tsx`, `web/src/pages/howItWorksContent.ts`
- `.github/workflows/soccer-ingest.yml`
- `AGENTS.md`, `docs/commands.md`
- Unchanged and relied on: `app/repositories/soccer.py` (upsert keyed on
  `(sport, source_game_id)`, `competition` written per row), migration `0060`,
  `app/core/regular_season_week.py`, `services/soccer/slate.py` and
  `match_detail.py`, `core/data_freshness.py`.

## Data / contracts

| Field | MLS value |
|---|---|
| `sport` | `soccer` |
| `competition` | `usa.1` |
| `source_game_id` | ESPN event id (stable across a postponement) |
| `season` | ESPN `season.year`, the calendar year |
| `week` | Monday-to-Sunday Eastern week from the MLS opener of that season |
| `game_type` | `REG` (regular season only) |
| `home_score`, `away_score` | 90-minute result, `final` only |
| `sport_teams.team_code` | ESPN team id (one id space across ESPN soccer, so no clash with the European five) |

- **Seasons stored:** 2021 to 2026 now; the 2027 Sprint Season from 1 January
  2027; nothing after June 2027 until the follow-up.
- **ESPN cost:** 12 calls a season; daily refresh 12 calls, paced one a
  second; no key.
- **API and web contracts:** unchanged in shape. `competition` gains the value
  `usa.1`; the web type comment in `types/soccer.ts` lists it.

## Testing

- `pytest`: the season helpers and the group-aware ingest, with fixed dates
  and recorded-shape payloads; no network.
- Vitest: the MLS label and season label.
- Final gate: Verify (`npm --prefix web run verify && cd api && python -m
  pytest`).
- Baseline on this branch before any change (2026-12-02): Verify passed, web
  133 files / 1,996 tests plus typecheck and build, API 7,094 passed (dummy
  `DATABASE_URL`, main checkout's venv).
- Not claimed by tests: ESPN's live slugs and 2027 calendar (Step 1 probe),
  stored counts (Step 6, against Neon).

## Notes for the AI

- Never touch worktree `quirky-poincare-ee699d` (23f).
- ESPN probes are bounded, paced and counted, and need the owner's yes before
  they run. No pinnodds or PrizePicks request in 23g1.
- No migration. Any Neon write (Step 6) needs its own yes in chat.
- Keep `is_league_match` and the European default run byte-for-byte in
  behavior; 23b's tests are the guard.
- `docs/SportApp-Employer-Interview-Guide.md` is local and untracked; if it
  exists in the main checkout, update its soccer passage at `/complete`.
- No em dashes.

## Decisions (owner, 2026-12-02)

0. **2027 calendar (after Step 1).** Keep the Sprint Season as season 2027
   (regular matches only, January to June months), and stop at June 2027:
   from 1 July 2027 the MLS daily step fails loudly until a follow-up item
   sets the 2027-28 rule once ESPN lists it.

1. **Breakdown.** 23g1 to 23g3 approved and added to the build plan.
2. **Playoffs.** Out: regular season only, as for Europe. Playoff matches end
   in extra time or penalties (Round One best-of-three goes straight to
   penalties after 90 minutes), so storing them would need a separate
   `game_type` and a 90-minute score rule.
3. **Backfill range.** 2021 to 2026 (warm-up plus the 2022 to 2025 seasons
   football-data has Pinnacle closings for). 2020 (the bubble season) is left
   out.
4. **23g2 timing.** Built once a 2027 regular-season MLS match is on the
   pinnodds board (about mid-February 2027). The board request is shared and
   already made by `soccer-odds.yml`; 23g2 spends at most one dry-run request
   to read the league id and spellings.

## Findings

### Step 1 - ESPN MLS calendar (2026-12-02)

Owner's yes in chat. 15 keyless ESPN calls, paced one a second, all 200:
`usa.1` scoreboard for `202501` to `202512` and `202701` to `202703`. Raw
bodies stay in the session scratchpad. No database access.

**2025 by `season.slug`** (all `season.year` 2025):

| Slug | Events | Statuses |
|---|---|---|
| `regular-season` (type 13135) | 510, 30 teams, 22 Feb to 19 Oct 2025 | `STATUS_FULL_TIME` 510 |
| `eastern-` / `western-conference-playoffs---wild-card` | 2 | `STATUS_FULL_TIME` |
| `...---round-one` (8 series types) | 24 | `STATUS_FULL_TIME` 15, `STATUS_FINAL_PEN` 6, `STATUS_CANCELED` 3 (an unneeded game 3) |
| `...---semifinals`, `...---final` | 6 | `STATUS_FULL_TIME` 5, `STATUS_FINAL_PEN` 1 |
| `mls-cup` | 1 | `STATUS_FULL_TIME` (6 Dec 2025) |
| `all-star-game` | 1 | `STATUS_FULL_TIME` |

- The regular season is exactly `regular-season`; every playoff slug and the
  All-Star game are other slugs, so the allow-list keeps 510 and skips 34.
- Playoff penalty finals are `STATUS_FINAL_PEN`, which 23b's status map
  does not know: the allow-list is what keeps them from being stored as
  `scheduled`.
- The 2025 regular season contains no match outside February to October,
  so its months need no December call for league play.

**2027: a new slug and a calendar change.** `202701` had no events;
`202702` and `202703` held **102 `sprint-season` events** (`season.year`
2027, type 14628, 30 teams, 20 Feb 01:00Z to 1 Apr 2027, all
`STATUS_SCHEDULED`). MLS confirmed (mlssoccer.com, 2027 Sprint Season
schedule) that the 2027 Sprint Season regular season runs 19 February to
8 May 2027, and that MLS **switches to a summer-to-spring calendar from
July 2027** (the 2027-28 season, July to May, playoffs in May). So:

- The spec's "season is the calendar year" holds for 2021 to 2026 and for
  the 2027 Sprint Season, and breaks from July 2027.
- ESPN's `season.year` for 2027-28 is unknown until ESPN lists it (2027
  would collide with the Sprint Season; 2028 would be the end year, unlike
  the European five).
- `sprint-season` is not `regular-season`, so the allow-list as written
  would skip every 2027 match.

### Steps 2 and 3 - evidence (2026-12-02)

- `tests/test_soccer_season.py` failed at collection before the change (new
  names missing) and passes after; with `tests/test_espn_soccer.py`, 80
  passed.
- The done-when's live `--group mls --season 2025 --dry-run` was replaced by
  an offline replay, so no further ESPN call was made: Step 1's 12 saved 2025
  bodies served through `httpx.MockTransport` into `fetch_season(..., group=MLS)`
  printed `Soccer would load 510 matches for the 2025 season`, `usa.1: final
  510; 30 teams`, `Skipped: not_league_match 34`, weeks 1 to 35 from
  22 February 2025. That matches Step 1's 510 regular-season matches.

### Step 6 - backfill (2026-12-02)

Owner's yes in chat. Six real `--group mls` runs, 2021 to 2026, one after
another (72 ESPN calls), against Neon:

| Season | Stored (`final`) | Teams | Weeks | First, last match | Skipped |
|---|---|---|---|---|---|
| 2021 | 459 | 27 | 29 | 16 Apr, 7 Nov | 14 |
| 2022 | 476 | 28 | 33 | 26 Feb, 9 Oct | 14 |
| 2023 | 493 | 29 | 31 | 25 Feb, 21 Oct | 34 |
| 2024 | 493 | 29 | 31 | 21 Feb, 19 Oct | 34 |
| 2025 | 510 | 30 | 33 | 22 Feb, 18 Oct | 34 |
| 2026 | 510 | 30 | 30 | 21 Feb, 7 Nov | 25 + 1 All-Star |

2,941 matches, every one `final`, each team on 34 matches a season. 2025
matches Step 1's 510.

**All-Star game under `regular-season`.** The first 2026 run stored 511
matches and 32 teams: ESPN filed the 2026 All-Star game (MLS All-Stars v Liga
MX All-Stars, 29 July 2026, event `401864004`) under `regular-season`, while
2025's had its own `all-star-game` slug. Fixed test first in `_parse_event`:
an event with an `All-Star` team is skipped as `all_star_game`. On the
owner's yes, one transaction deleted the stored game (`sport_games` id
188137) and its two teams (ESPN ids 9817 and 20279), after checking that
nothing else referenced them. A rerun of 2026 then skipped it (`all_star_game
1`) and left 510 matches and 30 teams.

**Local page check** (API from this worktree on :8000 with the main
checkout's settings, web dev server on :3011, both stopped afterwards): the
slate for 21 February 2026 offers `MLS` after the five European leagues and
lists 13 MLS finals; the St. Louis CITY SC v Charlotte FC page reads `MLS ·
2026 season · Sat, Feb 21, 1:30 PM CT · Full time` with the 1-1 score and "No
prices stored" (no MLS odds until 23g2). A European match (Manchester United
v Brentford, 28 November 2026) still reads `Premier League · 2026-27
season`.

The owner chose to keep the Sprint Season and stop at June 2027 (Decision
0); In scope and Steps 2, 3 and 6 were revised to match.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":19372,"specSha256":"f50f13c12cb0b5a7b7d1b4902f07b250def63681b5875f0546526249cd17891e","branch":"refs/heads/feature/mls-fixtures-and-results","head":"3ffe82c78e9278f24ed4d45205d5367b56671ff4","baseRef":"refs/heads/master","baseCommit":"7cbcaeda0e43b1e080bbd3e9180d906b63d8d1b6","sourceTree":"54a9cab77aa1ce45d54c3c85d616f86751c190b8","landing":"local-merge","absentOptional":[]} -->

## Findings

### 23g1/F-105 [P3] closed - The All-Star name check runs for every soccer group and is not null-safe

**File:** api/app/ingest/espn_soccer.py:143
**Found:** 2026-12-03 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The Step 6 repair skips any event whose team `displayName` contains `All-Star`, but it sits in the shared `_parse_event`, so it also runs on the European five, which the spec says must keep 23b's behavior unchanged ("Keep `is_league_match` and the European default run byte-for-byte in behavior"). No European team is named that way, so no stored row changes today. Separately, `side["team"].get("displayName", "")` returns `None` when ESPN sends an explicit `null` name; `"All-Star" in None` raises `TypeError`, which `fetch_season` does not catch (it catches `httpx.HTTPError` and `ValueError`), so one such event would abort the whole run for either group instead of being stored or skipped as before. ESPN sending a null name is not observed, so the crash path is unlikely. The name heuristic is also undocumented outside the spec: `docs/commands.md` attributes skipping the All-Star game to the slug allow-list alone.
**Suggested fix:** Apply the check only for the MLS group (for example a `SeasonGroup` flag or doing it in `is_mls_league_match`'s caller path), use `(side["team"].get("displayName") or "")`, and add one line to the `docs/commands.md` MLS note that a regular-season-slug All-Star game is skipped by team name. No current requirement is lost.
**Resolution:** Fixed 2026-12-03 in 23g1 Step 7: `SeasonGroup.skips_all_star_games` (MLS only) gates the check, `(displayName or "")` makes it null-safe, and `docs/commands.md` names the team-name rule. Tests for a European `All-Star` name, an MLS null name and the flag failed before and pass after. Awaiting `/audit` closure. Closed 2026-12-03 by /audit independent (target 3ffe82c7): `_parse_event` checks the name only when `skip_all_star` is set, which `fetch_season` passes from `group.skips_all_star_games` (True for `MLS` only, False for `EUROPE`); `(side["team"].get("displayName") or "")` cannot raise on a null name; `docs/commands.md` names the team-name rule and says European runs do not apply it. `test_the_all_star_name_check_never_runs_for_the_european_leagues`, `test_an_mls_team_with_a_null_name_is_stored_not_a_crash` and `test_only_mls_skips_all_star_games_by_team_name` pass in the full suite (7,122 passed). No new defect in the repair.

## Independent review

**Status:** passed
**Target commit:** 3ffe82c78e9278f24ed4d45205d5367b56671ff4
**Base commit:** 7cbcaeda0e43b1e080bbd3e9180d906b63d8d1b6
**Base ref:** master
**Spec hash:** f50f13c12cb0b5a7b7d1b4902f07b250def63681b5875f0546526249cd17891e
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-03T03:02:05Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-03T03:06:51Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Commands

- `git rev-parse HEAD`, `git merge-base master HEAD`, `git status --porcelain`, `sha256sum blueprint/context/current-feature.md`: pass (HEAD equals target, merge base equals base, only `blueprint/context/review.md` dirty, spec hash matches)
- `DATABASE_URL=postgresql://localhost/ci .venv python -m pytest -q` (from `api/`): pass, 7,122 passed
- `npm --prefix web run verify`: pass (typecheck, 133 test files / 1,998 tests, build)

### Evidence

- Full delta reviewed: `api/app/core/soccer_season.py`, `api/app/ingest/espn_soccer.py`, both test files, `soccer-ingest.yml`, `AGENTS.md`, `docs/commands.md`, `web/src/utils/soccerSlate.ts` and its test, `SoccerMatchPage.tsx`, `howItWorksContent.ts`, `types/soccer.ts`, build-plan and ledger edits.
- European default path unchanged: `EUROPE` group carries 23b's `current_soccer_season`, `season_months` and `is_league_match`, `skips_all_star_games` is False, and the 23b tests pass.
- Weeks are numbered by `build_season` over the group's own fetched games only, so MLS week 1 cannot come from a European opener.
- Storage is upsert only (`repositories/soccer.py`, no delete), so an MLS run cannot remove European rows.
- Downstream reads are competition-safe: slate records key on `(season, competition, date)`; pinnodds `match_soccer_game` requires equal `competition`, so MLS rows never take a European price.
- Security: no new route, secret, or SQL; ESPN keyless, inputs bounded by argparse choices and group checks; workflow keeps `contents: read`.
- No em or en dashes in added lines.

### Findings

- F-105 [P3] fixed -> closed (All-Star check now MLS-only and null-safe; repair verified, no new defect)
- F-106 [P3] open, new (docs say only a run without `--season` exits 1 from 1 July 2027; every MLS run does)
- F-104 [P3] unverified, unchanged (context only)

### Remaining risk

- Check not run (not required).
- ESPN live behavior (slugs, 2027 calendar) and the stored Neon counts were not re-verified: no network or database access in review, by design.
- `pinnodds_soccer` requests the board whenever any stored soccer game is in its window; MLS rows now count toward that, so a window holding only MLS games (none foreseeable before 23g2 or the 2027-28 rule) would spend a shared trial-key request that cannot match.
- The workflow's MLS step was reviewed statically; GitHub runner acceptance is unproven until a push registers it.

## Try it now

1. Start the API from this checkout and the web with `npm --prefix web run dev`.
2. Open `/#/soccer?date=2026-02-21&league=usa.1`.
3. Expect 13 MLS full-time results; open one and the line under the score reads `MLS · 2026 season`.
4. Wrong if MLS is missing from the league filter, the league shows as `usa.1`, or the season reads `2026-27`.
