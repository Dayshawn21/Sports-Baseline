# Fix: Repeated completed tennis matches are counted twice

**Type:** Fix
**Status:** implemented, awaiting review
**Branch:** fix/repeated-tennis-matches

## The problem

The retired Sofascore ingest stored matches as `sofascore:<id>` until
2026-05-24. The livetennis backfill on 2026-08-27 stored the same matches again
as `livetennis:<id>`, because `upsert_match` only recognises its own key. The
provider also lists a few matches under two ids of its own. Every reader of
completed matches then counted both rows: the Elo and history indexes, form,
meetings, match logs and workload. The training export has the same problem and is
fixed on `feature/tennis-model-comparison`, so `train_model.py` is untouched here.

## The fix

- One shared SQL rule, `not_a_repeat(alias)` in `app/repositories/matches.py`,
  used by every reader that counts or lists completed matches.
- Two completed rows are the same match when they have the same two players and
  start within 12 hours (within one calendar day when a start time is missing).
  A plain one-day rule would drop genuine rematches: a qualifying final and the
  next day's main draw start 25 hours or more apart, repeats under 6.
- Tour is not compared: livetennis filed 61 women's and Challenger matches as ATP.
- The kept row is the first stored one that has a winner. That is the Sofascore
  copy, which has the finished score, the right surface, and the odds and props.
- The livetennis ingest does not insert a completed match already stored under
  another key.
- No row is deleted or updated, and no model is retrained.

## Build steps

- [x] Failing SQL tests, then the shared rule in the readers. Done when a repeat
  counts once and a next-day rematch still counts.
- [x] Failing ingest test, then the insert guard. Done when a completed match
  stored under another key is not inserted again.

## Verify

`pytest tests/postgres` against a throwaway Postgres, then the Verify command.
