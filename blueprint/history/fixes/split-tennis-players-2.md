# Fix: More split tennis players resolve to one row

**Type:** Fix
**Status:** built, row merge not run
**Branch:** claude/split-tennis-names-2-67b63e

## The problem

The first fix (`blueprint/history/fixes/split-tennis-players.md`) merged the 25 people
who shared a completed match pair across feeds. A wider review on 2026-12-27 looked at
every pair of player rows, by name, by box score, by provider match list, by birth date
and by Elo movement. It found 74 more people held in 152 rows.

For most of them TennisAbstract writes the weekly Elo to one row while livetennis writes
the matches to another, so a new match finds a stale Elo or none.

## The fix

- Add 75 confirmed spellings to `KNOWN_NAME_NORM_ALIASES`. The canonical spelling is the
  one TennisAbstract's Elo feed writes to; without Elo, the one its player page uses.
- A spelling counts as confirmed only with evidence beyond the name: a shared box-score
  key, one provider id, the other row's scored matches in a spelling's own box scores or
  TennisAbstract page, or an exact provider birth date with no rival.
- Groups with no such evidence are left out. So are the wrong-person rows, where
  livetennis sent another real player's name. Tests pin those names apart.
- "Joao Goncalves" is merged but gets no alias. The name is too common, and only the
  retired Sofascore feed sent it.
- No stored row changes in this branch, and no model is retrained.

## Release order

The wrong-player repair (see PR 104) runs first, then the row merge, then this branch lands.
The rows must be merged before the aliases ship. For 40 of the 74 people the row the
aliases point to holds fewer than 10 decided matches, while the row in use today has 10 or
more, so shipping the aliases alone would drop Elo from their blend.

The merge is prepared and rehearsed on a local copy, not run. It retires 78 rows into 74.
Nine people keep a row whose id the ELO forward test pins, and eight of those rows take the
canonical spelling from the retired row. The script refuses to retire a pinned id.

## Build steps

- [x] Failing tests, then the aliases. Done when each confirmed spelling normalizes to
  its canonical name, the lookalike names stay apart, and Verify passes.
- [x] Merge script with a backup and restore, rehearsed on real rows locally. Done when
  the rehearsal and restore leave every table unchanged, and the ELO dry run on the merged
  copy reports 0 identity conflicts.
- [ ] Run the merge on Neon, then land this branch before the next tennis ingest. Needs
  the user's yes.

## Verify

The Verify command, plus `pytest tests/postgres` against a throwaway Postgres.
