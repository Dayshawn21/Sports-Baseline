# Feature: Tennis prop evidence drawer

**From build-plan:** feature 81
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/tennis-prop-evidence-drawer`

## Goal

Opening a PrizePicks tennis line shows where its projection comes from: the line and when it was
last seen, the projection and its sample, whether match length came from a book or the model, and
the inputs that projection used. Recent results stay, labeled as background.

This is the part of deliverable 4 (`docs/90-day-plan.md`) that does not depend on the aces or total
games choice. It works the same for every stat. Every line keeps its current color and order.

## In scope

- A pure module that lists the inputs each stat's projection uses, with their values.
- An `evidence` object on the existing reasons response.
- A short projection summary in the drawer, with the other model inputs and the recent results in
  two closed sections below it.
- A visible calculation time, and a message when the drawer's projection differs from the row's.
- Both places the drawer opens: the tennis prop board and the match page.

## Out of scope

- Confidence scores, recommended sides, betting grades or any new prediction logic.
- Choosing aces or total games, the stat-specific page work, and the five-tester check.
- Counting lines or coverage by stat. Do not run or read such a count before 2027-02-05.
- Any change to a projection, probability, rank, color, adoption rule, `props-v3`, `props-v4` or
  stored snapshot.
- Showing serve points from item 80. No projection uses them.
- The book's name and the time of its total. The query does not return them today.
- DraftKings, moneyline and win-a-set rows, which have no drawer.
- The raw "Projection inputs" tags on the player page (`TennisMarketPanel`). See Notes.

## Build loop

Build one step at a time. Show the diff and the check after each step, and wait for approval.
A checkpoint commit is the user's choice per step. `/complete` makes the feature commit.

## Build steps

- [x] **Step 1 - Evidence rules.** Add `app/core/tennis_prop_evidence.py` with `build_evidence`,
  following the table under Data / contracts. Write the tests first and show them failing. Make
  `_downstream_total_games` public, and have the hold-rate, opponent-adjustment and break-chance helpers
  also report which data they used, so the drawer and the projection share one set of rules. Change no
  math.
  *Done when:* the tests under Testing pass, and the existing projection tests pass with only the renamed import changed.
- [x] **Step 2 - Service and route.** Load the prop's inputs once, build the row with the board's own
  code, and pass the same inputs to `build_evidence`. Move the shared loader from `prop_sim` to
  `prop_enrichment`, so the hosted API does not load the simulation. Move the win-probability fallback
  out of `enrich_with` into a small function that also names its source, and use it in both places.
  Add the schema and return `evidence`, stamped with the same `now` used for the row.
  *Done when:* route tests cover a full line, no projection, 404 and 422; a test shows the row built
  this way equals the one from `enrich_props`; and the drawer makes no more queries than before.
- [x] **Step 3 - Drawer.** Add the types, a tested helper in `web/src/utils/tennisPropReasons.ts`, and
  the projection summary in `TennisPropReasons`. Pass the row's projection in from both tables. Rename
  the toggle, since the over and under lists now sit in a closed section.
  *Done when:* the web tests and build pass, and in the running app an ace, total games, first-set and
  fantasy score line, where stored, each show the right inputs on the board and the match page, by
  mouse and keyboard, at desktop width and 375px, with no horizontal scroll, green or red, or console
  error.
- [x] **Step 4 - Docs and Verify.** Note in section 4 of `docs/90-day-plan.md` that the stat-neutral
  part is built. Update the overview's reasons route and the local interview guide if their claims
  change.
  *Done when:* the full Verify command passes.

## Files / areas

| File | Change |
|---|---|
| `api/app/core/tennis_prop_evidence.py` | New, pure |
| `api/app/core/prop_projection.py` | Helpers report their source; one made public |
| `api/app/services/tennis/prop_enrichment.py` | Win-probability fallback moved into a function |
| `api/app/services/tennis/prop_reasons.py` | Loads inputs once, builds evidence |
| `api/app/routers/props.py`, `api/app/schemas/props.py` | `evidence` on the response |
| `api/tests/test_tennis_prop_evidence.py` | New |
| `api/tests/test_prop_reasons_route.py`, `api/tests/test_tennis_prop_reasons_service.py` | Updated |
| `web/src/types/tennis.ts` | Types |
| `web/src/utils/tennisPropReasons.ts` and its test | Display helper |
| `web/src/components/tennis/TennisPropReasons.tsx`, `tennis-prop-reasons.css` | The summary and closed sections |
| `web/src/components/tennis/TennisPropTable.tsx`, `TennisPropBoardMarket.tsx` | Pass the row's projection; toggle label |

## Data / contracts

`GET /tennis/props/prizepicks/{prop_id}/reasons` gains one field. Nothing else in the response
changes, and `reasons-v1` stays, because no reason rule or text changes. No migration.

```json
"evidence": {
  "source": "prizepicks",
  "lineSeenAt": "2027-01-10T14:05:00Z",
  "calculatedAt": "2027-01-10T14:15:00Z",
  "matchStarted": false,
  "projection": 7.9,
  "status": "ok",
  "matches": 23,
  "statsSurface": "Hard",
  "statsComputedAt": "2027-01-10T09:00:00Z",
  "lengthSource": "book",
  "matchLength": 23.5,
  "formula": "11.2% x 68 x 1.04 x 1.00 = about 7.9",
  "inputs": [{ "key": "ace_rate", "label": "Ace rate", "text": "...", "group": "summary" }],
  "notes": [{ "key": "no_book_total", "text": "..." }]
}
```

- `lineSeenAt` is the row's `fetched_at`. A later pull of the same line on the same day updates it, so
  the label is "Last seen", never "Posted" or "Opened".
- `calculatedAt` is when the API worked out this response. It says nothing about what was known before
  the match.
- `projection`, `status`, `matches` and `statsComputedAt` are copied from the enriched row, so the
  drawer and that row cannot disagree. The board loads separately and can be older; see Display.
  `projection` is null unless `status` is `ok`.
- `statsSurface` is the surface of the rolling row used, or null when it covers all surfaces. A
  surface row is used only with 10 or more matches. The window is the last 52 weeks.
- `matchStarted` is true when the match is live or completed, or the earliest start either source gives
  has passed by `calculatedAt`.
- `lengthSource` is `book`, `model`, or null when this stat does not use match length.
- `matchLength` is the number of games the stat used, or null with `lengthSource`.
- `formula` exists only where the projection is a plain product: aces, double faults and break points
  won. Its numbers are rounded, so it says "about". It is null for every other stat.
- `group` is `summary` or `detail`. The summary holds at most four inputs per stat.
- `inputs` is empty when there is no projection. Text is built in core, as the reasons are.

**Inputs by stat**, read from `compute_stat_avg` and the book-total step in `_enrich`:

| Stat | Inputs listed |
|---|---|
| Aces, double faults | player's rate per serve point, expected serve points, match length, both hold rates, opponent adjustment, court factor, win chance |
| Break points won | conversion rate, expected chances, match length, win chance; hold rates only where the length or the chances fall back to them |
| Total games | match length, win chance; both hold rates only when the length is the model's |
| Games won | match length, both hold rates, win chance |
| First-set games, first-set games won | both hold rates |
| Total sets | win chance |
| Tie breaks | player's hold rate, win chance |
| Fantasy score | every input listed for aces, double faults and games won |

Rules for the values:

- **Match length, book:** show the book's line and the average it implies, which is what the
  projection uses. Say when the book's over and under prices were missing and treated as even.
- **Match length, model:** show the number the stat used. Total games uses the plain estimate. The
  other stats use it raised by the fixed 9% adjustment, and the text says so.
- **Opponent adjustment:** show the multiplier used and its source: aces or double faults allowed,
  return points won, or none. Say when a cap was reached. With none, show 1.00x and why: the opponent
  has no stats, or has stats but not the ones this adjustment needs.
- **Court factor:** list it only when the court is known. Otherwise add a note that none was applied.
- **Hold rate:** name where each one came from: serve results (first serves in, and points won on first
  and second serve), the player's hold percentage, or the 78% baseline. For WTA first-set stats,
  show the weaker server's hold after the fixed reduction the projection applies, and say so.
- **Win chance:** name its source: the Lineform forecast, the betting market, or unavailable. When it
  is unavailable, total sets, tie breaks and fantasy score use the player's 52-week win rate.
  The other stats use an even match, or the default spread when turning a book line into an average.
- **Notes**, at most one of each: a line that may be linked to the wrong match, first (added after the
  rules review, 2027-01-02); no book total for a stat that depends on length, or one
  too low for the projection to use (the projection rejects an implied average under 17 games, so the
  drawer then shows the model's inputs); unknown court; opponent
  stats missing; best of five on total sets, tie breaks or fantasy score, where the set count assumes
  best of three. A finished match is doubtful only when it started more than 12 hours from the line.

**Display**

- **Summary, always open:** the line and when it was last seen, the projection, the sample, the match
  length and its source, the summary inputs, the formula where there is one, and any notes.
- **Calculation time:** "Calculated 9:15 AM using the latest data available then." It is always visible. For a
  match that has started or a line from an earlier day, add "These may not be the numbers available
  before the match." Times are dated against the reader's clock, so a cached answer shows its day.
- **Changed projection:** when the drawer's projection and the row's differ at the one decimal shown,
  say "The board shows 7.6 and these details show 7.9, because they loaded at different times." Say
  the same when one of them is missing. Either can be older, so never call one newer. The row is not
  changed, and the drawer never decides which is better.
- **Additional model inputs:** a closed section with the detail inputs. Leave it out when empty.
- **Recent results and background:** a closed section with the chart, the two lists and the caveats.
  Caption: "Recent results and opponent averages. These figures are not fed into the projection
  directly."
- Both sections use the native `details` element, so they work by keyboard.
- The `projection` reason is hidden from the two lists when `evidence` is present, because the block
  above already shows it. The API still sends it.
- Times use the visitor's time zone through the shared formatters.
- Statuses read as plain text: "Player not linked", "Match not linked", "No rolling stats", "This
  market has no projection".
- The footer keeps "Reference, not a pick." An adopted row looks the same inside the drawer.

**States:** loading, error with retry and no recent results stay as they are. If `evidence` is missing,
the drawer shows what it shows today, so the web and API can deploy in either order.

## Testing

**Core**, fixed inputs, no database:

- Every supported stat lists exactly the keys in the table, with a book total and without one.
- The listed values rebuild `compute_stat_avg` for aces and double faults: rate x serve points x court
  factor x opponent adjustment. Total games equals the match length shown. Test book and model length,
  best of three and best of five.
- First-set stats, total sets and tie breaks have a null `lengthSource` even when a book total exists.
- Break points with and without stored chance rates, and the WTA first-set hold reduction.
- Each hold-rate source, and an opponent with stats but no usable adjustment metric.
- The summary never lists more than four inputs, and the formula appears only for its three stats.
- Each opponent-adjustment source, the cap, unknown court, baseline hold, missing win chance, and a
  book total with no prices.
- No projection gives empty inputs and keeps the status.

**Service and route:** the win-chance source for forecast, market and neither; the row matches
`enrich_props`; camelCase output; 404 and 422 unchanged.

**Web:** helper tests for book, model and no length, each missing-projection status, all-surface and
single-surface samples, a changed, equal and missing board projection, an old line, and a response without
`evidence`. Components are checked in the running app.

## Notes for the AI

- **Do not build this from `line.projection_inputs`.** It lists match length for stats that do not use
  it, and its break-point chances leave out the best-of-five format the projection uses. It is also
  stored in snapshots, so leave it unchanged. Reuse the projection's own functions instead.
- `core/` stays pure. Use named constants from `prop_projection`; do not copy their values.
- Numbers are calculated now from the latest stored data, so an old line opened by id shows today's
  inputs. The calculation time discloses this. Never say an input was known before the match.
- Stay gray: neutral text colors only, and no over or under advice in the Projection block.
- Opening single lines to check the display is fine. Do not tally them by stat.
- Run `/invariants-review` before `/complete`.
- Baseline: Verify passed in CI on `8d6f97af` (2027-01-02). It was not rerun locally for this spec.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":14030,"specSha256":"5941d1099d6d0fb7e96f0638408e1ce92fbfac579479557bd5ba28253c75b761","branch":"refs/heads/feature/tennis-prop-evidence-drawer","head":"9eee236264bf2bf2621ead0df76fb2623f2de6ca","baseRef":"refs/heads/master","baseCommit":"8d6f97af8941c780208714fe71e8d827263988b1","sourceTree":"a90712eb2311c13649c29407e036d50d9f28d174","landing":"pull-request","absentOptional":[]} -->

## Try it now

Run or do:

With the API and the web dev server running, open
`http://localhost:3001/#/tennis/props?market=aces` on a day with PrizePicks tennis lines and click
"Projection details" on a line that has a projection.

Expected:

The line and when it was last seen, the projection, sample and match length with its source, up to four
inputs, and a multiplication ending in "= about" a number that matches the projection. Below them is a
"Calculated" time, then "Recent results and background", closed.

This proves:

The drawer shows the inputs that line's aces projection used, apart from the background results.
