# Fix - Slate and home states follow the clock

**Type:** Fix
**Fixes:** F-79, F-80

### The problem

Time-sensitive slate states are computed only when server data changes. The
slate queries have no refetch interval, and window-focus refetch is off
(`main.tsx`), so a page left open across tipoff keeps its earlier answer.

- **F-79:** `NbaSlatePage.tsx:37`, `NhlSlatePage.tsx:35` and
  `NflIntelligencePage.tsx:70` call `new Date()` inside `useMemo` blocks keyed
  only on the data. Row states, the remaining-games line, stale-odds checks and
  the NFL digest (`slateDigest(buildNflPropBoard(games, 'all', new Date()))`,
  keyed on `games`) stay stuck at the time of the last fetch. `Date.now()` in the
  NBA `remaining` memo and the NHL `gameSlateLine` call has the same problem.
- **F-80:** home builds its NBA source every minute (`useHomeData.ts:83`), but
  `nbaSlateDigest` ignores the time and `nbaSource` filters gaps only for zero
  values. A gap row loaded before tipoff stays in Largest gaps after it, while
  the same card drops the game from its schedule. The NBA slate page's gap
  strip (`NbaSlatePage.tsx:47`) has the same problem.

### The fix

- Move the private `useNow` (and its 60 s `CLOCK_TICK_MS`) out of
  `useHomeData.ts` into `web/src/hooks/useNow.ts`. Home imports it, with no
  change in behavior.
- **F-80:** a pure `openNbaGaps(items, now)` in `utils/nbaSlate.ts` keeps the
  items whose `startUtc` is after `now`. Home and the NBA slate page filter
  through it before `nbaSlateDigest`.
- **F-79:** each slate page reads `const now = useNow()` and uses it, instead of
  `new Date()` or `Date.now()`, in its time-sensitive memos, with `now` added to
  their dependencies. NBA and NHL slates have about 15 games each, so
  rebuilding their rows once a minute is cheap.
- **NFL digest cost:** `buildNflPropBoard` walks the whole week's props, so
  don't rebuild it every minute. A pure `startedCount(startsMs, now)` (in
  `utils/slatePeriod.ts`, beside `startTimes`) counts the games already
  started. The digest memo is keyed on `[games, startedCount]` and is built
  with `new Date(now)`, so it rebuilds only when a game kicks off.

Must not break:

- Server refresh policy: no new refetch intervals. The clock is local only.
- Home's existing behavior and its memoized sections (a new `now` once a
  minute already re-renders home).
- Every derivation that reads data only, with no time involved, keeps its
  current memo key.

### Build steps

- [x] **Step 1 - shared clock and home gaps (F-80).** Extract
  `hooks/useNow.ts`, add `openNbaGaps`, and use it in `useHomeData` and on the
  NBA slate page's gap strip. Tests in `utils/nbaSlate.test.ts` with a fixed
  `NOW`: a gap that starts before or at `NOW` is dropped, a later one is kept,
  and the input order is preserved.
  **Done when:** those tests pass and `npm run build` typechecks.
- [x] **Step 2 - slate pages follow the clock (F-79).** Wire `useNow` into the
  NBA, NHL and NFL slate memos, and key the NFL digest on `startedCount`. Tests
  in `utils/slatePeriod.test.ts`: `startedCount` counts starts at or before
  `now` and ignores ones after it.
  **Done when:** those tests pass, `npm run build` is clean, and the browser
  check below shows a row changing state with no refetch.

### Verify

- `cd web && npm run test` and `npm run build`, then the full Verify command.
- Browser (dev server): open `/nba` (or `/nhl`), then in the console move the
  clock past the next tip with a fake `Date.now`. Within a minute, that row's
  state, the remaining-games line, and the gap strip should update with no
  network request for the slate.
- Not covered: a live open-page run across a real tipoff.
