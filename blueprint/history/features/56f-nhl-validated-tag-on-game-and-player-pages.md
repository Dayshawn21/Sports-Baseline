# Feature: NHL Validated tag on game and player pages

**From build-plan:** feature 56f
**Build attempt:** 1
**Branch:** `feature/nhl-validated-tag-on-game-and-player-pages`
**Status:** verified

## Goal

A Today card for an adopted NHL line opens a player page where that same line is
gray. Show the Validated tag on that line on the player page and the game page,
from the same server decision the props board uses. Nothing else turns green.

## Current state

Read on 2026-12-25 from public production endpoints, before 2026-12-26 games:

- 33 picks on the date, all goblin over in Shots on Goal, at most 5 in one game.
- Game page body (PIT @ CAR): 287 lines, 94 KB raw, 6.5 KB compressed. Player
  body: 7.1 KB raw, 1.1 KB compressed. Neither endpoint is cached.
- The stored check (`nhl_model_ranking`) is 1.6 KB.
- Both pages still list withdrawn lines. Ben Kindel's goblin 1.5 was last seen
  at 2026-12-25 01:29 UTC; the game's newest snapshot is 2026-12-26 01:24 UTC.

## Design

### How the pages get the picks

Both endpoints call 56e's `load_adopted` and `game_picks`. No new endpoint, job,
table or cache, and no grading on request.

| Endpoint | Added field | Why this shape |
|---|---|---|
| `GET /nhl/games/{id}/line-only-props` | `adoptedPicks` list, default `[]` | Same as each `/nhl/props` game, so the web reuses the board's join and about 290 lines do not each carry a null |
| `GET /nhl/players/{id}/props` | `adoptedPick` on each line, default `null` | These lines carry no provider ID to join on, and one player has few lines |

### Does the ladder still see every line it needs?

- **Collapse: yes.** A ladder is one player, game, market, payout and side. The
  game endpoint loads the whole game; the player endpoint loads all of that
  player's lines. Neither collapses over a partial ladder.
- **"Still on offer": from the newest NHL pull, not from the rows loaded.** The
  prerequisite fix has `game_picks` take the newest stored pull across all games,
  and count a line as offered only when it is in that pull and the pull is under
  24 hours old. Both pages pass that same value, so a player whose lines were all
  withdrawn shows no pick, even though the player page loads no other rows.

### Request cost

