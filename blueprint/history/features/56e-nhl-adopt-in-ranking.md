# Feature: NHL adopt in ranking

**From build-plan:** feature 56e
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/nhl-adopt-in-ranking`

## Goal

NHL goblin overs passed their pre-registered forward check, but the web app
still treats every NHL line as reference. Show the qualifying lines as validated
picks on `/nhl/props` and in Today's Validated picks, and correct the NHL text
that is now false. Every other NHL line and number stays gray.

## The verdict, confirmed

Read on 2026-12-25 from production `GET /nhl/model/ranking` (graded
2026-12-25 16:54 UTC, season 2026, `nhl-reference-v1`, `nhl-pover-v1`):

| Slice | Verdict | Picks | Weeks | Hit rate | Break-even |
|---|---|---|---|---|---|
| **goblin over** | **adopt** | 722 | 4 | 81.6% (589) | 75.8% |
| standard over | insufficient | 186 | 7 | 46.2% | 57.7% |
| standard under | reject | 207 | 4 | 53.1% | 57.7% |
| demon over | reject | 603 | 4 | 42.3% | 41.3% |

**The rule is 27i's, unchanged** (`app/core/prop_ranking_rule.py`, registered
2026-09-26; applied to NHL by 56d on 2026-11-05, before any frozen NHL line had
settled):

- A pick needs P(side) at least 3 points above the payout's break-even.
- A ladder counts once: one pick per player, game, market, payout and side, the
  rung with the largest margin.
- The sample is the shortest run of whole weeks with 200+ picks over 4+ weeks.
  Later weeks never change it.
- Adopt when hit rate minus 2 standard errors beats break-even. Here
  81.6% - 2 x 1.44% = 78.7%, against 75.8%.

The served projection and P(over) code did not change during the graded weeks
(git history of the modules since 56c4). No holdout was read for this spec.

**Limits to keep in mind** (none changes the verdict):

- **The break-even is a model, not a quote.** PrizePicks does not publish
  per-leg payouts; `prop_ev.py` assumes 1.32x for every goblin. A goblin that
  pays less has a higher break-even.
- **The verdict pools all markets.** On the 2026-12-26 board every goblin line
  with a P(over) is Shots on Goal, so in practice this is a shots signal.
- **Picks in one game are correlated**, so the real uncertainty is wider than
  the binomial standard error.

## Which lines qualify

A line is a validated pick only when **all** of these hold:

1. Its slice reads `adopt` in the stored check for that game's season, and the
   check's model version, P(over) version and rule constants equal the served
   ones. Today that is goblin over only.
2. Regular-season game (`REG` with a week), not yet started, not postponed.
   Playoff games were never graded.
3. A full-game line with a served P(over): Shots on Goal, Time on Ice, Goals
   Allowed or Faceoffs Won, and not a whole-number line.
4. Unrounded P(over) at least break-even plus 3 points: 78.76% for a goblin.
5. It is the best-margin rung of that player's goblin ladder in that market.
6. PrizePicks still offers it: the line is in its game's newest stored snapshot.
   Checked last, so a withdrawn best rung shows no pick; a weaker rung is never
   promoted, because the check would not have graded it.

The slice is read, never hardcoded. If standard over adopts later, its lines
qualify with no code change.

**Expected volume:** 34 lines on the 2026-12-26 board passed rules 2 to 5 (27 at
0.5 shots, 7 at 1.5); one was no longer offered, leaving 33. 16 of the 34 have
no standard line.

## What turns green, and where

| Surface | Green | Stays gray |
|---|---|---|
| `/nhl/props` | The adopted goblin chip only: `Validated` tag, `OVER 0.5`, P(over), margin | Standard line, Model, Gap, the P(over) column, every other chip, the record strip |
| Today, Validated picks | The card's `Validated` tag and Margin, as on tennis cards | Everything else on the card |
| `/nhl/model` | No change: it already colors a decided slice | No change |
| NHL slate, game and player pages | Nothing | All of it (decision 2) |

The row itself is **not** marked validated. Its headline number is the standard
line, which has not been adopted, so a tag beside the player's name would
endorse the wrong bet. The tag sits on the chip.

## In scope

- **Pure selection**, `app/core/nhl_prop_adoption.py`, reusing 27i's
  `to_frozen_call`, `to_pick` and `one_pick_per_bet`.
- **Service**, `app/services/nhl/prop_adoption.py`: read the stored
  `nhl_model_ranking` row, decide whether to trust it, apply it to the board.
- **API:** `adoptedPicks` on each `/nhl/props` game, and a small
  `GET /nhl/props/validated` for Today.
- **Web:** the board chip and order, Today's cards, and the stale text.

## Out of scope

- Any change to 27i's rule, 56d's check, the projection, P(over), versions,
  frozen rows or settlement.
- A new adoption job or table. Tennis (48g) needed one because its verdict was
  stored nowhere; `nhl_ranking_snapshot` already stores NHL's every day.
- NHL rows in "Largest gaps across sports". Only the text explaining their
  absence is corrected.
- Green on the NHL game, player and slate pages (decision 2).
- Best picks, Ask Lineform, the bankroll builder and social cards.
- NFL and NBA adoption: neither has an adopted slice.
- Measuring real goblin payouts.

## Build loop

Build one step at a time. Show the diff and the done-when evidence, wait for
approval, then choose whether to commit a checkpoint or continue. Checkpoints are
optional; `/complete` makes the feature commit. Write each step's failing test
first for `app/core/` logic.

**Before Step 3**, check whether `fix/first-visit-polish` has merged. It edits
`HomePicks.tsx`, `HomeGaps.tsx`, `home.css`, `HomePage.tsx` and
`NhlModelPage.tsx`. Rebase onto it if merged, and keep its wording for the empty
picks box and the "passed a test on live games" note.

## Build steps

- [x] **Step 1 - Pure selection.** `adopted_picks(lines, adopted, now) ->
  dict[int, Pick]`, keyed by line id. A live line becomes a `FrozenLine` with its
  own week marked finished and a placeholder `over` outcome, which ranking never
  reads; say so in one comment. Return `{}` at once when nothing is adopted.
  *Done when* `tests/test_nhl_prop_adoption.py` passes, covering:
  - empty adopted set; goblin over adopted
  - exactly at 3 points of margin (pick) and just under (no pick)
  - demon, standard and P(under) lines are never picks when only goblin over is adopted
  - a three-rung ladder gives one pick; two markets for one player give two
  - whole-number line and hidden market (no P(over)); playoff game; no week
  - start equal to `now`, one minute later, and missing; postponed game
  - a withdrawn best rung gives no pick, not the next rung
  - parity: a settled copy sent through `slice_results` picks the same rungs

- [x] **Step 2 - Serve it.** `load_adopted(db, season)` reads the stored row only
  and never builds the check live, in dev too. A missing, malformed,
  other-season, other-version or other-rule row logs a warning and means nothing
  is adopted; the board is still served. Read it before
  `load_projection_inputs`, whose failed context read can abort the transaction.
  Add `latest.line_id` to the date query for the ladder tie-break. Take P(over)
  from `core_projection`, not the rounded response value. One build fills one
  cache entry holding both bodies, so Today adds no second build.
  *Done when* service and route tests cover each untrusted case, both bodies, the
  empty list and the 503; `prop_ranking_rule.py`, `prop_ranking_check.py` and the
  NHL model modules have no diff; and a local read of the current board matches a
  hand count from its goblin lines.

- [x] **Step 3 - Props board.** Join `adoptedPicks` to the rungs. Rows with a
  pick lead their market by margin, then today's order. Extend the shared alt
  chip with an optional validated state so NBA and NFL chips do not change.
  Use `useNow` to drop a pick at puck drop. The board lead reads "Goblin overs
  marked Validated passed a forward check; everything else is reference." when a
  pick is shown, and "Reference only, no picks." otherwise; the legend says
  validated rows come first, and that break-even assumes a 1.32x goblin leg.
  *Done when* util tests cover the join, order, start-time drop and a response
  with no `adoptedPicks`; the page at 1440px and 390px shows green on adopted
  chips only.

- [x] **Step 4 - Today.** `nhlValidatedPicks(response, now)` returns `HomePick`
  cards, with a sport tag where tennis shows its tour. Tennis cards come first,
  then NHL, each in its own margin order. NHL shows its first 6 (decision 1), then
  a link `All 33 NHL validated picks` to the board on that date and market. Each
  card opens the player page on that date and market.
  *Done when* tests cover the cap, link, order, start-time drop and these states:

  | Tennis | NHL | Shown |
  |---|---|---|
  | any | any, and at least one has picks | those picks |
  | ready, none | ready, none | the empty text |
  | one still loading, no picks yet | | Loading |
  | one failed, the other has none | | the could-not-load text |

- [x] **Step 5 - Stale text.**

  | File | Now says | Change to |
  |---|---|---|
  | `utils/home.ts` `GAMES_INTRO.nhl` | "line-only with no model projection" | "NHL gaps are shown on the NHL props board, not in this list. Next games:" |
  | `HomeGaps.tsx` footer | "NHL props have no projection" | "NHL gaps are shown on the NHL props board; its tab here lists next games." |
  | `utils/home.ts`, `utils/homeSources.ts` comments | no projection | this list does not carry NHL gaps |
  | `howItWorksContent.ts` `nhl.picks` | "None." | "Goblin overs that beat the payout's break-even by at least 3 points, while that kind of line holds an adopted forward check." |
  | `howItWorksContent.ts` `nhl.status` | "still accruing, so every gap stays gray" | goblin overs passed on frozen 2026-27 lines; standard unders and demon overs failed; standard overs still accruing; break-even assumes a 1.32x goblin leg |
  | `utils/slateLegend.ts` `nhl.pick[0]` | "No NHL picks." | "No picks on this slate; validated prop lines are on the NHL props board." |
  | `utils/nhlProjection.ts` captions | "not a pick" | "not a pick on its own" |
  | `docs/nhl-display.md` | no projections or picks; board is line-only | what is served, plus the new field and endpoint |

  *Done when* `slateLegend.test.ts` expects NFL, NBA and soccer as the sports with
  no picks, a test asserts no NHL text on Home says "no projection", and a search
  of `web/src` finds no other false NHL claim.

- [x] **Step 6 - Verify.** Run the full Verify command and `/invariants-review`,
  check the pages below, and update the local interview guide if present (NHL's
  first adopted slice; implemented and deployed stay separate claims).
  *Done when* Verify passes and the evidence is in this file.

### Step 6 evidence (2026-12-25)

- **Verify:** web lint, docs lint, typecheck, 2,138 tests and build passed; `ruff`
  clean; pytest 7,526 passed, 417 skipped (the Postgres tests are among them).
- **Invariants review:** no confirmed break of a load-bearing invariant. Three
  low-severity findings were fixed test-first:
  - a best rung PrizePicks reissued under a new id lost its pick
  - a stored verdict was still trusted after a change to the payout's break-even
  - a standard pick could be printed beside a different standard line (not
    reachable while no standard slice is adopted)
- **Open, by the rule as written:** "still offers it" is judged within one game,
  so if PrizePicks pulls every line for a game, or later line pulls fail, that
  game's picks stay until puck drop.
- **Real board** after the fixes, read-only, 2026-12-26: 33 picks served, equal
  to the hand count.
- **Browser**, 1440px and 390px, before the fixes: 33 green chips on the board,
  6 cards plus a link to all 33 on Today, no green on Points, NBA or NFL. Tennis
  had no lines posted.
- **Interview guide** updated on disk (untracked), as built but not merged.
- **Updated from `master` at `d3d08274`:** conflicts in this file,
  `NhlPropBoardPage.tsx` and `homeToday.ts` resolved; NHL cards and the board
  legend now read in the visitor's time zone, with a test. Rerun on the merged
  code: web Verify passed (2,163 tests), `ruff` clean, pytest 7,526 passed (424
  skipped). In the browser, Today shows 6 cards and the link opens all 33 picks.

## Files / areas

- **API:** `app/core/nhl_prop_adoption.py` and `app/services/nhl/prop_adoption.py`
  (new); `services/nhl/prop_board.py`, `prop_board_cache.py`; `routers/nhl.py`;
  `schemas/nhl.py`; `repositories/nhl.py` (one column)
- **Web:** `types/nhl.ts`, `api/nhl.ts`, `hooks/useNhl.ts`, `hooks/useHomeData.ts`,
  `utils/{nhlLineOnly,nhlPropBoard,nhlBoardRows,homeToday,home,homeSources,slateLegend,nhlProjection}.ts`,
  `components/props/PropRows.tsx` and its CSS, `components/nhl/NhlPropBoardMarket.tsx`,
  `components/home/{HomePicks,HomeGaps}.tsx`, `pages/{NhlPropBoardPage,HomePage}.tsx`,
  `pages/howItWorksContent.ts`

## Data / contracts

**`GET /nhl/props`**, each game gains `adoptedPicks` (default `[]`, additive).
Sent beside the lines, as `projections` is, so about 2,900 lines do not each
carry a null:

```json
{ "providerPropId": "123", "side": "over", "probability": 0.8857, "breakEven": 0.7576, "margin": 0.1281 }
```

**`GET /nhl/props/validated`** has no parameters and uses the board's default
date. It returns 200 with an empty list when nothing qualifies, and 503 when the
board build failed, as `/nhl/props` does:

```json
{
  "date": "2026-12-26",
  "modelVersion": "nhl-reference-v1",
  "overProbabilityVersion": "nhl-pover-v1",
  "picks": [{
    "providerPropId": "123", "gameId": 57464, "awayTeam": "PIT", "homeTeam": "BOS",
    "startUtc": "2026-12-26T23:00:00Z", "playerId": 1, "playerName": "Example Player",
    "market": "shots_on_goal", "oddsType": "goblin", "line": 0.5,
    "side": "over", "probability": 0.8857, "breakEven": 0.7576, "margin": 0.1281
  }]
}
```

- Picks are ordered by margin, largest first, then line id.
- Values are rounded to 4 places after selection, never before.
- Today must not call `/nhl/props`: that body is 914 KB.
- No migration, job, workflow, version or environment change. Both services
  deploy from one push; the web treats a missing field as no picks, and an older
  API's 404 as the NHL failure state in Step 4.
- **Season:** a verdict covers its own season. When 2027-28 begins, NHL returns to
  gray until that season's check adopts (decision 3).
- **Pre-game drift:** a line can gain or lose its tag before puck drop as the
  line or starter report changes. The frozen row stays the graded record.

## Testing

- **API:** pytest for Steps 1 and 2 with synthetic lines and fixed timestamps. No
  test reads real outcomes. Extend `tests/postgres` only if the changed query is
  not already run by `test_every_query.py`.
- **Web:** Vitest for the utilities. Components are checked in the browser, per
  `coding-standards.md`.
- **Browser**, at 1440px and 390px:
  - `/nhl/props?market=shots_on_goal`: adopted chips green and leading; standard,
    demon and unadopted goblin values gray
  - `/nhl/props?market=points`: no green
  - `/`: NHL cards, the cap and its link, and corrected NHL gaps text
  - `/tennis/props`, `/nba/props`, `/nfl/props`: unchanged
- **Counts:** cards plus the linked total equal the picks on the board.
- **Fallback:** with an untrusted stored row, both pages return to today's gray
  state.

**Baseline on `2cf1aeae`:** web Verify passed (2,095 tests, lint, docs lint,
typecheck, build); `ruff` clean; pytest 7,454 passed, 417 skipped, run with a dummy
`DATABASE_URL` as CI does. The Postgres tests are among those skipped.

## Notes for the AI

- Never rerun or re-tune the check, and never read the 2025-26 holdout.
- Do not show the slice's 81.6% as a line's chance. The card shows that line's own
  P(over).
- Green comes from `adoptedPicks` alone, never from a margin worked out in the web.
- `app/core/` stays pure: the service turns the stored response into a set of
  slices before calling it.
- No plan codes such as "56d" in user-facing text, and no em dashes.

## Decisions (approved 2026-12-25)

1. **Today shows 6 NHL cards** plus a link to all of them. About 33 qualify on a
   full night, which would push Up next and the model records far down the page.
2. **NHL game and player pages stay gray here.** Tagging them is a follow-up.
   Until then a Today card opens a player page where the same line is gray.
3. **Adoption ends with the season**, since the check samples one season.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":16485,"specSha256":"f0c4a98a4b7f64b77586bc75c11f667178b1d649214eb605213f7b982f91e9ed","branch":"refs/heads/feature/nhl-adopt-in-ranking","head":"c52ede1ff6260ef37b1b061f19b6f211f2aa5604","baseRef":"refs/heads/master","baseCommit":"d3d0827430cf38a26c736b21e19741348f87e6bc","sourceTree":"5557908f0cc972bcf0bfe15513438949f51f7c32","landing":"local-merge","absentOptional":[]} -->

## Try it now

With the API and web dev servers running (Commands in `AGENTS.md`), on a day with
regular-season NHL games still to start:

1. Open `http://localhost:3001/#/`. **Expect** up to 6 NHL cards under Validated
   picks, each with a green Validated tag and margin, and a link to all of them
   when there are more.
2. Follow the link. **Expect** `/nhl/props` with the picks first and green only on
   goblin chips; their count matches the link.
3. Open `/#/nhl/props?market=points`. **Expect** no green and "Reference only, no
   picks."

- **Wrong:** green on a standard, demon, Model, Gap or P(over) value, or a pick
  still tagged after its puck drop.
- With no NHL game left to start, no picks is the correct result.
