# Feature: Tennis serve-point storage

**From build-plan:** feature 80
**Build attempt:** 1
**Status:** in review on PR 152, C1 to C4 fixed locally; real-data checks not run
**Branch:** feature/tennis-serve-point-storage

Build-plan line, added under 79:

> - [ ] 80. **Tennis serve-point storage** - store serve points, first serves in, and points won on
>   first and second serve from TennisMyLife, read them through a separate research lookup, and report
>   their coverage by tour; no projection, grading or pick change; deliverable 3 of
>   `docs/90-day-plan.md`, done once coverage is reported and the section 3 checks pass on real data

## Goal

Store how many points each player served and won on serve, so a later ace miss can be split into
serving opportunity and ace rate. Nothing the app serves, grades or picks changes.

This is deliverable 3 of `docs/90-day-plan.md` (section 3), started early at the owner's request on
2027-01-01. Section 3 wins over this spec if they differ.

## What exists today

- `app.ingest.tennismylife` runs daily at 11:00 UTC with a 21-day look-back and upserts into
  `player_match_stats` with `source='tennismylife'`. Its files already carry the four fields, and the
  parser drops them.
- `app.ingest.player_stats` writes the `tennisabstract` rows through the same upsert.
- **Grading, the prop check and prop adoption** read `tennisabstract` only (the default of
  `get_box_score_candidates`).
- **Display** (match page, player page, projection history) also opts in to `tennismylife`.
- **Projections** read `player_rolling_stats`, which TennisMyLife never writes.
- The latest migration is `0062`.

Checked on 2027-01-01 against TennisMyLife files already cached on this machine (2026 annual files,
ATP, Challenger and WTA; no download):

| Finding | Consequence |
|---|---|
| All eight columns are present in every file | Read them by name |
| Every player row with stats had all four fields, none partly blank | Store the four together or not at all |
| Two player rows say 0 serve points, one of them with aces above 0 | 0 means "not recorded", so store it as empty |
| The WTA files hold no WTA 125 events | Expect WTA 125 to be missing at the source |

ATP qualifying files are not in that cache, so their columns are unconfirmed until the dry run.

## In scope

- Migration `0063`: four nullable columns on `player_match_stats`.
- Parsing, storing and counting them in the TennisMyLife ingest.
- A research lookup that returns TennisMyLife serve points and names its source.
- A read-only coverage report by tour, with an option that runs the section 3 source check.
- The reload and verification commands, written down but not run.

## Out of scope

- Any change to `join_box_score`, its precedence, `BoxScoreCandidate`, grading, projections, model
  inputs, picks, adoption, the API or the web app.
- TennisAbstract serve points. Its rows keep the new columns empty.
- Any count that splits prop lines by stat, or looks at the ace or total-games decision.
- Item 79 and its January rerun. Deliverable 4.

## Build loop

One local pass through all steps, left uncommitted for the owner to review. The migration and the reload
wait until implementation, tests and code review are done. No commit, push, PR, migration, download or
shared database read without its own yes.

## Build steps

- [x] 1. **Migration and storage** - `0063`, the new fields on `PlayerMatchStat`, and the upsert. Done
  when a throwaway local Postgres upgrades, downgrades one step and upgrades again, and a Postgres test
  shows a later blank never erases a stored value.
- [x] 2. **Parse and ingest** - read the fields into `TmlBoxScore` under the rules below, and add a
  `serve_pts` column to the printed counts. Done when failing-first tests cover good, blank, partly
  blank, zero, impossible and absent-column rows.
- [x] 3. **Research lookup** - `get_serve_points`. Done when Postgres tests pass both section 3 checks.
- [x] 4. **Coverage report** - rules, queries, command and JSON. Done when tests cover each status and
  tour, and the database refuses a write inside the report's transaction.
- [x] 5. **Docs and Verify** - `docs/commands.md`, the stale line in `tennis_match_sim.py`'s docstring,
  the local employer guide, and the hand-over commands. Done when the full Verify command passes.

