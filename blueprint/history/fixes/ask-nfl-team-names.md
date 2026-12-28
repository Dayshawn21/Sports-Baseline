# Fix: Ask Lineform cannot find NFL teams by name

**Type:** Fix
**Status:** merged 2026-12-28 UTC (#107, `0d69c9f9`).
**Branch:** `fix/ask-nfl-team-names`

## The problem

`find sport=nfl query=Eagles` returns nothing even when PHI is on the slate, and Ask
then told a user the Eagles were on no slate. The NFL branch of `_find_candidates`
(`api/app/services/ask/tools.py`) builds team candidates only from slate rows, which
carry codes (`HOU @ PHI`). The NBA branch also adds each team's full name; NFL never did.

Found on 2026-12-27 by the paid eval case `nfl-team-next-game`.

## The fix

Add each NFL team's full name as a team candidate beside its code, as NBA does. The
names come from the table already in `app/core/nfl_odds.py`, read through a new public
`team_full_name(code)`. The matcher in `app/core/ask_find.py` does not change, so NBA
and tennis lookups cannot change.

Keep the edit to one statement in the NFL branch: the unmerged `feature/ask-nhl-answers`
edits the same function.

## Build steps

- [x] 1. Failing tests, then the lookup and the NFL candidates. Done when Eagles,
  Philadelphia, Philadelphia Eagles and PHI each find the team and its game, New York
  finds both teams, and every slate code has a name.

## Verify

- `python -m app.services.ask.preview find sport=nfl query=Eagles` (free, read-only)
  returns the game.
- The Verify command in `AGENTS.md`.
- Not run: `app.evals.ask` and `app.services.ask.chat` are paid requests.

## Notes

- **CI:** Verify and Secret scan passed on the pull request. Locally, 7,917 API tests passed.
- **Preview:** on real week 16 data, `Eagles` returned game 225 and `New York` returned both teams.
- **Codes:** all 32 codes stored for the 2024 to 2026 seasons have a name.
- **Still open:** mixed forms such as `LA Rams` or `NY Giants` match nothing (`Rams` and
  `Giants` work), and the paid eval case `nfl-team-next-game` was not rerun.
