# Feature: Soccer props ingest

**From build-plan:** feature 23f
**Build attempt:** 1
**Status:** verified - stopped at the Step 2 volume gate 2026-12-07 (owner: Stop); Steps 3 to 6 not built; Verify passed on 414cf625 plus the logging changes (1,998 web tests, 7,122 API tests)
**Branch:** feature/soccer-props-ingest

## Goal

Store PrizePicks soccer prop lines for 23a's five leagues (EPL, La Liga,
Bundesliga, Serie A, Ligue 1) in the shared `sport_*` props tables, linked to
the ESPN matches and teams 23b stores, with standard lines kept apart from
demon and goblin lines. Display only: no model, no edge, no signal color.

23a's probe found standard lines were about 3% of the `SOCCER` board, so the
first step measures how many standard lines a week the five leagues actually
get, and the owner decides at a gate whether the rest is worth building.

## In scope

- **A bounded, read-only volume measurement** (Step 1) of the PrizePicks
  soccer boards, with counts by league, market and odds type, restricted to
  top-five-league teams.
- **An owner gate** (Step 2) on whether to build Steps 3 onward.
- **After a yes at the gate:**
  - A `SOCCER_PROPS` `SportPropConfig` and pure league and team selection in
    `app/core/`.
  - A soccer `PropLineSource` and `python -m app.ingest.prizepicks_soccer
    [--dry-run] [--relink]`, on the NHL pattern (`prizepicks_nhl.py`).
  - A scheduled GitHub workflow, a `soccer prop lines` data-freshness rule,
    and the command docs.

## Out of scope

- Any model, projection, P(over), edge, ranking, freezing
  (`sport_prop_predictions`), grading or signal color. Soccer stays gray.
- Soccer player rosters in `sport_players` (decided 2026-12-03: game and
  team linkage only), injuries and lineups.
- Any props display, including on the 23d match page (decided 2026-12-03:
  store only). The former optional Step 6 is dropped.
- Half segments (`SOCCER1H`, `EPL2H` and the league `1H`/`2H` boards), season
  boards (`SOCCERSZN`), `UCL`, `MLS`, and the two fantasy-score stat types.
- Settlement data (23a: no free per-player soccer box scores).
- Any other provider for soccer props. No paid API calls.
- Changes to the NFL, NBA, NHL or tennis prop ingests beyond an
  optional, default-off hook they never use (Step 4).

## Build loop

One step at a time. After each step, show the diff and the step's evidence
and wait for approval before the next. A checkpoint commit is a per-step
choice the owner picks in `/implement`, never automatic; `/complete` makes
the feature commit. Nothing is pushed, merged or written to Neon without a
separate yes in chat.

## Build steps

- [x] **Step 1 - Measure standard-line volume (read-only).** (Ended at the gate with two midweek reads; see Findings.) A throwaway
  probe in the session scratchpad (never under `api/`) that calls the app's
  own `_fetch_leagues`, `_fetch_projections` and `_parse_projections` from
  `app/ingest/prizepicks.py`, which already honor `Retry-After` on a 429.
  - **Request budget:** at most three samples, so together they cover one
    Monday-to-Sunday week's matchday: the 2 December midweek read, a Friday
    4 December read, and a Saturday 5 December read for Sunday matches
    (the third added by the owner on 2026-12-02, since the board looks only
    about two days ahead). Each sample is one catalog read plus one board
    read per full-game soccer league that has lines (`SOCCER`, `EPL`,
    `Bundesliga`, `Serie A`, `Ligue 1`), paced at least 1 s apart: at most 6
    requests a sample and 17 in all (raised from 16 by the owner on 2026-12-02, after the extra catalog read, so sample 3 can read every board). Stop at the first 429 that survives the
    helper's retries and report what is missing.
  - **Counting:** keep a line only when its `player_team` maps to a
    top-five ESPN team through `app/core/soccer_names.py` (record unmapped
    team spellings and their counts, and whether `player_team` is a name or
    an abbreviation). Deduplicate across samples by PrizePicks projection id,
    and count only game dates inside the one week.
  - Raw boards stay in the scratchpad; Findings records counts only.
  - *Done when:* Findings has a table of mapped lines by league x market x
    odds type for the week, the standard-line total per league, how many
    standard lines also fall on a stored 23b match (read from Neon read-only
    via `get_game_index`, or by date and team name if no read is approved),
    the unmapped-team list, and the exact request count.

