# Fix: Shorten long prop pages

**Type:** Fix
**Status:** verified
**Branch:** `fix/shorten-prop-pages`

## The problem

Prop pages run to dozens of phone screens. Measured on the live site on
2026-12-25 (NBA for that date, NFL week 16, NHL for 2026-12-26):

| Page | Rows | 390px wide | 1440px wide | Controls at 390px |
|---|---|---|---|---|
| NBA board, Points | 79 | 25,249px | 10,112px | 827 |
| NFL board, Receiving yards | 145 | 25,631px | 10,302px | 480 |
| NHL board, Shots on goal | 160 | 34,571px | 17,059px | 1,021 |
| NHL board, Goals | 349 | **60,569px** | 36,943px | 1,134 |
| NBA game, PHI @ LAL | 152 in 10 tables | 25,311px | 13,292px | 311 |
| NHL game, TBL @ FLA | 160 in 10 tables | 18,250px | 11,738px | 176 |
| NFL game, BUF @ DEN | 72 in 9 tables | 14,418px | 6,788px | 227 |

- **Boards** already show one market, so length is the row count times the row
  height. An NBA row is about 300px on a phone, 108px of it alternate lines.
- **Game pages** stack every market.
- **NHL is worse than NBA**, and NFL is as long on a phone.
- **Tennis could not be judged:** 14 lines were posted on the day (off-season).
  Its match page already has a Market select and only two players.
- **Soccer** has no props.

## The fix

One approach per page type:

| Page type | Approach | Applies to |
|---|---|---|
| Prop board | First 20 rows, then "Show 20 more" and "Show all N" | NBA, NFL, NHL |
| Game page | Market chips, one market at a time, plus an "All" chip | NBA, NFL, NHL |

### Why these

| Option | Game page | Board |
|---|---|---|
| Market chips | **Chosen.** Largest NBA market: 4,003px. Same control as the boards, and `?market=` already means this on boards and player pages | Already there; does not shorten one market |
| Collapsible sections | Also short, but adds a second way to pick a market, puts up to 10 headers before the last one, and needs a list of open sections in the URL for Back | Nothing to collapse |
| "Show more" rows | 10 tables would each need a button | **Chosen.** Keeps order and row design |
| Collapsing alternate lines | Already a chip on NBA | Not enough alone (an NBA row without alternates is 155px, so 79 rows are still over 12,000px) and hides the save buttons |

Why 20 rows: an NBA board at 390px measures 5,392px with 15 rows, 6,914px with
20 and 8,478px with 25.

### Height targets

Page height on first load with no filters, on a day at least as busy as the one
measured. "Simulated" hid the extra rows or tables on the live page; targets
leave room for the new controls.

| Page | 390px: simulated | 390px: target | 1440px: simulated | 1440px: target |
|---|---|---|---|---|
| NBA board, Points | 6,914px | 7,500px or less | 3,026px | 3,400px or less |
| NFL board, Receiving yards | 4,314px | 5,000px or less | 1,971px | 2,400px or less |
| NHL board, any market | 5,096px | 5,700px or less | 2,615px | 3,000px or less |
| NBA game, largest market | 4,003px | 4,500px or less | 2,224px | 2,600px or less |
| NFL game, largest market | 4,520px | 5,000px or less | 2,395px | 2,800px or less |
| NHL game, largest market | 5,091px | 5,600px or less | 3,172px | 3,600px or less |

The NBA board also drops from 827 controls to 300 or fewer at 390px.

### Board rules

- The limit applies **after** filters, so the player picker, team and game
  filters still search every row. Chip counts stay the full counts.
- Under the main rows: "Showing 20 of 79", "Show 20 more" and "Show all 79".
  Nothing appears when 20 or fewer rows match.
- The count lives in the URL as `show=40` or `show=all`, written with `replace`.
  Anything but `all` or a multiple of 20 means 20. This is what lets Back restore the page.