| Endpoint | Extra reads | Extra work |
|---|---|---|
| Game props | One primary-key read of the 1.6 KB check, plus `get_newest_prop_pull` when something is adopted (6 ms in the fix's measurement) | Projects the game's goblin lines again (23 in the sample) |
| Player props | The same two reads; the newest pull is read on every request | Projects the player's goblin lines again |

The check is not read unless the game has a start time still ahead, because no
pick is possible then. That also stops a "no stored check" warning on every view
of an old season's game.

### Read order

The newest pull is read **before** the lines. Otherwise a pull stored between the
two reads makes every line look withdrawn. Both adoption reads also come before
any context read, whose failure can abort the transaction.

- **Game page:** game, check, newest pull, lines, then `load_projection_inputs`.
- **Player page:** newest pull, lines, game, check, then `assemble_games`. The page
  finds its game from the lines, so it cannot know yet whether a pick is possible
  when it reads the pull.

### What turns green

| Page | Green | Stays gray |
|---|---|---|
| Game page, `Other lines` cell (and its phone copy under the player's name) | The adopted rung only, as the board's chip: `Validated` tag, `OVER`, line and type, `P(over) 88.6%`, `+12.8 pts` | The other rungs, player name, Standard, Proj, Gap, P(over) column, line counts |
| Player page, PrizePicks lines table | On the adopted row: the `Validated` tag beside the type, and the P(over) value with its margin beneath | That row's type tag, line, Gap, P(under) and Updated; every other row |
| Player page, everything else | Nothing | Projection block, form chart, averages, game log, projection history, market tabs |

- **The type tag stays gray**: a goblin is a payout tier, not a signal.
- **If a standard slice adopts later**, its tag sits with the Standard line on the
  game page, as on the board. An adopted under colors P(under) on the player page.
  No code change is needed for a new slice.
- **Order does not change** on either page (decision 1).

### Text

With no pick shown, both pages read exactly as today. With one:

| Where | Text |
|---|---|
| Game page, under the heading; player page, above the lines table | "Goblin overs marked Validated passed a forward check; everything else is reference. Margin is the model's probability minus the payout's break-even, which assumes a goblin leg pays 1.32x." |
| P(over) caption, all three pages | "P(over): model estimate for that line, a pick only where marked Validated", replacing "not a pick on its own", which contradicts a tag beneath it |
| Projection caption | Unchanged: the 20-game average is never a pick on its own |

The lead names the adopted kinds from the picks shown, as `nhlBoardLead` does. It
follows the visible rows, so filtering every pick away removes it.

### Puck drop

- **Server:** `game_picks` returns nothing once `start <= now`, for a missing
  start, for a postponed game and for a playoff game.
- **Web:** an open page drops the tag, lead and caption change at puck drop
  without a refetch, using `useNow` (checked each minute). The line stays, gray.
- A withdrawn line, a changed goalie report or a pull that has passed 24 hours
  shows on the next fetch, not live: page data is reused for 5 minutes and an idle
  page does not poll. The board is cached for 5 minutes and may be served up to 30
  minutes old, so for a short time it can disagree with these two uncached pages.

## In scope

- The two response fields, using the fix's newest-pull rule unchanged
- The tag on both pages, their captions, and `docs/nhl-display.md`
- One caption on the props board, which shares the P(over) text

## Out of scope

- Any change to 27i's rule, 56d's check, projections, P(over), versions or frozen
  rows. No check rerun and no holdout read.
- The NHL slate, Today, the props board's layout, and other sports' pages
- Hiding withdrawn lines, or a "Validated only" filter
- Caching either endpoint

## Prerequisite

`fix/stale-nhl-validated-picks` adds `get_newest_prop_pull`, `MAX_PULL_AGE` and
the `newest_pull` argument on `game_picks`. **Merge it first and rebase.** On
2026-12-25 it was uncommitted and its 24-hour limit was still listed for approval.
Before Step 1, compare the merged code with this spec: a different age limit needs
no change here, but a different signal or signature does.

## Build loop

Build one step at a time. Show the diff and the done-when evidence, then wait for
approval. After each step the user may choose a checkpoint commit in `/implement`;
none is automatic. `/complete` makes the feature commit.

## Build steps

- [x] **Step 1 - Serve the picks.** Write the tests first.
  - Call `load_adopted`, `get_newest_prop_pull` and `game_picks` as the board does.
    Do not change `game_picks` or its rule.
  - Add `line_id` to `get_line_only_lines` and `get_player_lines` (the ladder's
    tie-break needs it; it is not served).
  - Follow the read order in Design on both paths.
  - On the player path, pass only rows belonging to the selected game.

  *Done when* pytest covers:
  - one set of lines gives the same picks from the board, game and player builders
  - a best rung withdrawn: no pick, and no weaker rung promoted
  - all of a player's lines missing from the newest pull: no pick on the player page
  - no stored pull, or one 24 hours old: 200 with no picks on both pages
  - a rung reissued under a new ID: only the ID on offer carries the pick
  - no pick for start equal to `now`, start missing, postponed, or playoffs
  - no check read once a game has started or when its start is missing
  - a missing or untrusted check: 200 with no picks
  - the read order on each path, and both fields are camelCase

- [x] **Step 2 - Game page.** Widen the board's pick join to accept a game's
  lines, picks and start time, and reuse `nhlRowValues`. Draw the validated chip
  in `Other lines` and its phone copy; leave the other rungs as text. Use `useNow`.
  Share the lead and caption text with the board.

  *Done when* Vitest covers the join, start-time drop, a response without the
  field, filtered-out picks and both captions, and the page shows green on the
  adopted rungs only at 1440px and 390px.

  *Evidence (2026-12-26, local API and web on live data):* all 33 picks matched on
  the board, game and player endpoints. PIT @ CAR showed its 5 picks and no other
  green at 1440px and 390px, with no sideways page scroll. Points, a response
  without the field, and a clock past puck drop showed none.

- [x] **Step 3 - Player page.** Add an optional validated state to
  `PlayerLinesRow`, so NBA, NFL and tennis tables render as before. Show the tag,
  the pick's own probability to one decimal, and its margin. Drop it at puck drop.
  Correct the "Never a pick" comment on `NhlPlayerMarketSection`.

  *Done when* Vitest covers the row values for over, under, no pick, after puck
  drop and a missing field, and a Today card opens a page where the same line has
  the same probability and margin, in green.

  *Evidence (2026-12-26, local API and web on live data):* Ben Kindel's Today card
  opened his goblin 0.5 at 88.6% and +12.8 pts, the one green row of six. Points, a
  clock past puck drop and a response without the field showed none. At 390px the
  page does not scroll sideways. The tag sits under the type, not beside it, so the
  table keeps its width on desktop.

- [x] **Step 4 - Docs and Verify.** Update `docs/nhl-display.md` (the claim that
  game and player pages are all gray, the endpoint table, request cost) and the
  local interview guide if present. Run `/invariants-review` and the full Verify
  command.

  *Done when* Verify passes and the browser evidence is recorded here.

  *Evidence (2026-12-26):* every Verify check passed on this branch, with the API
  suite split into three parallel parts, and `/invariants-review` had no findings.
  The Postgres tests were skipped locally.

## Files / areas

- **API:** `services/nhl/{line_only_props,player_props}.py`, `repositories/nhl.py`
  (one column on two reads), `schemas/nhl.py`. `prop_adoption.py` already imports
  `line_team` from `line_only_props.py`, so move that helper or keep the new call
  out of the module cycle. `core/nhl_prop_adoption.py` should not change.
- **Web:** `types/nhl.ts`, `utils/{nhlPropBoard,nhlBoardRows,nhlProjection,nhlPlayer}.ts`,
  `components/nhl/{NhlGameProps,NhlPlayerPropTabs,NhlPlayerMarketSection}.tsx`,
  `components/shared/PlayerLinesTable.tsx`, `pages/nhl-game.css`,
  `components/shared/player-panel.css`
- **Tests:** `test_nhl_prop_adoption_service.py`, `test_nhl_display_services.py`,
  `test_nhl_player_props.py`, `test_nhl_display_repository.py`, and the web
  utilities' `.test.ts` files. No new query is added.

## Data / contracts

Both fields use 56e's existing `NhlAdoptedPickSchema` unchanged:

```json
{ "providerPropId": "18486572", "side": "over", "probability": 0.8857, "breakEven": 0.7576, "margin": 0.1281 }
```

- Additive only. An older API sends no field and the page stays gray, so the API
  and web can deploy in either order.
- 404 and 422 behavior is unchanged. A missing check never fails either page.
- No migration, workflow, version or environment change.

## Testing

Components are checked in the browser, per `coding-standards.md`. At **1440px and
390px**, on a date with picks still to start:

| Check | Expect |
|---|---|
| Today card, then its player page | Same line tagged, same P(over) and margin |
| That player's game page, Shots on Goal | Every pick the board shows for that game is tagged, and no other line |
| Points on both pages | No green, today's captions |
| A player with several rungs | One green row; other goblin rungs gray |
| A game already started, and a past date | No green, no lead, lines still listed |
| 390px | Tag, probability and margin readable without the page scrolling sideways; the lines table may scroll in its own box |
| One NBA, NFL and tennis player page | Lines table unchanged |
| Response with the field removed | Both pages gray, no error |

**Baseline:** GitHub's Verify run passed on this checkout's commit, `c7cf306c`
(run `51899092174`). It was not rerun locally.

## Notes for the AI

- Green comes only from `adoptedPicks` or `adoptedPick`, never a margin worked out
  in the web.
- Never show the slice's hit rate as a line's chance.
- Do not match a player's pick to a row by type and line: a reissued rung can be
  listed twice, and only the one on offer is the pick.
- No plan codes in user-facing text, and no em dashes.

## Decisions (approved 2026-12-25)

1. **The game page keeps player-name order.** A game has at most a handful of
   picks and the page is a lookup. The board still leads with picks by margin.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":13057,"specSha256":"66a1d5ffe8cb1ff613f253ed9509480fc9e144747e8c7b8f85cb883a40f7b8a8","branch":"refs/heads/feature/nhl-validated-tag-on-game-and-player-pages","head":"c612b37476aa56529c8eaa00797374a44ecedd69","baseRef":"refs/heads/master","baseCommit":"dac4d00131ea0484a4477d1dd46aadca6e3c16b3","sourceTree":"f0576b84a560669c346d6e0c73f15a9f4f38043e","landing":"local-merge","absentOptional":[]} -->

## Try it now

With the API and web dev servers running (Commands in `AGENTS.md`), on a day with
regular-season NHL games still to start:

1. Open `http://localhost:3001/#/` and click an NHL card under Validated picks.
   **Expect** the player page, with the same line tagged Validated and the same
   P(over) and margin in green. Every other row is gray.
2. Follow the game link at the top of that page, then open Player props and Shots
   on goal. **Expect** a green chip in Other lines for each pick the props board
   shows for that game, and no other green.
3. Choose Points on either page. **Expect** no green.

- **Wrong:** green on a projection, gap, standard or demon line, or a tag still
  showing more than a minute after puck drop.
- With no NHL game left to start, no picks is the correct result.