- [x] **Step 2 - Owner gate.** (Owner chose Stop, 2026-12-07.) Present Step 1's numbers and a recommendation,
  then stop for the owner's decision:
  - **Build:** continue with Steps 3 to 6.
  - **Stop:** Steps 3 to 6 are not built. The spec is reduced to the
    measurement, `/complete` archives it with the Findings, and the owner
    decides how the 23f build-plan line reads.
  - A suggested bar, not a rule: about 50 standard lines a week on top-five
    matches, the order of a thin NHL secondary market. Below that the board
    is almost all demon and goblin lines, which the app keeps out of every
    recommendation view.
  - *Done when:* the owner's answer is recorded under Findings.

- [ ] **Not built (gate: Stop).** **Step 3 - Soccer prop config and selection (pure).** Test first.
  - `SOCCER_PROPS` (code `soccer`, full-game segment only, `period_label`
    `"week"`) with market aliases from 23a's stat names: `shots`,
    `shots_on_target`, `goals`, `goals_assists` (Goal + Assist), `assists`,
    `fouls`, `tackles`, `goalie_saves`, `passes_attempted`, plus any stat
    Step 1 found. The two fantasy scores stay unmapped, so the existing
    "skipped unsupported stat types" log counts them.
  - **League selection:** soccer has no common league prefix (`SOCCER`,
    `EPL`, `Bundesliga`, `Serie A`, `Ligue 1`). Add the smallest extension
    `board_leagues` needs: an optional exact-name set of extra full-game
    leagues on `SportPropConfig`, empty by default, so NFL, NBA and NHL
    selection is unchanged. `SOCCER1H`, `EPL1H` and the other half boards
    must not select.
  - **Team mapping:** a pure helper that maps a PrizePicks team value to an
    ESPN team id through `soccer_names`, returning None for any team outside
    the map (Brazilian, Saudi, MLS clubs on the catch-all board).
  - *Done when:* new tests in `api/tests/test_soccer_props.py` (and an
    added case in the existing `board_leagues` tests) fail before the code
    and pass after: the five leagues select, half and season boards and
    `UCL`/`MLS` do not, NFL/NBA/NHL selection is unchanged, every market
    alias maps, fantasy stats do not, and team mapping covers Step 1's
    observed spellings and returns None for a non-top-five club.

- [ ] **Not built (gate: Stop).** **Step 4 - Soccer prop source and ingest entry point.**
  - `app/services/soccer/prop_source.py`: a `PropLineSource` whose resolver
    maps the team (Step 3), finds the game with
    `sport_props.get_game_index(db, "soccer")` and the existing
    `find_game_id`, and returns `player_id=None` (game and team linkage
    only, decided 2026-12-03). Reasons in the ingest log: `no_team_map`, `no_game`,
    `game_only`.
  - **Keep only top-five lines.** The `SOCCER` board is a catch-all, so the
    shared `prizepicks_props.run` gains an optional, default-keep-all line
    filter that a source may supply; soccer drops lines whose team does not
    map, counting them in the log. The NFL, NBA and NHL sources supply none,
    so their behavior is unchanged.
  - Every odds type is stored with `odds_type` as given, so standard lines
    stay apart from demon and goblin through the existing column. No
    migration: `soccer` is already a `sports` row (0060), and the step
    confirms `sport_prop_lines` needs no change before writing any code.
  - `app/ingest/prizepicks_soccer.py` mirrors `prizepicks_nhl.py`: `--dry-run`
    (fetch and count, no DB), `--relink` (no provider request), exit 75 on
    `PrizePicksRateLimited`.
  - *Done when:* tests cover the filter (default keeps all, soccer drops
    unmapped teams) and the resolver's reasons with an in-memory game index;
    one `--dry-run` (at most 6 PrizePicks requests) prints a line count that
    agrees with Step 1's mapped count for that day. The first real run, which
    writes to Neon, happens only after a separate yes in chat, and its log
    shows linked and dropped counts.