## Files / areas

- `api/app/db/migrations/versions/0063_player_match_stats_serve_points.py`
- `api/app/core/tennismylife.py`, `api/app/ingest/tennismylife.py`
- `api/app/repositories/player_match_stats.py`
- `api/app/core/tennis_coverage.py`: make its box-score linking rule public, with no change in behavior
- New: `api/app/core/tennis_serve_coverage.py`, `api/app/repositories/tennis_serve_coverage.py`,
  `api/app/ingest/tennis_serve_coverage.py`
- Tests beside the existing ones in `api/tests/` and `api/tests/postgres/`

## Data / contracts

**Columns** (`SMALLINT`, nullable, no default, no backfill in the migration):

| Column | Source field (`w_` or `l_`) |
|---|---|
| `service_points` | `svpt` |
| `first_serves_in` | `1stIn` |
| `first_serve_points_won` | `1stWon` |
| `second_serve_points_won` | `2ndWon` |

**Missing stays empty.** The four are stored together or all left empty. They are empty when any is blank
or not a whole number, when `svpt` is 0 or above 32,767 (the column's limit), or when they cannot be true (`1stIn` above `svpt`, `1stWon` above
`1stIn`, or `2ndWon` above `svpt - 1stIn`). A 0 in the other three is a real count. The rest of the box
score is stored as it is today, and serve points alone never create a row.

**Absent columns.** The four are not added to the required columns. A file without them still stores its
box scores and logs a warning. Failing the run would also block the daily candidate ELO, which men's
Challenger forecasts use.

**End date.** The ingest gains `--until YYYY-MM-DD` (inclusive tournament start date, default today), so a
reload touches a fixed period that the report can cover exactly.

**Upsert.** Each new column uses the existing `COALESCE(new, stored)` rule. The unique key is unchanged.

**Lookup.** `get_serve_points(db, pairs)` takes `(player_id, match_id)` pairs and returns a `ServePoints`
with the four values, `stats_id` and `source='tennismylife'` for each pair it can prove. It calls
`get_box_score_candidates(sources=("tennismylife",))` and the unchanged `join_box_score`, then reads the
columns by row ID. When the joined row has none, an otherwise identical stored copy may supply them: one
match can sit under two source keys. Copies that disagree return nothing. TennisAbstract rows never enter it, so they cannot hide the serve points. A pair that
does not join, or has none, is left out.

**Coverage command** (read-only transaction, same cutoff rules as item 79):

`python -m app.ingest.tennis_serve_coverage --start YYYY-MM-DD --end YYYY-MM-DD [--cutoff ISO] [--json PATH] [--check-sources]`

- **Denominator:** completed distinct singles in the window, by ATP, WTA, Challenger and WTA 125, using
  item 79's grouping, tours and exclusions.
- **Three counts per tour**, each covered, missing or unknown for both players: a box score from any
  source, a TennisMyLife box score, and serve points. The steps between them show whether a gap is a
  missing match, a missing source or a missing field.
- **Linking:** item 79's rule (opponent's full name and date window), which reads no winner or score. The
  lookup also checks the score, so it can return slightly fewer matches than the report covers.
- **Fingerprint:** row count and a hash of the statistical values for each source, leaving out
  `fetched_at`, over box scores dated inside the window. Giving the report the reload's own dates covers
  exactly the rows the reload can touch.
- **`--check-sources`** runs two checks and prints counts only. It reads winners and scores to link rows.
  - **Lookup:** a player-match is eligible when item 79's rule links it to one TennisMyLife row that stores
    valid serve points. That is decided without the lookup, so an empty lookup cannot pass. Every eligible
    one must come back with the same four values. The only excuse is the shared join refusing the row, and
    those are counted by reason.
  - **Precedence:** of those, where TennisAbstract also links with aces or double faults, the shared join must
    never return the TennisMyLife row.
  - **Not judged:** a player with several TennisMyLife rows that could be theirs is counted, not judged.
  - **Box score** keeps item 79's rule (aces or double faults). A row with serve points and neither still
    counts as serve points and is still checked.
  - **Verdict:** `FAIL` on any violation, including a right value from the wrong row or source.
    `INSUFFICIENT EVIDENCE` when no single player-match proves both checks, or when every eligible row of a tour was refused. Both exit 1. Only `PASS` exits 0.

