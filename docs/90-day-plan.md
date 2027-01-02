# 90-day plan: tennis first

**Status:** draft for review, 2027-01-01. Runs to 2027-03-31. Progress is in `blueprint/build-plan.md`.

This is the one active roadmap. It replaces the local drafts `tennis-competitive-plan.md` and
`tennis-forecast-roadmap.md`. Study plans with registered rules stay in force and win any conflict
with this file. Approving this plan approves no migration, paid request, protected scoring run or
deploy.

## Goal

A reader can open a tennis ace line and see where the projection comes from, how it compares with
the line, and how much data is behind it. If the evidence is weak, the page says so.

This is a research improvement. No tennis prop slice has been adopted, so it claims no betting edge.

## Schedule

| Dates | Deliverable | Done when |
|---|---|---|
| Jan 1-7 | 1. Accurate project descriptions | Every public description names the same sports and features |
| Jan 8-21 | 2. Tennis coverage report | Every input in section 2 has a count and denominator by tour, and each tour's largest gap is named |
| Jan 22 - Feb 11 | 3. Serve-point storage | Serve-point coverage is reported by tour, and the checks in section 3 pass |
| Feb 12 - Mar 11 | 4. Ace research page | Four of five testers each explain a line for the chosen stat unaided within 60 seconds |
| Mar 12-31 | 5. Case study and review | The write-up is ready and the next plan is decided |

Each deliverable gets its own Blueprint spec, branch and review. If one runs late, cut its scope or
move the later dates. Do not run two at once to catch up.

## 1. Accurate project descriptions

- Correct "What this is" in `AGENTS.md`: it says tennis only, and it says the app tracks placed
  bets, which was removed in October 2026.
- Correct the build plan: 41c is still open, although ATP and WTA serve our own ELO
  (`docs/tennis-own-elo-plan.md`) and men's Challenger serves the TennisMyLife ratings
  (`docs/challenger-elo-plan.md`, whose status line still says "not live"). Keep one part open:
  retiring the local TennisAbstract ELO step.
- Draft a GitHub description, website link and topics. Publishing them needs a separate yes.

Wording: "sports betting research app" in the product, and "sports betting intelligence and
predictive analytics platform" where a category is needed. Never claim it beats the market.

## 2. Tennis coverage report

Read-only and counts only, from stored data. No paid requests.

- **Window:** fixed UTC start dates, printed on the report. The denominator is distinct scheduled
  singles in the window, by tour, with WTA 125 on its own row where it can be identified.
- **Before the start:** count matches with a linked odds event, a two-sided price, a forecast, both
  players' historical stats, and a prop line, each shown to be stored before the match started.
- **Unknown is its own count.** Where stored timestamps cannot show that an input was available
  before the start, label it unknown, never covered. Rolling stats and box scores overwrite their
  timestamps on refresh, so expect this for past matches.
- **After the match:** report box-score coverage separately, over completed matches only.
- **Duplicates:** count a match once per input. Count a prop line once per player, match, stat,
  payout and line, however often it was fetched.
- Read no winners, settled props, hit rates, losses or interim study results. Match status is enough
  to find completed matches.

`app.ingest.data_freshness` already checks whether feeds are recent. This report measures how
complete they are, so reuse its patterns and do not repeat its checks.

## 3. Serve-point storage

**Done 2027-01-02** (build-plan item 80). The checks below passed on real data, except that unchanged grading
and projections were proven on synthetic rows.

`player_match_stats` had no serve points, first serves in, or points won on first and second serve.
Without them, an ace miss cannot be split into serving opportunity and ace rate. This step runs
whichever stat section 4 chooses, because serve points also help explain hold rates and match length.

- Add the columns in a migration and read them from the TennisMyLife files.
- Reload about 13 months. Report coverage by tour. Leave missing values empty, never zero.
- Read serve points through a separate research lookup that names its source. The shared box-score
  join drops the TennisMyLife row when TennisAbstract has aces or double faults, so it would hide
  them. Leave that join and its precedence as they are for grading and projections.
- Keep served projections and model inputs unchanged. Feeding the new stats into a projection is a
  later change with its own version and check.

**Checks:**

- With both sources stored for one match, the research lookup returns the TennisMyLife serve points
  and the shared join still returns the TennisAbstract row.
- Loading identical source files twice adds no duplicates and leaves row counts, statistical values,
  grading and projections unchanged. Ingest metadata such as `fetched_at` may change.

Applying the migration and running the reload against the shared database each need a separate yes.

## 4. Ace research page

**The part that fits any stat is built** (build-plan item 81, 2027-01-02): the three bullets below, for
every PrizePicks stat. Choosing aces or total games, the work specific to that stat, and the tester
check are still open.

Extend the prop board's reasons drawer (`TennisPropReasons`), which covers PrizePicks lines only:

- line, source and time
- projection, sample size, and whether match length came from a book or the model
- which inputs the projection used, kept apart from background context

Each PrizePicks line stays gray and unranked unless the existing prop check has adopted its exact slice:
projection version, stat, tour, anchor (book total or model), payout type and side. Adopting one slice
unlocks no other. The existing rules still apply in full, and a missing or invalid adoption record
means nothing is adopted.

### Aces or total games

**Approved by the user on 2027-01-01, before any ace or total-games coverage count was reviewed.** Do not
change the period, definitions or thresholds after seeing the counts.

- **Period:** matches starting 2027-01-08 to 2027-02-04 UTC (28 days), decided before Feb 12.
- **Counted separately for each stat and tour:** distinct matches with a pre-start PrizePicks line.
- **Usable:** at least one of those lines has a `props-v3` snapshot stored before the start, with an
  over probability and a player sample (`matches_count`) of 10 or more.
- **Threshold:** at least 50 usable matches and 70% of the matches counted, in ATP and in WTA.
  Challenger is reported but does not decide.

| Aces meet it | Total games meet it | Decision |
|---|---|---|
| Yes | Either | Keep aces |
| No | Yes | Switch to total games |
| No | No | Stop and ask the user |

Record the counts, the threshold missed and the decision in the page's spec. This chooses what to
build. It is not evidence that a stat can be predicted.

## 5. Case study and review

Write up one problem from start to finish: what was missing, what was built, what was measured, and
one signal that was tested and rejected. Then use the coverage numbers, the tester results and the
finished studies to choose the next plan.

Alongside the schedule, publish one Numbers Behind the Game post every two weeks. Rejected signals
count. Each post needs its own approval.

## Keep unchanged

| Study | Rule for this plan |
|---|---|
| WTA market-only (`tennis-wta-market-only-plan.md`) | Counting since 2027-01-01. A new served WTA version ends it, so do not ship one |
| Shrinkage (66a, `commands.md`) | Keep the pinned versions. Counts only |
| Match length (`tennis-match-length-plan.md`) | The last correction failed and its 2021 test season is spent. A new idea needs its own pre-registration and matches from 2027 on |
| Prop adoption (`commands.md`) | Never pool versions or loosen the rule |

## Not in this plan

- Court speed, similar opponents, fatigue signals and match scenarios
- More ELO weight searches or new model families
- Ask Lineform expansion
- WNBA and MLS
- Accounts, billing and new paid data

NFL, NBA, NHL and soccer get maintenance only. Reconsider this list at the March review.