- [ ] **Not built (gate: Stop).** **Step 5 - Schedule, freshness and docs.**
  - `.github/workflows/soccer-prop-lines.yml`: the NHL prop-lines workflow
    shape, `contents: read`, the ingest then `--relink`, exit 75 reported as
    an error. Minutes kept off the other PrizePicks pulls; the times are set
    from Step 1's observation of when soccer boards post. A new workflow
    registers in Actions only after a push touches it.
  - `app/core/data_freshness.py` and `app/repositories/data_freshness.py`:
    a `soccer prop lines` rule on `sport_prop_lines.fetched_at` for
    `soccer`, its max age set from the schedule (a comment saying there is
    no run history yet, like the other soccer rules).
  - `AGENTS.md` (Ingest list) and `docs/commands.md`: the command, its flags,
    request count, schedule and dry-run behavior.
  - *Done when:* the data-freshness tests include the new rule and pass,
    the workflow file parses, and the docs list the command.

- [ ] **Not built (gate: Stop).** **Step 6 - Final gate.** Run Verify; update
  `docs/SportApp-Employer-Interview-Guide.md` (local, untracked, never
  staged) only if it exists and the gate said build, describing soccer props
  as stored lines with no model. *Done when:* Verify passes.

## Files / areas

- Scratchpad only: Step 1 probe and raw boards.
- `api/app/core/prop_sports.py` (optional extra league names),
  `api/app/core/soccer_props.py` (new: config, team mapping), or the config
  beside the other sport configs if a soccer markets module is cleaner.
- `api/app/ingest/prizepicks_props.py` (optional line filter),
  `api/app/services/sport_props.py` (the filter on the protocol, optional).
- `api/app/services/soccer/prop_source.py`, `api/app/ingest/prizepicks_soccer.py` (new).
- `api/app/core/data_freshness.py`, `api/app/repositories/data_freshness.py`.
- `.github/workflows/soccer-prop-lines.yml` (new).
- `AGENTS.md`, `docs/commands.md`.
- Tests: `api/tests/test_soccer_props.py`, `test_prizepicks_props.py`,
  data-freshness tests.

## Data / contracts

- **`sport_prop_lines` rows** for `sport = 'soccer'`, `provider =
  'prizepicks'`, `segment = 'full_game'`, `market` from `SOCCER_PROPS`,
  `odds_type` as PrizePicks sends it (`standard`, `demon`, `goblin`),
  `game_id` the 23b `sport_games` row or NULL, `player_id` NULL (no soccer
  rosters). `raw_json` keeps the player name, stat type,
  team, league id and name, and the source item, as the shared writer does.
  Append-only, as for every sport; `--relink` updates linkage only.
- No migration and no new table. If Step 4 finds one is needed, it stops
  and asks; a Neon migration needs a separate yes in chat.
- No API or web contract change.

## Testing

- Test first for the Step 3 pure logic.
- Pure and parser tests only; no test calls PrizePicks or a database.
- Verify baseline on `4e5bba21` (2026-12-02): passed, with web typecheck and
  build, 1,996 web tests and 7,094 API tests.

## Notes for the AI

- **PrizePicks discipline.** Count every request. Step 1 stops at 12; each
  dry run is at most 6. Never retry past the helper's own budget.
- **No Neon writes** without a separate yes in chat. A read-only Neon read in
  Step 1 (the game index) also gets a yes first; otherwise match by date and
  team name.
- **No paid calls, never print keys.**
- **Standard vs demon and goblin.** The existing `odds_type` column is the
  separation; do not filter non-standard lines out at ingest, so the volume
  record stays honest, but any view lists standard lines first and labels
  the rest.
- **Gray.** No signal color, no "edge", no recommendation wording anywhere.
- Keep the soccer config out of the NFL/NBA/NHL `PROP_SOURCES` list: it has
  no projection, so it must not join freezing or grading.
- Writing rules: no em dashes in code, comments, docs or Findings.

## Decisions

