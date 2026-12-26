# Fix: Tennis box-score ingest skips Challenger-labelled players

**Type:** Fix
**Status:** complete. Merged 2026-12-26 (#102); backfill run the same day.
**Branch:** `fix/tennis-box-scores-challenger`

## The problem

`app/ingest/tennismylife.py` reads TennisMyLife's ATP, Challenger and ATP
qualifying files, and tags every men's row `ATP`. `resolve_name`
(`app/core/tennismylife.py`) then looks the exact name up under that one label.
A man whose `players.tour` is `CHALLENGER` is found only if he happens to have an
alias, so his box scores are counted as `unknown` and dropped. The candidate
tennis ELO had the same gap, fixed in #101.

Read-only evidence, 2026-12-26 (2026 files, both lookups replayed in memory):

| | Today | With the fix |
|---|---|---|
| Box scores matched | 26,179 | 29,275 |
| Challenger-labelled players reached (of 610) | 14 | 355 |
| Unknown sides in the Challenger files | 2,988 | 139 |

- All 3,096 added rows belong to Challenger-labelled players. No matched row is
  lost or moves to another player, and no men's row lands on a WTA player.
- `players.name_norm` is unique, so an exact name can never match two labels.

## What it affects

- **Display, yes.** The match page's recent form and the player page's match log
  read both sources. Of 4,556 completed 2026 player-matches for these players,
  3,130 (69%) show box-score stats today and 3,609 (79%) would. None lose theirs.
- **Props, no.** No Challenger-labelled player has a prop line or a projection
  snapshot, so projection history gains nothing. ATP players with props are
  unchanged at 662 of 668.
- **Grading and model inputs, no.** Those readers default to TennisAbstract only
  (41a). Projections use `player_rolling_stats`, also TennisAbstract.
- **Not fixed here:** 947 of those player-matches would still have no stats. The
  causes are not traced.

## The fix

- Move `LOCAL_TOURS` from `app/ingest/tennis_elo.py` to
  `app/core/tennismylife.py` and import it back, so both ingests share one rule:
  `ATP` covers `ATP` and `CHALLENGER`; `WTA` covers `WTA`.
- `resolve_name` tries the exact name under each of those labels, then the alias.

`tennis_elo._local_ids` calls `resolve_name` only after its own exact lookup over
the same labels finds nothing, so ELO linking must not change. v5 does not hash
the linking code, so step 1 proves this instead of assuming it.

## Out of scope

- Grading from TennisMyLife, prop projections, and any model input.
- Merging duplicate player rows. A box score follows the exact name, so a split
  player's stats can land on the row his matches do not use (James Trotter, 275
  against 108300).
- Creating players, relabelling `players.tour`, and schema changes.

## Build steps

- [x] **Step 1 - Lookup.** Write the failing tests first:
  - an `ATP` lookup finds a `CHALLENGER` row by exact name
  - an exact `CHALLENGER` name beats an alias to another player
  - a `WTA` lookup never finds an `ATP` or `CHALLENGER` row by exact name
  - `collect_rows` stores a Challenger-labelled player's box score

  *Done when:* they pass, the existing ELO linking tests pass unchanged, and
  `map_players` gives identical links and conflicts before and after on the same
  cached files.
- [x] **Step 2 - Dry run and docs.** Run `tennismylife --since 2026-01-01
  --dry-run`, note the Challenger coverage in `docs/commands.md`, and run Verify.
  *Done when:* the matched count is near 29,275 and Verify passes.
- [x] **Step 3 - Backfill (separate owner yes; writes to the shared database).**
  After the merge, run `tennismylife --since 2026-01-01` once. The daily job looks
  back 21 days, so on its own it would never add the older matches.
  *Done when:* about 3,100 rows are added, stored rows keep their players, a
  second dry run matches the stored count, and one Challenger player's page shows
  stats it lacked.

## Risks

- **Two open specs.** ELO v5 is archived at
  `blueprint/history/fixes/tennis-elo-v5-challenger-links.md` with activation still
  open. Feature 76a adds the same file and also replaces this one, so whichever
  merges second resolves this file.
- **Rollback.** Revert the lookup. Backfilled rows are display-only and can be
  found by `source = 'tennismylife'` and the player's label.

## Evidence (2026-12-26)

- **Step 1:** the three tests for the new behavior failed first, then passed; the
  WTA guard passed on both. On the same cached files and one saved player index,
  `map_players` gave identical output before and after: 2,063 links, 0 conflicts.
- **Step 2:** the dry run since 2026-01-01 matched 29,275 player-matches and stored
  0. Unknown sides: 139 Challenger, 20 qualifying, 6 ATP, 6 WTA.
- **Verify's parts:** 7,693 API tests and 2,163 web tests passed, 432 skipped
  (`tests/postgres` needs a database), and `ruff` and web verify passed.
- **Step 3 (as reported by the session that ran it):** the backfill ran on 2026-12-26
  at about 18:42 UTC with the owner's approval. 29,275 rows upserted, 3,359 of them new
  (3,104 for 345 Challenger-labelled players), 0 removed and 0 moved to another player.
  Completed 2026 Challenger player-matches showing stats went from 3,130 to 3,615 of
  4,556. TennisMyLife now publishes real match dates instead of tournament start dates,
  so 16,275 stored `match_date` values changed too.
