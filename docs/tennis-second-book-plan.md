# Replacing DraftKings for tennis odds: plan

**Status:** D1 to D4 accepted 2027-01-01. The test is built and has not been run: no requests and no
account change yet. This is maintenance on an existing feed, not a new roadmap item.

## What happened

Odds-API.io stopped sending DraftKings on 2026-12-08. Tennis, NFL and NHL all lost it that day, and
on 2027-01-01 it was missing from the provider's public list of 587 books. The Odds API still sends
it for NBA and NFL. Our code did not cause it, and no job failed because FanDuel kept arriving.

## What DraftKings was adding

Matches with a price stored before the start, 2026-10-28 to 2026-12-07:

| Tour | Matches | FanDuel | DraftKings | Either | DraftKings only |
|---|---:|---:|---:|---:|---:|
| ATP | 185 | 114 | 115 | 115 | 1 |
| WTA | 183 | 120 | 124 | 125 | 5 |
| Challenger (with WTA 125) | 2,120 | 1,295 | 1,434 | 1,520 | 225 |

- **Challenger lost the most:** about 11 of every 100 matches had only a DraftKings price.
- **ATP and WTA lost almost nothing:** 6 of 368 matches. A second book is unlikely to speed up the
  WTA check much, or to explain the 27 unpriced matches on 2027-01-01.
- **The two books agreed closely:** in 3,431 same-run pairs, the de-vigged win chance differed by a
  median of 1.0 point, and by 2.5 points at the 90th percentile.

## Candidates

BetMGM, Caesars and BetRivers. All three were listed as active on 2027-01-01. Bet365 is out because
it became paid-only for our key in October 2026.

## The test

`GET /events` takes a `bookmaker` filter and returns only the events that book prices. One request
covers the whole slate, and the docs describe no effect on the account's book selection.

| Field | Fixed before the test |
|---|---|
| Requests | One each for FanDuel and the three candidates, in two separate 24-hour windows, plus one read of `GET /bookmakers/selected`: **9 in total** |
| When | At least 40 stored Challenger matches start in the window. The second window starts after the first ends, so the days do not share a window. Both times are saved |
| Matches | All stored singles starting in the next 24 hours, linked with the matcher the odds job already uses |
| Measure | Matches the candidate prices that FanDuel does not, per 100 stored matches, pooled over both days |
| Choose | The candidate that adds the most, if it adds **5 or more per 100**. A tie goes to BetMGM, then Caesars |
| Otherwise | Stay on FanDuel and remove DraftKings from the requests and docs |
| Not evaluated | A candidate that is refused or lists no events at all is dropped, since the docs do not say how the filter treats an unselected book. If none is left, the test is **inconclusive**, which is not a reason to stay on FanDuel |
| Stop early | If FanDuel's own list comes back empty, or every book returns the same events, stop: the filter does not work as documented |
| Quota | Before every request after the first, stop if it would leave fewer than 40, the floor NFL and NHL already use. A refused request counts. The book-selection read is skipped rather than losing a finished day. A stopped day saves nothing, and running it again needs a new yes |

The test writes nothing to the database and reads no match result. It counts listed events, not
prices, so step 2 checks that real prices arrive.

## Adding the book

**The account step is the risky one.** The docs say selecting a book only adds it, up to the plan's
limit. If DraftKings still holds a place, freeing it means clearing every book, FanDuel included.
After the first clear, the next is blocked for 12 hours. The docs do not say whether an existing free
key can select FanDuel again. So:

- If a place is open, select the new book, with a separate yes.
- If no place is open, **stop and ask**. Do not clear the selection as part of this plan.

Then the code change, on its own branch:

- Request `FanDuel` and the new book, and store the new one under its own name.
- **FanDuel stays first.** When both are in the same run, forecasts keep using FanDuel. The
  unlisted-book rank in `_BOOK_PRIORITY_SQL` already does this, and a test should pin it.
- A newer run still beats an older one, as today. If only the new book prices a match in the latest
  run, its price is used.
- Request cost should not change, because one batch request covers both books. Confirm it from the logged balance.
- NFL and NHL stay on FanDuel. They share the account, but their book lists and displays are
  separate work.

## Effect on the running checks

| Check | Effect |
|---|---|
| WTA market-only | Its rule needs a stored price and names no book, and only a new served version ends it. It can continue. Every match counted before the change uses FanDuel, since DraftKings left before the start date |
| Shrinkage (66a) | Same: the versions do not change |
| Served forecasts | Same formula. A match only the new book prices moves from the no-odds forecast to the market blend |

Before the new book is stored, add its start date to the WTA plan as a dated note. The gate, sample
and deadline do not change. Choosing the book on coverage alone, with no result read, keeps the
choice independent of the outcome.

## Limits

- A match postponed by a day could still appear in both windows.
- The saved days and the run lock live in one checkout, so run both days from the same one.
- Two days is a small sample. It can find a book that clearly helps, not rank close ones.
- The request limit is uncertain. The docs give existing free keys 100 an hour and 500 a day, while
  our notes say 100 a day from 2027-01-05. Plan for 100 a day.
- The same thing can happen again. A daily warning when a requested book sends nothing would have
  caught this in December. That is a separate small fix.

## Decisions (all accepted as recommended, 2027-01-01)

| # | Decision | Recommendation |
|---|---|---|
| D1 | Look for a second book at all? | **Yes, for Challenger.** The test is cheap. If you only care about ATP and WTA, stay on FanDuel. |
| D2 | Add a book only if it adds 5 per 100? | **Yes.** That is about half of what DraftKings added. |
| D3 | Keep FanDuel first? | **Yes.** It keeps the price source steady for the running checks. |
| D4 | Never clear the selection without asking? | **Yes.** Losing FanDuel would leave tennis with no live odds. |

## Steps, each needing a yes

1. **Build the test** (done), then run it with a separate yes for the 9 requests:
   `python -m app.ingest.tennis_book_check --spend` on two days. *Done when* the counts and the choice
   are recorded here.
2. **Select the book and store it**, only if one passed. *Done when* an odds run stores its prices,
   FanDuel still wins a same-run tie, and the WTA plan has its dated note.
3. **Otherwise drop DraftKings** from the tennis, NFL and NHL requests and the docs.

## Not included

Paid plans, NFL and NHL display changes, and adding moneylines from The Odds API. That last one also
covers ATP and WTA, but it spends credits shared with NFL and NBA.