Settled by the owner on 2026-12-03 ("go with the recommended answers for
23f"), before the Step 2 gate:

1. **Player linkage: game and team only.** Lines link to the ESPN match and
   team; `player_id` stays NULL and the player name lives in `raw_json`. No
   ESPN roster ingest.
2. **Store only.** Props are stored and not shown anywhere, the 23d match
   page included; the optional match-page step is dropped.

## Findings

Filled in by Steps 1 and 2.

### Step 1 - Sample 1 (Wednesday 2026-12-02)

Probe: `pp_soccer_fetch.py` and `pp_soccer_count.py` in the session
scratchpad, through `_fetch_leagues`, `_fetch_projections` and
`_parse_projections`. Raw boards stay in the scratchpad.

**PrizePicks requests: 4 HTTP requests** (catalog, `SOCCER`, `EPL`, plus
one 429 on `EPL` that the helper retried after its 60 s `Retry-After`).
Running total: 5 of 17 (a catalog-only read at 23:46 UTC, approved by the owner, found `EPL` 407, `SOCCER` 3,096, and `Bundesliga`, `Serie A`, `Ligue 1` still 0: the weekend boards were not yet posted).

**Catalog:** `SOCCER` (82) 3,815, `EPL` (14) 406; `Bundesliga`, `Serie A`
and `Ligue 1` had 0 lines, so they were not read. No La Liga league exists.

**Board:** 4,131 unique lines, all on 2 and 3 December (the board looks
about two days ahead). PrizePicks players carry both `team` (short, `Hilal`,
`Athletico PR`) and `team_name` (full, `Al Hilal`); mapping tries
`team_name` first, then `team`.

| League | Odds type | All lines | Top-five team lines |
|---|---|---|---|
| `EPL` | demon | 361 | 361 |
| `EPL` | goblin | 41 | 41 |
| `EPL` | standard | 4 | 4 |
| `SOCCER` | demon | 3,037 | 426 |
| `SOCCER` | goblin | 562 | 79 |
| `SOCCER` | standard | 126 | 0 |

- **Top-five standard lines: 4**, all `EPL` on 3 December: Goalie Saves 2
  and Goalie Fantasy Score 2 (fantasy is unmapped by design, so 2 storable).
- **Top-five teams on the board:** Fulham and Tottenham (`EPL`), Juventus
  and Sassuolo (`SOCCER`). Whether Juventus v Sassuolo is a Serie A or a cup
  match needs the stored 23b game index (a Neon read, not yet approved).
- **Top-five lines by stat (all odds types, 911):** Shots 273, Shots On
  Target 192, Goal + Assist 111, Goals 94, Assists 90, Fouls 82, Tackles
  41, Goalie Saves 26, Goalie Fantasy Score 2.
- **Unmapped teams (3,220 lines):** all Brazilian Serie A (Flamengo,
  Palmeiras, Internacional, Gremio, Cruzeiro and others) and Saudi Pro
  League (Al Hilal, Al Shabab, Abha, Al Taawoun, Al Ettifaq, Diriyah Club).
  No top-five club was missed by the map. `TEAM_SPELLINGS` also holds
  relegated clubs (Watford, Bordeaux), so "mapped" means a known ESPN
  soccer team, not a current top-five one; the stored-game link is the
  stricter filter.
- **Reading:** a midweek board with two top-five matches gives almost no
  standard lines. The weekend matchday (about 45 matches across the five
  leagues) is the real test, so sample 2 must be read on Friday 4 or
  Saturday 5 December, covering the weekend.

**Stored-game check (owner approved one read-only Neon read, 2026-12-02).**
One `SET TRANSACTION READ ONLY` query of soccer `sport_games` for 30
November to 13 December: 108 games.

- **Sample 1 was taken too late in the day.** The boards were read at
  23:37 UTC on 2 December, after every 2 December kickoff (18:00 to 20:30
  UTC). Eight EPL and two La Liga matches were stored for that day but had
  already left the board, so sample 1 undercounts the midweek round.
- **Fulham v Tottenham** (`EPL` board, 3 December 20:00 UTC) matches a
  stored `eng.1` game, so its 406 lines would link.
- **Juventus v Sassuolo** (`SOCCER` board) has no stored game: it is a cup
  match (no `ita.1` game that day). Its 505 lines would store with
  `game_id` NULL, so the stored-game link is the filter that keeps cup
  matches out of any match-page view.
- **Weekend 4 to 7 December:** 48 stored league matches (10 each EPL, La
  Liga, Serie A; 9 each Bundesliga, Ligue 1).

**Samples 2 and 3 did not run.** Both were session-only scheduled jobs
and were lost when the session restarted before 4 December, so the 4 to 7
December weekend was never read. On 2026-12-07 the owner chose one read
now instead of rescheduling.

### Step 1 - Sample 2 (Monday 2026-12-07, 23:29 UTC)

**PrizePicks requests: 2** (catalog, `SOCCER`; no 429). Running total:
7 of 17.

**Catalog:** `SOCCER` (82) 13,967; `EPL`, `Bundesliga`, `Serie A` and
`Ligue 1` all 0, so they were not read.

**Board:** 13,967 unique lines for 8 to 13 December (8 Dec 3,078, 9 Dec
1,578, 10 Dec 8,030, 11 Dec 270, 12 Dec 890, 13 Dec 121).

| League | Odds type | All lines | Mapped team lines |
|---|---|---|---|
| `SOCCER` | demon | 12,097 | 3,493 |
| `SOCCER` | goblin | 1,870 | 599 |
| `SOCCER` | standard | 0 | 0 |

- **Standard lines: 0** on the whole board, top-five or not.
- **Mapped lines on a stored top-five league game: 0.** The 4,092 mapped
  lines are midweek European cup matches (Crystal Palace v Jagiellonia,
  Celta v Marseille, Milan v Sunderland, Juventus, Atalanta, Lyon, Rennes,
  Hoffenheim, Freiburg, Real Sociedad, Getafe, Brighton v Monaco) and
  English Championship matches between clubs the name map still holds
  (Southampton, Burnley, West Ham, Wolves, Norwich, Sheffield United,
  Watford). None is a stored `eng.1`/`esp.1`/`ger.1`/`ita.1`/`fra.1` game.
  Matched against the saved `games.json` by UTC date and team (that file
  kept only each game's away side, so a line matches when its team or its
  opponent, the projection's `description`, is the stored away team).
- **Name-map hazards for Step 3:**
  - **False link:** 28 lines for Newcastle Jets (A-League, v Melbourne
    Victory, 12 December) matched Newcastle United's stored `eng.1` game,
    because the short `team` value `Newcastle` maps to ESPN 361. Mapping
    must not fall back to the short `team` when `team_name` is present but
    unmapped, and a game link should require the opponent to match too.
  - **Missed spelling:** `Bayer 04 Leverkusen` (short `Bayer 04`, 237
    lines, a cup match v Besiktas) is not in `TEAM_SPELLINGS`.
- **Unmapped teams (9,875 lines):** mostly English Championship (Wrexham,
  Birmingham, Bristol City, QPR, Millwall, Derby, West Brom, Middlesbrough,
  Stoke, Swansea, Blackburn, Cardiff, Preston and others) plus the cup
  opponents.
- **Reading:** across both reads (2 and 7 December, about 18,100 lines),
  the five leagues produced 2 storable standard lines, both on one EPL
  match. The weekend top-five boards were never observed, so this does not
  measure a weekend, but no read so far comes near the suggested bar of
  about 50 standard lines a week.

**Step 1 status:** two midweek reads, no weekend read. 10 of the 17
requests remain.

### Step 2 - Owner gate (2026-12-07)

**Decision: Stop.** The owner's words: "Gate now: stop 23f". Steps 3 to 6
are not built. No code, migration, workflow or Neon write came out of 23f.

- **Why:** two reads (2 and 7 December, about 18,100 lines) found 2
  storable top-five standard lines, against a suggested bar of about 50 a
  week. The board is almost all demon and goblin lines, and its top-five
  team lines are mostly cup and Championship matches with no stored league
  game.
- **Not measured:** a weekend top-five board (the two weekend reads were
  lost with the session). If soccer props are reconsidered, a Friday or
  Saturday morning read is the first thing to take.
- **If ever built:** the Sample 2 name-map hazards apply (no fallback to
  the short `team` when `team_name` is unmapped, require the opponent to
  match for a game link, add `Bayer 04 Leverkusen`).
- PrizePicks requests in all: 7 of the 17 allowed.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":20279,"specSha256":"6f21a0002a0d4a60068fc020b9f0209fbe04d80d9a3dbc080572049c845de469","branch":"refs/heads/feature/soccer-props-ingest","head":"414cf6258c12f7166a08dcbc9114950fce04e064","baseRef":"refs/heads/master","baseCommit":"414cf6258c12f7166a08dcbc9114950fce04e064","sourceTree":"637e4dd9fc0739b8870ae72d52fdcd8d15dc1a86","landing":"local-merge","absentOptional":[]} -->
