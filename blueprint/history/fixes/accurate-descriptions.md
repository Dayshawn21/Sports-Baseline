# Fix: accurate project descriptions

**Type:** Fix
**Branch:** `docs/accurate-descriptions`
**Plan:** deliverable 1 of `docs/90-day-plan.md`

## The problem

- `AGENTS.md` described a tennis-only app that tracks placed bets. Bet tracking was removed on
  2026-10-15.
- The README said NHL has no model and no picks, left out soccer, called the in-house ELO a
  candidate, and had old migration and test counts.
- The site said the soccer model was still to be tested. It was tested on 2026-12-02 and did not pass.
- Build-plan item 41c and `docs/challenger-elo-plan.md` did not say that men's Challenger forecasts
  use the TennisMyLife ratings.

## The fix

Every public description names the same scope: tennis, NFL, NBA and NHL, with soccer schedules and
odds and no soccer model. 41c stays open only for retiring the local TennisAbstract ELO step. Text
only: no projection, pick, color or data change.

## Done when

- `AGENTS.md`, the README, the page description, How it works and the project overview agree on the
  sports and on what counts as a pick.
- Verify passes.
- The GitHub description, website link and topics are drafted for the user. Publishing them needs a
  separate yes.