## Acceptance checks (section 3)

| Check | Proved on synthetic data by | Proved on real data by |
|---|---|---|
| Both sources stored: the lookup returns TennisMyLife serve points, the shared join still returns TennisAbstract | Postgres test, step 3 | `--check-sources` with no failures |
| Identical files loaded twice: no duplicates, same row counts, values, grading and projections | Postgres test, step 3: run the production grading (line settlement and the prop check) and projection (`props-v3` and the match simulation) code before the reload, after it and after a second load, and compare the full outputs | Equal file hashes in both run logs, and equal fingerprints. These prove the stored values only; the synthetic test proves the outputs |
| Coverage reported by tour, missing never zero | Tests, steps 2 and 4 | One report run after the reload |

The ingest will log each file's SHA-256, so two runs can be shown to have read identical files. Run the
pair outside the daily jobs, which also write these rows.

## Reload plan (not run in this build)

Each line needs its own yes, in this order:

1. **Apply `0063` before the merge.** The ingest names the new columns, so merging first would fail the
   next daily run. Old code ignores the columns, so the early migration is safe.
2. **Merge.**
3. **Dry run:** `python -m app.ingest.tennismylife --since 2025-12-01 --until 2026-12-31 --dry-run` (downloads files and reads
   player names, writes nothing).
4. **Reload:** the same command without `--dry-run`. About 13 months, in one transaction.
5. **Coverage report** with `--check-sources`, over 2025-12-01 to 2026-12-31.
6. **Second load, then the report again,** to compare fingerprints.

Undo: `downgrade -1` drops only the four columns. It does not undo rows the reload added.

## Limits

- **The first reload can add or refresh older TennisMyLife rows**, as any `--since` run does. Display pages
  may then show box scores that were blank. Grading, adoption and projections do not read them.
- **The reload overwrites `fetched_at`.** Item 79's December report, rerun with its old cutoff, would
  then call those box scores unknown. Its saved output stays valid. For the January rerun, use a cutoff
  later than the reload.
- Only tracked players are stored, so an opponent we do not track leaves the match missing.
- Coverage says a value is stored. It does not show the value was known before a match.

## Testing

- Synthetic fixtures only. Write the failing test first for the parser and the coverage rules.
- SQL tests use a throwaway `pgvector/pgvector:pg17` container on 127.0.0.1 through `TEST_DATABASE_URL`.
- `DATABASE_URL` stays a dummy local address in this worktree, so no test can reach the shared database.
- **Local results, 2027-01-01:** the full Verify command's parts all pass, run side by side: web lint,
  docs lint, typecheck, build, 2,258 web tests, API lint and 8,655 API tests. All 497 Postgres tests pass on
  the throwaway database. Migration `0063` upgraded, downgraded and upgraded there.
- The reload test was shown to fail when grading is made to read TennisMyLife, and when the load is made
  to change rolling stats.
- Baseline on 2027-01-01 at `77f69ab6`: CI Verify passed, and the 222 related tests pass locally.

## Notes for the AI

- Never edit `app/core/box_score_join.py`.
- Real coverage counts stay out of the repo and the PR: the repo is public.
- Item 80 stays unchecked until the real-data column above is done.

## Decisions

Decided by the owner on 2027-01-01:

1. A serve-point total of 0 is stored as empty.
2. A file without serve columns warns instead of failing the daily run.
3. The reload may refresh older display box scores, and needs its own yes before it runs.
