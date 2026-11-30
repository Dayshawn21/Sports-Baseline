# Feature: Watchlist (approved spec, built)

**From build-plan:** not yet in the plan; proposed by the Lineform redesign (`docs/design/lineform.html`)
**Status:** approved by the owner on 2026-11-29; built on `claude/lineform-web-redesign-bacea3`.
**Branch:** none yet

## Goal

Let a visitor keep a short list of prop lines they want to follow during a slate, without an
account, so they can come back to them from any page. It tracks lines only: bets are placed
and tracked elsewhere (PrizePicks, sportsbooks, Pikkit), and Lineform never places one.

## Design

1. **Storage: this browser only.** Visitors are anonymous and the demo is read-only, so the list
   lives in `localStorage` under `lineform.watchlist.v1`. No API, table or cookie. It does not
   follow the visitor to another device or browser, and the panel says so. Clearing site data
   clears it. A schema version in the key lets a later shape migrate or drop old entries.
2. **What an entry is.** One exact line: sport, market, player id and name, line, payout type
   (standard, goblin or demon; tennis also records its source), game or match id, start time,
   and when it was added. The same line added twice is one entry. A player's other lines in
   the same market are separate entries.
3. **Adding and removing.**
   - A `+` button on each prop row adds the row's standard line; each goblin or demon chip
     gets its own small `+`. A tennis row adds that row's line.
   - The button shows its state (`aria-pressed`, "Added"), and pressing it again removes the line.
   - The panel lists entries by start time, each with a remove button, plus "Clear all", which
     asks first.
   - The list caps at 50 entries. At the cap, `+` explains why it is off instead of
     silently dropping the oldest.
4. **When the line moves.** The entry keeps the line it was added at. When the current board
   data has the same player, market and payout type, the entry shows both ("added 9.0, now
   9.5"). It never re-points itself to the new line. If the line is no longer posted, it says
   "No longer posted".
5. **After the game starts or is graded.**
   - Once the start time passes, the entry reads "Started".
   - When a graded result is in data the page already loads, it shows the stat and over/under
     against the added line in gray. No new API call is made just for this.
   - Entries are dropped on load 3 days after their start time, so the list does not fill
     with old slates.
6. **Signal color.** Entries are gray, with no exception. A saved line carries no
   VALIDATED tag, even if it was a validated pick when added: the entry does not store
   the adopted side and the line can move, so a green tag could read as a current pick
   (owner decision, 2026-11-29, after the invariants review). Saves made earlier lose
   the flag on load. Saving a line is never shown as a pick.
7. **Where it lives.**
   - A `/watchlist` page lists every entry, grouped by sport.
   - On desktop it is a sidebar item.
   - On a wide props board, a side panel shows the entries for that sport (the design's
     right-hand card).
   - On phones the tab bar keeps five slots: Today, Props, Games, Watchlist, Ask. Watchlist
     takes Model's slot, as in the design, and Model record moves into the More menu.
8. **Empty states.**
   - Page and panel: "No props saved yet. Tap + on any prop row to follow it here. Saved
     in this browser only."
   - A sport panel with entries only in other sports: "Nothing saved for NBA. See all saved
     props."
   - Storage unavailable (private mode, blocked): "Saving is off in this browser", and every
     `+` hides.

## In scope

- A pure store: add, remove, dedupe, cap, expiry and the line-move comparison.
- A `useWatchlist` hook over `localStorage` that stays in sync across tabs (the `storage` event).
- `+` controls on the shared prop row, the side panel, the `/watchlist` page, and the nav entry.

## Out of scope

- Accounts, server storage and syncing across devices.
- Notifications, alerts or line-move pushes.
- Bet placement, stakes, bankroll or profit tracking.
- Sharing a list.

## Build steps (once approved)

- [x] **Step 1 - Store (pure, test-first).** `web/src/utils/watchlist.ts`: entry type, add,
  remove, dedupe key, cap, expiry, line-move status. Tests with a fixed `now`.
- [x] **Step 2 - Hook.** `useWatchlist` over `localStorage`, tolerant of missing or bad JSON
  and of storage that throws.
- [x] **Step 3 - Row controls.** `+` on `PropRowList` rows and on the goblin/demon chips.
- [x] **Step 4 - Panel and page.** The side panel, `/watchlist`, the nav entry, and empty states.
- [x] **Step 5 - Verify.** The Verify command, plus a browser check at 1280px and 390px.

## Testing

Store logic and the line-move comparison get unit tests (`watchlist.test.ts`). Components are
checked in the browser, per the coding standards.
