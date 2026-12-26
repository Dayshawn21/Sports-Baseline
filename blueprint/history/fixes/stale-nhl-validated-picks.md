# Fix: Stale NHL validated picks

**Type:** Fix
**Status:** verified
**Branch:** `fix/stale-nhl-validated-picks`

## The problem

`game_picks` in `api/app/services/nhl/prop_adoption.py` treats a line as still
offered when its `fetched_at` equals the newest one **among that game's own
rows**. A game that drops out of later pulls has no newer row, so its old picks
stay green on `/nhl/props` and Today until puck drop. The same happens when later
pulls fail.

This is 56e's approved rule as written, so changing it is a rule decision.

## What the stored data shows

Read-only, 2026-12-25. NHL PrizePicks rows from 2026-10-23 to 2026-12-26 UTC:
356,438 lines, 176 pulls, 441 games listed before puck drop. No outcomes, holdout
or paid request.

| Question | Measured |
|---|---|
| How is `fetched_at` stamped? | Once per pull: 176 stamps, no overlapping id ranges. The column defaults to `now()` and a pull is one transaction. |
| How often does a pull cover only some listed, unstarted games of a date? | 0 of 211 pull-and-date pairs |
| How often does a listed game vanish before puck drop? | 0 of 1,279 checks after first listing. All 430 started games were in their last pull before the start. |
| Do pulls fail? | 0 of 176 workflow runs. One stored no lines (2026-11-26 03:39 UTC), with no game in the next 36 hours. |
| How old is the last pull at puck drop? | Median 2.0 h, 90th percentile 16.8 h, longest 23.7 h |
| Do single goblin shots lines go stale between pulls? | Gone by the next pull: 1.8% within 4 h, 8.3% after 12 h or more |

So the gap is real in code but **has not been seen in nine weeks**. This is a
safeguard, not a repair of picks known to be wrong.

**Why a partial pull is unlikely:** NHL has one PrizePicks board, read in one
request and stored in one transaction. A rate limit or crash stores nothing.

**Limits of the data:**

- Pulls are hours apart, so a game pulled and reposted in between is invisible.
- `game_id` is today's value; the nightly relink can fill in old rows. Logs of 126
  pulls show at least 97% of lines linked to a **player** at the time. They do not
  report game links.
- An empty board stores no row, so `sport_prop_lines` cannot tell it from a failed
  pull.

## Options compared

"Wrongly gray" replays the real pulls. "Caught" plants a failure in them.

| Rule | One game pulled (427 games) | Whole date pulled (427) | Pulls fail or board empty | Wrongly gray |
|---|---|---|---|---|
| Today: newest in the game | 0 | 0 | No | 0 |
| Newest across the date | 414 | 0 | No | 0 |
| Newest NHL pull, any date | 427 | 287 | No | 0 |
| Maximum age 20 h alone | No | No | Partly | 42 games, 0.7% of listed time |
| Maximum age 22 h alone | No | No | Partly | 18 games, 0.1% |
| Maximum age 24 h alone | No | No | Partly | 0 |
| **Newest NHL pull, plus 24 h** | **427** | **287, rest by age** | **Partly** | **0** |

- **Date scope is not enough.** It is blind when the pulled game is the last one
  left on its date, and when the whole date goes.
- **A short age limit is wrong here.** Pulls stop overnight, usually about 19
  hours. A 12 h limit would gray 390 games for part of their last day.
- **24 h is a backstop, not outage detection.** If every pull failed on a game
  day, it would gray 64 of the 356 games listed the day before by puck drop (22 h:
  173; 20 h: 286). A two-day outage grays everything.

## The fix

**Recommended rule.** A line is still offered only when both hold:

1. It is in the **newest stored NHL pull**, whatever games that pull covers.
2. That pull is **less than 24 hours old**.

**If a partial pull ever happens,** the missing game's picks go gray until the
next pull lists it again, usually about 3 hours later and up to about 19
overnight. Stored rows cannot tell that from a withdrawal. Requiring two misses
in a row would avoid it, but would keep every truly withdrawn game green for one
more pull. With no partial pull in 211, one miss is the better trade.

**Implementation:**

- `repositories/nhl.py`: add `get_newest_prop_pull(db) -> datetime | None`,
  filtered to `sport = 'nhl'`, `provider = 'prizepicks'` and
  `segment = 'full_game'`, with `ORDER BY id DESC LIMIT 1`. That took 6 ms;
  `max(fetched_at)` scans the table and took 538 ms. Ids follow pull order. No
  migration.