- Changing market, date or week drops `show`. Changing a filter keeps it.
- Only the main rows are limited. Blocks the user opens themselves (NBA
  line-only players, NFL alternate and thin-sample lines) render in full below
  the controls, as today. NFL's line-only markets (29 rows at most on the day)
  are not limited.
- After "Show more", focus moves to the first new row's player link without
  scrolling, and a status message announces the new count.
- `useRowBatches` stays, so NBA's "Show all" still renders in steps.

This replaces the "no show more button, every row in the DOM" rule from
`blueprint/history/fixes/nba-board-long-task.md`. Cost: the browser's
find-in-page only sees shown rows until "Show all".

### Game page rules

- Reuse `MarketChips`, under the filters. Order is today's section order, with
  "All" first and filtered row counts on each chip.
- With no `market` in the URL: the first market with rows, or **All when a player
  filter is set**. One player across every market is short (3,702px for 10
  markets) and is why people filter by player.
- `market=all` gives today's full page. A filter that empties the chosen market
  shows the first one with rows, as `visibleMarket` does on boards.
- Choosing a chip uses `replace`, so Back still leaves the page in one step.
- NBA's modelled and "Other lines" markets share one chip row. Each keeps its own
  heading, note, loading and error text; a failed request always shows its error.
- NFL's "Other markets" section stays as it is: collapsed, below the chosen market.

### Must not break

| Behavior | How it is kept |
|---|---|
| Row order | Slice the existing arrays; never sort |
| Filters | Applied before the limit; existing URL keys unchanged |
| Slate search jumps | Paths unchanged; a jump opens the game page on its default market |
| Links to a row | NFL's `data-open-key` restore needs the row rendered, so `show` and `market` are read before the first render |
| Slate gap boxes and the player page's game link | Add `?market=` so they open the market they came from, not the first one |
| Back position | Exact today on all 7 pages tested (NBA board row 61 returned to 18,707px); must stay within 5px |
| Watchlist, digests, records | Built from the full data, not from shown rows |
| Gray and green rules | No color, model or copy change to rows |

## Build steps

- [x] **1. Row limit on the NBA board.** Write failing tests first for a pure
  helper that parses `show`, returns the shown count and gives the next value.
  Add the controls beside `PropRows.tsx` and use them in
  `NbaPropBoardMarket.tsx`. Done when: the NBA board meets its height and control
  targets, and Back from row 35 after "Show 20 more" returns to within 5px.
- [x] **2. NFL and NHL boards.** Use the same helper and controls. Add `show` to
  `NflBoardView`, since `boardViewSearch` rebuilds the URL and would drop it.
  Done when: both boards meet their targets, and Back on NFL still focuses the
  opened row, including one past row 20.
- [x] **3. Market chips on the NBA game page.** Write failing tests first for a
  pure helper that picks the market (default, player filter, `all`, emptied,
  unknown value). Use it in `NbaGameProps.tsx`, `NbaProps.tsx` and
  `NbaLineOnlyProps.tsx`. Done when: the page meets its targets, `market=all`
  lists the same rows in the same order as today, and Back restores the market
  and position.
- [x] **4. NFL and NHL game pages.** Same helper. Add `market` to `NflGameView`,
  since `gameViewSearch` rebuilds the URL. Done when: both pages meet their
  targets, and position, alternate-line, team and player controls keep the
  chosen market.
- [x] **5. Links that name a market.** Add `?market=` to the NBA and NFL slate
  gap boxes and to the game link on the NBA, NFL and NHL player pages. Done when:
  a Blocks gap box opens the game on Blocks, and a player opened from Blocks
  links back to Blocks.

## Files

- New: one pure helper each for the row limit and the game market, in
  `web/src/utils/` with tests; one controls component in `web/src/components/props/`.
- Boards: `NbaPropBoardPage`, `NbaPropBoardMarket`, `NflPropBoardPage`,
  `NflPropTable`, `NhlPropBoardPage`, `NhlPropBoardMarket`, `nflViewParams`.
- Game pages: `NbaGameProps`, `NbaProps`, `NbaLineOnlyProps`, `NflGameProps`,
  `NhlGameProps`.
