# Feature: Lineform cards redesign

**From build-plan:** feature 72 (added 2026-11-29, owner-approved; built chat-driven in five reviewed phases plus the Watchlist)
**Branch:** `claude/lineform-web-redesign-bacea3` (worktree `.claude/worktrees/fix-f52-f53-f55-7c074c`)
**Status:** complete; squash-merged to `master` on 2026-11-29 as `524436b9` and pushed the same day (the phase hashes below are the branch commits it replaced). The Render deploy has not been checked

This spec lives here rather than in `blueprint/context/current-feature.md`, which
holds the tennis ELO v4 fix (Step 5 waits for the owner). Each phase was
approved in chat before the next started.

## Goal

Restyle the web app (`web/`) to the "Option A: Cards" design in
`docs/design/lineform.html` without changing what any number means: the same
routes, data and model outputs, shown on dark navy cards with a sidebar on
desktop and a bottom tab bar on phones.

## Rules that must not break

- Green (`#2BD67B`) only on validated picks: a tennis line whose slice passed
  its pre-registered check (48g adoption). Everything else is gray reference.
- Amber (`#FFB547`) only on injury status.
- "VALIDATED" replaces "LOCK" only as the label of an adopted pick, with the
  note "passed a pre-registered check". The LOCK / STRONG / LEAN tier values in
  data and types are unchanged, and the confidence-tier LOCK labels (tennis
  match picks, parlays, win-a-set rows, tennis model tiers) stay "LOCK" in
  gray by owner decision (2026-11-29), since they are not pre-registered checks.
- No text under 11px anywhere, including phone labels.
- Probability labels are accurate: "Model P(over)" for model outputs,
  "implied" only for probabilities derived from prices. Goblin and demon
  percentages are model P(over).
- The props board's main line is always the standard line; goblin and demon
  lines sit in a "Goblin / demon" row under the player. With no standard line,
  the row reads "none posted" and Gap and P(over) show a dash.
- No sideways scrolling on a props table.
- Times in CT.
- Display only: never a probability, edge, rank, sort or pick change.
- No invented data: every design placeholder is wired to real API data or
  shown as an honest empty state.
- Routes, deep links, sport switching that keeps the current view, the Ask
  Lineform drawer, the admin page and the read-only demo all keep working.

## What was built

| Phase | Built | Commit |
|---|---|---|
| 72a Theme | `:root` tokens (navy `#0A0D13`, cards `#131823`, raised, sunk, borders, text tiers, green, amber, goblin and demon tints), Space Grotesk and Inter self-hosted in `web/public/fonts` (Barlow Condensed and DM Sans removed), 20px card radius, white pill selection; `antdTheme.ts` mirrors the tokens; `antdTheme.test.ts` checks the seeds, palette, fonts and that no stylesheet or component sets text under 11px; a global floor keeps `<small>` at 11px or more | `2a6e2ab1` |
| 72b Layout | `AppSidebar` (sections, sports, more, slate search, Ask) at 901px and up; `BottomTabBar` under 900px with a phone header and More drawer; skip link; desktop breakpoints shifted by the 252px sidebar; tested `shellNav` sections and `shellCurrent` helpers | `2a6e2ab1` |
| 72c Props boards | Shared `PropRowList` and `MarketChips` on the NBA, NHL, NFL and tennis boards; tested row builders (`propRows`, `nbaBoardRows`, `nhlBoardRows`, `nflBoardRows`); card layout under 1100px; tennis one row per line, green only on adopted lines; injury tags amber | `2a6e2ab1` |
| 72d Today | Validated picks from adopted, upcoming tennis lines in board order (empty state when none), Up next across sports (at most three per sport), records in a side column; tested `homeToday` | `2a6e2ab1` |
| 72e Game, match, player | Matchup card hero, pill section tabs, chip market choice, sentence-case card titles, pill form-window switch, "Model P(over)" headers on the existing pages and data | `2a6e2ab1` |
| 72f Watchlist | The approved `docs/design/watchlist-spec.md`: tested store (`watchlist.ts`), `useWatchlist` over `localStorage`, `+` on rows and chips, a card on each props board, `/watchlist`, and Watchlist in the sidebar and phone tab bar (Model record moves to More) | `fda3084a` |

## Wired to real data, or an honest empty state

- Track record: each sport's published model record (the design's "Tennis
  spread picks · record" numbers were not used).
- Spread movement: the stored line-movement chart; with no stored prices it
  says so ("No spread or total prices stored for this game yet").
- The player game log and hit chart: the existing recent-form chart and game
  log from stored box scores.
- Validated picks: adopted tennis lines only; none were adopted on
  2026-11-29, so Today shows the empty state.

## Not built, by design

- The design's per-sport counts in the sidebar.
- The NHL board's Last 5 column (the board loads no recent games).
- Up next's market and model columns (model-vs-market values exist for only
  some games).
- The header search field (slate search lives in the sidebar).
- The player avatar badge and an "Add to watchlist" header button (rows and
  chips carry the `+`).
- Watchlist grading: no page with the list loads graded results, so a saved
  line reads "Started" after its start. The `/watchlist` page loads no board,
  so it shows no line moves; each props board's card does. NFL "Other markets"
  rows and partial-game lines are not saveable.

## Fixed along the way

- Tennis: green EV and OVER sides, red UNDER sides, a green win-a-set "LOCK"
  and amber trust flags became gray.
- NFL injury tags in red, orange and gold became amber.
- The NHL props table scrolled sideways at 390px (replaced by shared rows).
- The NHL player chart's dates rendered at 8.8px (a `<small>` default).
- The NBA board's "P(over) is not fitted" note lost its style after the board
  stopped importing `nba-prop-table.css`.

## Verify

- After the rebase and the tag fix (2026-11-29): `npm --prefix web run verify`
  passes (131 files, 1,985 tests, typecheck and build) and the API's 6,797
  tests pass (the API is unchanged by this branch).
- Browser audits at 1280px and 390px on Today, the four props boards, the
  slates, the game, match and player pages and `/watchlist`: page overflow 0,
  no text under 11px, and green only on the How-it-works legend swatch (no
  adopted pick was live).
- An invariants review of the whole branch after the rebase (2026-11-29) broke
  no invariant. Its one finding, a saved tennis line keeping a green VALIDATED
  tag after the line moved, was fixed: saved lines carry no tag, and older
  saves drop the flag on load. Two items outside the branch were noted for a
  separate fix: `.tennis-tier.is-lock` and `.is-strong` are still green on
  `master` (`tennis-slate.css`), and amber still marks the LEAN tier, the Total
  Games parlay badge and admin flags, so the `index.css` comment is stricter
  than the code.
- An invariants review of the props boards found five items: three were fixed
  (NBA line-only rows vanishing after a filter, NFL goblin and demon rows in
  "Not rateable" showing their own gap and side, and "P(over)" headers renamed
  "Model P(over)"); two were kept as intended (alt-chip percentages are model
  P(over), and NFL chips show without "show all").

## Merge

- Owner yes to merge (2026-11-29). Rebased onto `master` at `bd4498c9`
  (Ask retrieval 71 and fixes F-85 to F-92) first, then Verify passed.
- Item 72 ticked in `blueprint/build-plan.md`; the interview guide's home page
  passage now describes the redesign, the Watchlist and the gray saved lines.
- Pushed to `origin/master` on 2026-11-29 with the owner's yes; the Render deploy is not yet checked.