- `services/nhl/prop_board.py`: in `build_prop_board`, read the adopted slices,
  then the newest pull (only if something is adopted), **then** the lines. A pull
  landing between the two reads then cannot gray the whole board. Keep all of it
  before `load_projection_inputs`, whose failed read can abort the transaction.
- `services/nhl/prop_adoption.py`: `game_picks` takes the newest pull instead of
  working it out from the game's rows. `offered` becomes `fetched_at >= newest`
  and `now - newest < MAX_PULL_AGE`, a named 24-hour constant with its reason.
  No pull means no picks.
- Update the `offered` comment in `core/nhl_prop_adoption.py` and the
  "still offers it" line in `docs/nhl-display.md`.

**Must not change:** 27i's ranking rule, 56d's check, frozen rows, versions, which
rung wins a ladder, a reissued rung keeping its pick, the lines and gray numbers
served, and the response shape. No web change.

**Out of scope:** recording empty pulls (needs a table), the pull schedule, and
showing a pull's age on the board.

## Build steps

- [x] **Step 1 - Failing tests, then the rule.** In
  `tests/test_nhl_prop_adoption_service.py`, run these first and show the ones
  marked **fails now** failing:

  | Test | Expect | Today |
  |---|---|---|
  | Two games, one missing from the newest pull | that game has no picks, the other keeps its own | **fails now** |
  | Every game on the date missing; the newest pull has only another date | no picks | **fails now** |
  | Last unstarted game on its date missing from the newest pull | no picks | **fails now** |
  | Newest pull exactly 24 h old | no picks | **fails now** |
  | Newest pull one minute under 24 h old, holding the line | the pick stays | passes, guard |
  | Overnight gap of 19 h, line in the newest pull | the pick stays | passes, guard |
  | Lines from a pull newer than the one read first | the picks stay | passes, guard |
  | No stored pull | no picks, and the board is still served | new input |
  | Build order | adopted, newest pull, lines, then context | **fails now** |
  | Nothing adopted | the newest pull is not read | new read |

  Rewrite `test_a_line_missing_from_its_games_newest_snapshot_is_withdrawn`: it
  pins the old scope by expecting game 2 to keep `p3`. Keep its other half, that
  the newest pull is read across every payout, not among goblins alone.

  *Done when* the tests failed for the stated reason, then pass with the fix, and
  `prop_ranking_rule.py` and `prop_ranking_check.py` have no diff.

- [x] **Step 2 - Query test and docs.** Add a `tests/postgres` case for
  `get_newest_prop_pull`: it ignores other sports, providers and segments, and
  returns None on an empty table. Update the comment and `docs/nhl-display.md`.
  *Done when* it passes against a local Postgres and the docs state the new rule.

## Verify

- Run the full Verify command from `AGENTS.md`, and `/invariants-review`.
- Read-only on the current board: picks before and after the change match when the
  newest pull is under 24 h old and lists every unstarted game.
- `/nhl/props` and Today show the same picks as before the change on that board.

## Decision for review

**Approve the rule: newest NHL pull, no more than 24 hours old?** The one real
choice is the age limit. 22 h would catch more of a one-day outage (173 games
instead of 64), but would have briefly grayed 18 correct games since October.

### Evidence (2026-12-25, on `2b827280`)

- **Failing first:** six test cases failed under the old rule, then passed.
- **Verify, run as parallel pieces:** web lint, docs lint, typecheck, build and
  2,163 web tests passed; `ruff` clean; 7,679 API tests and 433 Postgres tests
  passed. The web results are from `c7cf306c`; no `web/` file changed since.
- **Invariants review:** no findings.
- **Real board**, read-only, 2026-12-26: 33 picks, as before the change, with all
  11 games in the newest pull. In the browser at 1440px, `/nhl/props` and Today
  showed them as before.
- **Approved rule:** newest NHL pull, less than 24 hours old.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":8313,"specSha256":"9d51588bbb001e407eabf435788a3875135a3ed85eeca3e658e33d8a6580b66c","branch":"refs/heads/fix/stale-nhl-validated-picks","head":"2b82728053ed4c05b60072ff9383f065d96c2912","baseRef":"refs/heads/master","baseCommit":"2b82728053ed4c05b60072ff9383f065d96c2912","sourceTree":"78cdc8554db260cca394f20f9a99151f05dcffad","landing":"local-merge","absentOptional":[]} -->
