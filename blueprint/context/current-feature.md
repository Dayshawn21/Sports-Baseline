# Fix: Livetennis stores a match under the wrong real player

**Type:** Fix
**Status:** built and tested, in review. The data repair is rehearsed, not run.
**Branch:** `claude/wrong-player-matches-c41ef1`

## The problem

The livetennis feed sometimes sends a different real person for a match: the exact
name of Ying Zhang for Zhizhen Zhang, Andres Martin for Andrej Martin. The name
resolves to a real `players` row, so the match, its winner and both players'
history are stored under the wrong person. An alias cannot fix it, because it
would merge two real people.

365 stored matches are confirmed wrong and 62 are unclear (snapshot 2026-12-28 UTC).

## The fix

Before any player row is touched, `write_to_db` checks the match and skips it, with
a log line, when one of these holds:

1. **Provider id conflict.** The player id in the payload is held by another row
   whose name is more than a spelling variant away. Today the id is moved to the new name.
2. **Circuit clash.** One player has only ATP results and the other only WTA results,
   from at least 2 decided matches each.
3. **Reviewed list.** Names whose own record, id included, has repeatedly stood for
   someone else. Nothing in the payload can tell those matches apart.

The rules are pure functions in `app/core/tennis_identity.py`; the SQL is one read
per write in `app/repositories/players.py`.

## Out of scope

- `KNOWN_NAME_NORM_ALIASES` and merging `players` rows (a sibling task).
- A first-time mix-up between two people on the same circuit, when the payload carries the
  wrong person's own id. No field reveals it.
- The repair script, which lives with its notes outside the repo.

## Build steps

- [x] 1. Failing tests for the rules and for `write_to_db`.
- [x] 2. The rules, the read, and the check in `write_to_db`.
- [x] 3. Measure false positives on a local copy of the stored matches.
- [x] 4. Verify.

## Measured on the stored matches

| Rule | Known wrong matches caught | Other matches skipped |
|---|---|---|
| Circuit clash, after the repair | 145 | 0 of 39,106 |
| Circuit clash, before the repair | 1 | 2, both Ying Zhang's own |
| Reviewed list | 50 | 36, of which 21 since the live ingest began |
| Provider id conflict | not measurable, payload ids are not stored | not measurable |

Of the 51 wrong matches since the live ingest began (2026-08-27), the circuit rule and the list would have caught 31. The others are mostly one-off names.

## Verify

- `npm --prefix web run verify && cd api && python -m ruff check . && python -m pytest`
- `pytest tests/postgres` against a throwaway Postgres.
