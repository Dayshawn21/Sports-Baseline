# Fix: Keep the home card's reserved Next space when a slate has nothing next

**Type:** Fix
**Branch:** `fix/home-card-no-next` (worktree `.claude/worktrees/silly-noether-01b517`, cut from `master` at `43d1c7b6`)
**Status:** complete (2026-11-29)

## The problem

Production Lighthouse mobile after `60487c18` and `d71d1100` (2026-11-29,
recorded in `blueprint/history/fixes/home-cards-cls.md`): median CLS 0.051, down
from about 0.12. In 6 of 8 runs the only shift was the NHL card (0.049).
Every NHL game was in progress, so the loaded card read "2 in progress" with no
upcoming game and no Next block. It shrank from the reserved 174 px (a loading
card's empty two-line block) to 122 px, and the tennis card below moved up 52 px.

`HomeSportCard` renders `.home-card__next` only when `card.next` is set, plus an
empty one while loading. Every other card with nothing next drops it:
- "N in progress" (`normal`)
- "No upcoming games" and no games today (`quiet`)
- "Could not load" (`error`)

## The fix

- `HomeSportCard` renders the empty, `aria-hidden` block whenever `card.next` is
  empty, not only while loading, so a card keeps its two-line Next space in
  every state.
- `.home-card__next:empty` hides its top border, so a card with nothing next
  shows blank space, not a divider over nothing. The border stays in the box,
  so the height is unchanged.

**Visible trade-off:** cards with nothing next are 52 px taller on mobile than
before (blank space below the count). On desktop, rows already stretch to the
tallest card.

**Must not change:** the text any card shows; cards with a Next line; the status
line; the gaps panel and records; `web/src/main.tsx`.

## Build steps

- [x] **Step 1 - Reserved block in every state.** Done 2026-11-29: local
  production preview, NHL slate rewritten to all games in progress and served
  400 ms late. At 412 px every card is 174 px while loading and 175 px loaded
  (NBA and NHL "in progress", no Next line), and the empty blocks have a
  transparent top border. Specced: `HomeSportCard.tsx` and
  `home.css`. *Done when:* in a local production preview at 412 px, with the
  NHL slate response changed so no game is upcoming (Playwright `page.route`),
  the NHL card is 174 px while loading and after it loads, shows no divider, and
  no layout shift fires as it loads; cards with a Next line are unchanged.

- [x] **Step 2 - Status line placeholder uses the current time.** Done
  2026-11-29: `home.test.ts` 36 passed. Same preview, CLS with both steps:
  412 px 0.0038 / 0.0038 / 0.0032 with NHL faked and 0.0051 without, 360 px
  0.0046, 1350 px 0.049 (gaps panel, owned by `d71d1100`). No page-head shift
  above 0.0001; the rest is cards growing 1 px as the fonts load. Verify
  passed: web 1911 tests and build, API 6684 (with CI's dummy `DATABASE_URL`).
  Specced: Found while
  measuring Step 1: on 2026-11-29 at 412 px the real line (`Sun Nov 29 · 8:13 PM
  CT · slates refreshed 8:13 PM`) fit on one line, but the fixed `12:00 PM`
  placeholder from `60487c18` wrapped to two, so the head shrank 20 px when the
  slates loaded (0.018). `todayStatus` now holds the current time as the hidden
  placeholder, which a fresh load matches to the minute. *Done when:*
  `home.test.ts` passes and no shift from the page head fires at 412 px.

## Verify

- Verify: `npm --prefix web run verify && cd api && python -m pytest` (API venv
  active, or `DATABASE_URL=postgresql://localhost/ci` in a worktree with no `.env`).
- After deploy: production Lighthouse mobile runs at a time when a sport has
  games in progress and nothing next; CLS from the cards should be about 0.