- Links: `NbaSlateDigest`, `NflSlateDigest`, and the three player pages.

No API, schema or data change. `fix/first-visit-polish` edits
`nba-prop-table.css`, which this fix does not need; merge that branch first.

## Out of scope

- **Tennis board.** Re-measure when the tour resumes. If any market passes
  7,500px at 390px, use the board approach in its own fix: its market is not in
  the URL and its player pages link back by path, so it needs more than the
  shared controls.
- Shorter rows, collapsed alternate lines, virtualized lists, and any change to
  the Matchup tab or player pages beyond the link in step 5.
- Sending a player name with NBA search results. They open the game page today.

## Verify

1. The `Verify` command in `AGENTS.md`.
2. At 390x844 and 1440x900, record `document.documentElement.scrollHeight` for
   each page in the targets table, using a date with at least 5 NBA games.
3. On each page: compare row order with production under "Show all" or "All"; set
   player, team and game filters; jump from slate search; open a row and go Back.
4. By keyboard: reach the controls, show more, and confirm where focus lands.
5. Reload with `show=abc` and `market=nope`: both fall back with no error.

## Decisions for review

The spec is buildable as written. These are the choices worth a look:

1. **20 rows at a time.** 15 would cut the NBA board to about 5,400px on a phone,
   at the cost of more clicks.
2. **Game pages open on the first market**, not "All". Opening on "All" would
   leave the default page as long as it is now.

## Results (2026-12-25)

Production build served locally against the live API. Every target is met.

| Page | 390px | 1440px |
|---|---|---|
| NBA board, Points | 6,944px, 216 controls | 3,090px |
| NFL board, Receiving yards | 4,430px | 2,036px |
| NHL board, Shots on goal | 5,213px | 2,680px |
| NBA game, Points | 4,032px | 2,285px |
| NFL game, Fantasy points | 4,592px | 2,499px |
| NHL game, Goals | 5,149px | 3,262px |

- **Order and content:** row text under "Show all" and "All" hashes the same as
  production on all six pages (81, 145, 160, 152, 72 and 160 rows).
- **Back:** same scroll position on all six pages, including NBA row 35 and NHL
  row 301. NFL still focuses the opened row past row 20.
- **Focus** moves to row 21 after "Show 20 more" and "Show all", with no scroll.
- `show=abc` and `market=nope` fall back; no console errors.
- **One change beyond the spec:** NBA's game-page gap strip moved above the
  filters, as on the NFL page, so the chips sit right over their table.
- **Fixed in review:** on the NBA board, filtering right after "Show 20 more" could
  leave a pending focus that later jumped to an unrelated row. It is now dropped
  when the row total changes. Reproduced before the fix, gone after it.
- **Not checked:** a real phone and a screen reader.

## Landed

Squash-merged as `d36de85a` (pull request 92) on 2026-12-25, before this archive
was written, so the archive is its own commit. Verify passed on the pull request
and on `master`. On the live site at 390px, the NBA board measured 6,963px with
20 of 81 rows and the NBA game page 4,032px, with no console errors.

## Follow-ups

- Time "Show all" for NHL Goals (349 rows) on a real phone. Only the NBA board
  adds rows in batches; use `useRowBatches` on NHL and NFL if it feels slow.
- Re-measure the tennis board when the tour resumes (see Out of scope).

## Try it now

1. Open <https://sportapp-web-7v3r.onrender.com/#/nhl/props?date=2026-12-26&market=goals>.
2. **Expect:** 20 rows, then "Show 20 more" and "Show all".
3. Choose "Show 20 more", open a player near the end, then go Back.
4. **Expect:** 40 rows, at the same scroll position.
5. Open <https://sportapp-web-7v3r.onrender.com/#/nba/game/20896?market=blocks>.
6. **Expect:** only Blocks is listed, with its chip selected; "All" lists every market.

**Wrong:** Back returns to the top or to 20 rows, or a chip changes the row order.
