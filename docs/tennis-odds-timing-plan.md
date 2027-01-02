# Tennis odds timing plan

Status: option F chosen, built and merged 2027-01-01 (#148). Times are UTC unless
marked.

## The problem

The odds job is scheduled six times a day. From December 25 to 31 GitHub started
it 20 times instead of 42. The daily match ingest, due at 06:30, started between
12:36 and 17:01 from December 19 to 31.

Measured on the 748 matches finished from December 1 to January 1:

| Finding | Count |
|---|---|
| Had a price before the start | 547 |
| First stored after they had started | 104 |
| Had no odds run in the 14 hours before the start, these 104 included | 137 |
| Had an odds run in time, but the books gave no price | 64 |
| Median age of the last price at the start | 7.3 hours |

So there are two losses, with different causes:

1. **Missing matches.** The match list arrives late. Running the odds job on
   time does not fix this: an exact four-hour odds schedule would have reached no
   more December matches than GitHub's late one (611 both ways).
2. **Old prices.** This one is the odds job's own lateness.

Any fix has to start the match ingest on time, not only the odds job.

## What already helps

Since #132 the odds job follows every successful match ingest, and since #121
forecasts follow every odds update. Starting **Tennis Match Ingest** should
therefore run the whole chain: matches, odds, forecasts. A manual test on
2027-01-01 confirmed it: the ingest was started at 23:30:50 and forecasts were
saved by 23:33:05, using 5 odds requests.

## Options

| Option | On time? | Cost | Main drawback |
|---|---|---|---|
| A. More frequent GitHub schedules | No | Free | GitHub delivers about 3 to 4 starts a day whatever is asked: the hourly NHL context job got 25 of 168 |
| B. This PC starts the GitHub job | Only while awake | Free | In December it was awake 13 to 20 days of 30 at the evening hours checked, when Australian matches start |
| C. An outside scheduler (cron-job.org) starts the GitHub job | Usually; no guarantee given | Free | Stores a GitHub token with a third party |
| D. Cloudflare Worker cron starts the GitHub job | Usually; no guarantee given | Free plan allows 5 | Same token, in your own account, plus a small script to maintain |
| E. Render cron runs the ingest itself | Usually; no guarantee given | From $1 a month per job | Reverses the "Render runs no cron jobs" rule and copies provider keys there |
| F. Any other scheduled GitHub job starts the chain when it is due | Within hours, unevenly | Free | Fewer jobs run in summer |

Rejected: a GitHub job that sleeps and restarts itself (holds a runner all day),
and a timer inside the API (512 MB, and restarts would lose or repeat runs).

## Chosen: F, GitHub's own jobs start the chain

`tennis-refresh.yml` listens for every scheduled job outside the chain. When one
succeeds on its schedule and the last good match ingest is at least four hours old, it runs
matches, odds and forecasts in order.

Replayed on December's real run times and 643 finished matches:

| Design | Runs a day | Longest gap | Matches reached | Median price age |
|---|---|---|---|---|
| Odds job alone, as it happened | 2.4 | 28.2 hours | 431 | 5.3 hours |
| Four fixed runs from outside (C) | 4.0 | 8.0 hours | 513 | 3.0 hours |
| **F** | 5.0 | 12.2 hours | 539 | 2.3 hours |
| F with only the year-round jobs, as in summer | 3.9 | 18.1 hours | 537 | 3.1 hours |

Reached counts use the real late storage times, so they do not show the gain from
ingesting matches earlier. F needs no token or account. C stays the fallback if
its gaps prove too long.

### Request budget

Odds-API.io drops to 100 requests a day on January 5, shared with NFL and NHL.
There is no shared reserve; each job checks the remaining balance itself:

- Tennis sends no more odds batches at 5 remaining.
- NFL and NHL send no more odds batches at 40 remaining, so they give way to tennis
  first.

In all three the events request comes before that check, so a later run with
matches or games to price still spends one request.

| Source | Typical day | Busy day |
|---|---|---|
| F, 5 runs (5 requests; up to 11 on a busy slate) | 25 | 55 |
| Odds job's own schedule, about 2.4 starts | 12 | 26 |
| PC daily job | 5 | 11 |
| NFL and NHL, about 3 starts each at 3 requests | 18 | 18 |
| **Total** | **60** | **110** |

A busy day does not fit. NFL and NHL lose their odds batches first, once 60
requests are spent, and the last tennis runs can also stop early. Without the odds
job's own schedule the total is 84, which fits the 100, but late NFL and NHL runs
that day would still fetch events and no odds.

## Steps

1. Done 2027-01-01: the chain ran once from a manual Tennis Match Ingest.
2. Done 2027-01-01: option F built with tests and merged.
3. Watch three days.
4. If they pass, remove the odds job's four-hour schedule in a small pull
   request.

**Pass, set in advance:** over three full days, at least 12 good chain runs, no
gap over 13 hours between match ingests, each good ingest followed by odds and
forecasts, and under 80 Odds-API.io requests a day.

## Sources

Checked 2027-01-01: [GitHub workflow dispatch](https://docs.github.com/en/rest/actions/workflows),
[GitHub schedule events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows),
[cron-job.org FAQ](https://cron-job.org/en/faq/),
[Cloudflare limits](https://developers.cloudflare.com/workers/platform/limits/),
[Render cron jobs](https://render.com/docs/cronjobs).
