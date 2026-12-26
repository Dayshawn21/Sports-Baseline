# Fix: Differently spelled tennis players resolve to one row

**Type:** Fix
**Status:** completed
**Branch:** fix/split-tennis-players

## The problem

The retired Sofascore feed, livetennis and TennisAbstract spell some names
differently. `players.name_norm` is unique and matched exactly, so an unmapped
spelling creates a second player. That splits the person's Elo and form. The
repeat rule from #96 needs both player ids to match, so it still counts their
matches twice.

Read-only review on 2026-12-25 of the 148 completed match pairs, one row per
feed, that start within 4 hours and share exactly one player id:

| Verdict | Pairs | Players |
|---|---|---|
| Same person, different spelling | 106 | 25 |
| Wrong person sent by livetennis | 28 | 6 |
| Unrelated matches by one opponent | 14 | - |

- The 25 people hold 53 player rows. 1,373 of the 41,809 completed matches
  counted after #96 involve one of them, and 108 of those are repeats that would
  drop out of the Elo inputs once each person has one id.
- For 12 people livetennis writes matches to one row while TennisAbstract writes
  weekly Elo to another, so a new match finds a stale Elo or none.

## The fix

- Add the confirmed spellings to `KNOWN_NAME_NORM_ALIASES`. Every resolver and
  ingest normalizes through it, so `resolve_player` and `_resolve_or_create`
  need no change of their own.
- The canonical spelling is the one TennisAbstract's Elo feed writes to. Where
  there is no Elo, it is the correctly ordered name, else livetennis's.
- Wrong-person rows are not aliased. The provider sends the other player's exact
  name and rank (Ying Zhang for Zhizhen Zhang), so an alias would merge two real
  people. Tests pin those names as different players.
- `upsert_match` moves a stored match to the re-resolved player. It used to update
  only `winner_id`, so an alias could leave a winner who was neither player (two
  stored matches show it). A feed that swaps sides keeps the stored sides, even when an
  alias moves a player in the same update.
- This branch changes no stored row, and no model is retrained. The existing rows were
  merged separately (see Release order).

## Release order

The rows had to be merged before the aliases shipped: 16 of the 25 kept rows held
fewer decided matches than the row they replace, and 7 of those players would have
fallen below the 10-match Elo gate.

The merge ran on Neon on 2026-12-26 at about 05:06 UTC, with the user's approval. It
moved 28 duplicate players onto 25 kept rows and removed 958 surplus stats, Elo and
h2h copies. No match or prop was removed. Decided matches counted went from 41,024 to
40,939, the 85 repeats. The deploy of this branch restarts the API, whose history
cache does not notice repointed ids.

## Build steps

- [x] Failing tests, then the aliases. Done when each confirmed spelling
  resolves to one player through `resolve_player` and `_resolve_or_create`, the
  lookalike names stay apart, and Verify passes.
- [x] Failing test, then the `upsert_match` fix. Done when a stored match whose
  player resolves to another row finishes with a winner who is one of its players.

## Verify

The Verify command, plus `pytest tests/postgres` against a throwaway Postgres.
