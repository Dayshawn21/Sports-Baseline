# Feature: Tennis coverage report

**From build-plan:** feature 79
**Build attempt:** 1
**Branch:** feature/tennis-coverage-report

## Goal

A read-only command that says, for a fixed UTC window and by tour, how many scheduled singles
matches had each input stored before they started. It answers four questions:

- How complete is our tennis data?
- Which inputs are missing most often?
- Which tour has the largest coverage gaps?
- Can we prove each input was available before the match started?

This is deliverable 2 of `docs/90-day-plan.md` (section 2), started early at the owner's request.
The registered dates, definitions and thresholds of every study stay as they are.

## In scope

- `python -m app.ingest.tennis_coverage --start YYYY-MM-DD --end YYYY-MM-DD [--cutoff ISO] [--json PATH]`
- Five pre-match inputs, each `covered`, `missing` or `unknown`, with counts, denominators and percentages.
- Box-score coverage over completed matches, reported on its own.
- Terminal tables, a JSON report, each tour's largest gap, exclusions and limitations.

## Out of scope

- Any write, migration, backfill, provider request, schedule or web page.
- Winners, scores, settled props, hit rates, losses, interim study results, predicted probabilities.
- Ace or total-games counts. The January 8 to February 4 decision is made after the period ends, so
  prop lines are counted across all stats and never split by stat.
- Deliverables 3 and 4 (serve points, the ace page).

## Build loop

The owner approved one pass through implementation and local verification. Nothing is committed,
pushed or opened as a PR without a separate yes.

## Build steps

- [x] 1. **Rules** - `app/core/tennis_coverage.py`: merge stored copies, classify tours, and mark each
  input covered, missing or unknown from stored times. Done when unit tests cover every rule below.
- [x] 2. **Reads** - `app/repositories/tennis_coverage.py`: SELECT-only queries that never name a
  winner, score or result column. Done when they run against a migrated Postgres.
- [x] 3. **Command and output** - `app/core/tennis_coverage_report.py` and
  `app/ingest/tennis_coverage.py`. Done when an empty window exits 0, the same data and cutoff give
  identical output, and the database refuses a write in the report's transaction.
- [x] 4. **Docs** - `docs/commands.md`, with the limits. Done when `npm run lint:md` passes.

Not done by this branch: deliverable 2 also needs a real run that names each tour's largest gap.
That run reads the shared database and waits for the owner.

## Files / areas

- `api/app/core/tennis_coverage.py`, `api/app/core/tennis_coverage_report.py`
- `api/app/repositories/tennis_coverage.py`, `api/app/ingest/tennis_coverage.py`
- `api/tests/test_tennis_coverage.py`, `api/tests/postgres/test_tennis_coverage.py`
- `docs/commands.md`, `blueprint/build-plan.md`

## Data / contracts

**Window:** whole UTC days, both dates included. **Cutoff:** an aware time no later than now, printed
in full so it can be passed back. Default: now.

**Denominator:** distinct singles starting in the window and by the cutoff. Copies of one match (same
two players within 12 hours, `app.core.tennis_match_repeats`) count once, at the earliest start of the copies
that are not cancelled. Live copies are merged first; a cancelled copy then joins the nearest live match
within 12 hours, or is an exclusion.
Cancelled matches and matches not started by the cutoff are left out and counted. Ingest already
drops doubles and team ties.

**Tours:** ATP, WTA, CHALLENGER, and WTA 125 by `display_tour` (a Challenger match with a WTA player
and no ATP player). Any other stored tour is `UNCLASSIFIED`. Challenger matches whose players do not
confirm the men's tour are counted, because they may be WTA 125.

| Input | Table and time | Time moves on refresh? | Counts when |
|---|---|---|---|
| Linked odds event | `match_odds.fetched_at` | No, insert only | any price row for the match |
| Two-sided price | `match_odds.fetched_at` | No | one moneyline row has both sides |
| Forecast | `predictions.generated_at` | No | the row has a win probability (only checked for null) |
| Both players' stats | `player_rolling_stats.computed_at` | **Yes** | each player has an overall 52-week row |
| same, frozen proof | `predictions.generated_at` | No | the forecast's input snapshot has a non-zero `d_matchup_srv_ret`, which needs both players' stats (absent stats are stored as 0) |
| same, frozen proof | `prop_projection_snapshots.snapshot_at` | No | that player's `matches_count` is above 0 |
| Prop line | `props.fetched_at` | **Yes**, on a same-day refresh | a PrizePicks line for a player in the match |
| same, frozen proof | `prop_projection_snapshots.snapshot_at` | No | a frozen row for the line |
| Box score (after) | `player_match_stats.fetched_at` | **Yes** | both players have aces or double faults (only checked for null) |

**Status of a pre-match input:**

- `covered`: a stored time is before the earliest stored start.
- `missing`: nothing is stored, or an insert-only row first appeared after the start.
- `unknown`: a row exists but cannot be dated before the start: its time moves on refresh, the match
  has no start time, or two feeds disagree on the start and the row falls between them.
- For both players' stats, one missing player makes the match missing; else one unknown makes it unknown.

**Prop line identity:** player, match, stat, payout (blank means standard) and line. Links follow the
board's rule: the stored match, or the nearest one within 12 hours when the stored link is absent, cancelled or
more than 12 hours away. Matches stored after the cutoff are never link targets. A line is covered only
when a stored time is also before the start PrizePicks gave it.

**Box scores:** linked by player, the opponent's full name or known alias, and the existing date window,
never by result or score. Initials, dropped names and variants make the match unknown. When two completed meetings of the same players could own one row, the match is unknown.

**JSON:** `schema_version` 1. Zero denominators give `null` percentages. No generated-at time, so the
same data and cutoff give the same bytes.

## Testing

Unit tests for the rules and output, and Postgres tests for the SQL, the read-only transaction and
an end-to-end run, all on synthetic rows. A source check fails if the queries name a winner, score,
result or probability value, or any write statement.

## Notes for the AI

- Never run the real command, or point a test at the shared database, without a yes in chat.
- `not_a_repeat` and `join_box_score` read winners or scores, so this report cannot use them.
