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

## Findings

### slate-clock/F-79 [P2] closed - Sport slate clock states stop advancing while the page stays open

**File:** web/src/pages/NbaSlatePage.tsx:37; web/src/pages/NhlSlatePage.tsx:35; web/src/pages/NflIntelligencePage.tsx:70
**Found:** 2026-11-29 by /audit (scope: full, partial coverage; lenses: quality, security, performance, tests)
**Why it matters:** These pages capture `new Date()` inside memoized derivations whose dependencies are server data, with no clock tick. The slate queries have no refetch interval and window-focus refresh is disabled in `main.tsx:16`. Leaving a page open across tipoff or kickoff keeps upcoming states, remaining counts, gap links and odds-age checks at their earlier values until data changes or the page remounts. A five-minute `staleTime` does not itself schedule a refetch. NFL's digest is also memoized only by `games`, so an unrelated render cannot expire its started-game rows.
**Suggested fix:** Use a shared minute clock as a dependency of time-sensitive slate derivations, including digest eligibility, remaining counts and stale-odds checks. Verify a page left open across a fixed game start; keep server refresh policy separate from the local clock.
**Resolution:** Fixed on `fix/slate-clock` (2026-11-29): a shared `hooks/useNow` minute clock feeds the NBA, NHL and NFL slate memos (row states, remaining line, stale-odds checks); the NFL digest is keyed on `startedCount` so it rebuilds only at kickoff. Seen live across the 7:30 PM CT NBA tip: LAC @ GS turned Tipped off and the remaining line moved to next 8:00 PM with no new slate request. Closed by /audit re-review (2026-11-29, scope: commits 9089f261 + de801eac, all lenses): every time-sensitive slate memo now keys on `now`; hooks run before the early returns; the NFL digest key `startedCount` (start <= now) matches `isUpcomingGame` (kickoff > now), and an unknown kickoff is excluded from both; re-registering the command scope each minute keeps the query (same period). No new defect.

### slate-clock/F-80 [P2] closed - Home NBA gaps survive tipoff despite the home clock advancing

**File:** web/src/hooks/useHomeData.ts:83; web/src/utils/homeSources.ts:236
**Found:** 2026-11-29 by /audit (scope: full, partial coverage; lenses: quality, security, performance, tests)
**Why it matters:** Home recomputes its NBA source every minute, but passes the cached gap items through `nbaSlateDigest` without checking their `startUtc`. `nbaSource` uses `now` for the schedule but filters gaps only for zero values. Thus a row loaded before tip remains in Largest gaps after tip, even while the same card removes the game from its upcoming schedule. The gaps query has no periodic refetch. A local Vite SSR reproduction confirmed the same nonzero digest row remains at both an earlier and much later `now`.
**Suggested fix:** Filter the raw NBA gap items by `startUtc > now` before converting them to display strings. Add a fixed-time regression case that advances the home clock across tipoff without changing the response.
**Resolution:** Fixed on `fix/slate-clock` (2026-11-29): `openNbaGaps(items, now)` drops tipped games' gaps before `nbaSlateDigest` on home and the NBA slate strip, with a fixed-`NOW` test. Seen live: the home panel's 7:30 PM NBA rows left after tip while the 8:00 PM rows stayed, with no refetch. Closed by /audit re-review (2026-11-29): `openNbaGaps` drops a gap at or after tip on home and the NBA strip, consistent with the schedule's own `start > now` rule; tested at the boundary. No new defect.
