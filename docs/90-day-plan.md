# 90-day plan: tennis first

**Status:** draft for review, 2027-01-01. Runs to 2027-03-31. Nothing here is built yet.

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
| Jan 8-21 | 2. Tennis coverage report | The largest data gap for each tour is known |
| Jan 22 - Feb 11 | 3. Serve-point storage | Serve points are stored for covered matches, and a repeat load changes nothing |
| Feb 12 - Mar 11 | 4. Ace research page | Four of five testers each explain an ace line unaided within 60 seconds |
| Mar 12-31 | 5. Case study and review | The write-up is ready and the next plan is decided |

Each deliverable gets its own Blueprint spec, branch and review. If one runs late, cut its scope or
move the later dates. Do not run two at once to catch up.

## 1. Accurate project descriptions

- Correct "What this is" in `AGENTS.md`: it says tennis only, and it says the app tracks placed
  bets, which was removed in October 2026.
- Correct the build plan: 41c is still open, although ATP and WTA already serve the in-house ELO
  (`docs/tennis-own-elo-plan.md`).
- Draft a GitHub description, website link and topics. Publishing them needs a separate yes.

Wording: "sports betting research app" in the product, and "sports betting intelligence and
predictive analytics platform" where a category is needed. Never claim it beats the market.

## 2. Tennis coverage report

Read-only and counts only, from stored data. No paid requests.

- Count scheduled singles by tour, then how many have a linked odds event, a two-sided price, a
  forecast stored before the start, player stats for both players, and prop lines.
- Show each count with its denominator, and count repeated ingests once.
- Show WTA 125 on its own row where it can be identified.
- Reveal no interim result of a running study.

`app.ingest.data_freshness` already checks whether feeds are recent. This report measures how
complete they are, so reuse its patterns and do not repeat its checks.

## 3. Serve-point storage

`player_match_stats` has no serve points, first serves in, or points won on first and second serve.
Without them, an ace miss cannot be split into serving opportunity and ace rate.

- Add the columns in a migration and read them from the TennisMyLife files.
- Reload about 13 months. Report coverage by tour. Leave missing values empty, never zero.
- Keep the source precedence and the served projections unchanged. Feeding the new stats into a
  projection is a later change with its own version and check.

Applying the migration and running the reload against the shared database each need a separate yes.

## 4. Ace research page

Extend the existing prop detail:

- line, source, time and recent movement
- projection, sample size, and whether match length came from a book or the model
- which inputs the projection used, kept apart from background context

Everything stays gray and unranked until the existing prop check adopts a slice. If coverage is too
thin for aces, build the same page for total games and record why.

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
