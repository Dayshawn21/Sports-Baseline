# Fix: First-visit polish

**Type:** Fix
**Status:** implemented, awaiting review
**Branch:** `fix/first-visit-polish`

## The problem

An outside review of the live site listed first-visit, copy and layout
problems. Checked on the live site on 2026-12-25:

| Report | Finding |
|---|---|
| NBA game page headers collide | Confirmed: `Model P(over)` needs 121px in a 92px column |
| Home `Gap` values wrap | Confirmed at 1000px wide, not at 1440px |
| Search hint is cut off | Confirmed: 169px of text in 140px |
| Prop gaps strip has no scroll cue | Confirmed; the market chips already fade |
| Underline floats between wrapped sport tabs | Confirmed at 390px |
| Internal codes on Model record pages | Confirmed: `20g4`, `56d`, `27i's rule` |
| Sections do not say which sport they open | Confirmed |
| Soccer looks like it is missing pages | Confirmed: it only has a match list |
| Stray `· .` in the record cards | Not reproduced: the text ends `1 accruing.` |
| Watchlist has no literal `+` | Not reproduced: the button is a `+`, but only Props pages have it |

## The fix

- Plain wording for the empty Validated picks box, saying what Lineform does.
  No subtitle under Today: page heads stay title plus status line.
- Plain headings on the NBA and NHL Model record pages; standard errors spelled
  out. Model versions stay, since they identify what was graded.
- Sidebar: Props, Games and Model record name their sport; a sport with
  neither Props nor Model reads "Matches only".
- Search hints short enough for the sidebar field.
- CSS: the column width, no wrapping in Gap, a fade on the gaps strip, and a
  filled pill for the current sport tab on phones.

Must not break: gray and green signal rules, the nav registry, and every sport
tab staying visible on a phone.

## Build steps

- [x] 1. Copy, navigation labels and layout fixes, with tests for the nav and
  search hints. Done when each confirmed row above no longer reproduces.

## Out of scope

- Ask Lineform's "can't reach its model" error: needs the Render logs.
- Showing NHL's adopted goblin overs, collapsing long prop pages, and a
  data-age indicator: each needs its own spec.

## Verify

The `Verify` command, then `/`, `/nba/props`, an NBA game and `/nba/model` at
1440px, 1000px and 390px.
