# Tennis GitHub Actions

Tennis uses nine workflow files, with the same UTC schedules and ingest commands
as the previous combined workflow. This split is implemented locally; GitHub
registration and runner behavior require a separately approved merge/push and
remote verification. It does not reduce API usage or change provider limits.

| Actions entry | File | Schedule (UTC) | Manual operation |
|---|---|---|---|
| Tennis Match Ingest | `tennis-ingest.yml` | Daily 06:30 | Run directly; matches and H2H |
| Tennis Refresh | `tennis-refresh.yml` | After a scheduled run of any job outside the chain succeeds (not a manual one), when matches were last ingested at least four hours ago | None; runs matches, odds, then forecasts |
| Tennis Game Odds | `tennis-odds.yml` | Every four hours at :10; also after each successful Tennis Match Ingest run | Run directly; next 14 hours |
| Tennis Total Games | `tennis-totals.yml` | Daily 12:45 | Run directly; next 24 hours |
| Tennis PrizePicks Prop Lines | `tennis-prop-lines.yml` | Daily 13:00 and 19:45; the 19:45 run then snapshots projections | Run directly |
| Tennis Predictions and Shadow Freeze | `tennis-predictions.yml` | Daily 13:30; forecasts also after each successful Tennis Game Odds run, and the shadow freeze too once that day's candidate ELO is cached | `predictions` or `tennis-elo-comparison` |
| Tennis Box Scores and Candidate ELO | `tennis-box-scores.yml` | Daily 11:00 | `tennismylife` or `tennis-elo` |
| Tennis Player Stats | `tennis-player-stats.yml` | Daily 10:00 | Run directly |
| Tennis Prop Adoption | `tennis-prop-adoption.yml` | None (manual, 48g) | `version`, `dry_run` (default true) |

Game Odds requests DraftKings and FanDuel from Odds-API.io. Since Bet365 went
paid-only (2026-10-26), both free books send tennis moneylines only, so the
job stores no total-games or game-spread lines. Only matches the feed marks
`pending` are priced, so in-play prices are not stored as pre-match odds.
A run stops before any odds
batch when the remaining requests are at the safety floor or cannot be
read (the rule NFL and NHL share, `app/core/odds_api_io_quota.py`), and exits
nonzero when the provider's plan refuses every odds batch (402/403). Tennis sends
no more odds batches at 5 remaining, NFL and NHL at 40. In all three the events
request comes before that check, so a run with matches or games to price spends
one request even at the floor.

Game Odds also follows each successful Match Ingest, scheduled or manual,
because GitHub starts both schedules hours late. On 2027-01-01 the ingest
stored 38 of the day's 39 matches at 15:13 UTC, after the last odds run
(12:42), so none had a price. This adds about one run a day, at most 11 of the
100 requests on the busiest slate seen, and forecasts then follow that odds run.

Tennis Refresh exists because GitHub starts only some of a workflow's scheduled
runs: the odds job got 20 of 42 from 2026-12-25 to 2026-12-31. The other jobs
start at scattered hours, so whichever finishes next runs the chain once it is
due (`.github/scripts/tennis_refresh_due.py`). Replayed on December's start
times it gives 5 runs a day, or 3.9 from the year-round jobs alone, and a run not
yet due ends after its check. It calls the three workflows in one run, so their
own follow-on triggers do not fire twice. A new scheduled workflow must be added
to its list; `test_tennis_refresh_workflow.py` fails until it is.

Total Games (48b, added after the split) stores book total-games lines from
The Odds API for ATP and WTA tour-level matches, Pinnacle first. It runs after
the 06:30 match ingest stores the draw and before the 13:00 prop lines and
13:30 predictions, spends 1 credit per tournament key with a stored match, and
stops below 150 of the 500 monthly credits shared with NFL and NBA. Challenger
and WTA 125 matches get no book total. Like the other workflows, it registers
only after a push changes its file.

For manual runs after publication, open Actions, choose the named workflow,
and select **Run workflow**. The two workflows containing a dependent ELO job
retain a job selector. All other entries run their single task directly.
Selecting an ingest operation can spend provider quota or write the shared
database; runner acceptance has not been tested by dispatching live ingest.

Prop Lines exits 75 with an `::error::` when PrizePicks still rate-limits the
league catalog or every tennis league after its retries, so a throttled run
fails instead of reading as an empty board. One throttled league keeps the
others' lines and skips pruning.

`predictions` persists predictions and then PrizePicks projection snapshots.
Since 66a, each prediction with a market price also writes a `shrink-v1`
shadow row to `prediction_shadows` in the same transaction. The shadow is
never served, and it needs migration `0054`.
After both succeed, its dependent job freezes the ELO shadow comparison.
After an odds update, forecasts are saved again without prop snapshots, so the
last forecast before a match can include its odds. Before this, 296 of the 1,592
matches finished from 2026-11-01 to 2026-12-19 were graded on a forecast without
odds although a price was stored before the start.
Choosing `tennis-elo-comparison` runs only that dependent operation, even though
the prediction job is skipped. Prediction or snapshot failure blocks the
automatic dependent operation; cancellation blocks it too.

`tennismylife` ingests box scores, then its dependent job refreshes isolated
candidate ELO ratings and validates the complete snapshot and original files.
A separate job then stores the model page's reports (`tennis_model_snapshot`),
so its failure never blocks the candidate ELO.
Choosing `tennis-elo` runs only the candidate operation. Box-score failure
blocks the automatic candidate operation; cancellation blocks it too.

The ELO jobs retain their exact UTC-day cache keys, implementation and identity
pins, original source-file paths, concurrency groups, and validation checks.
There is no fallback to another day's files, automatic experiment activation,
automatic scoring, or change to the served ELO source.

Every workflow receives `DATABASE_URL`. Only Match Ingest receives
`LIVETENNIS_API_KEY`, and only Game Odds receives `ODDS_API_KEY`. Workflow token
permissions are `contents: read`. Installation, Python runtime, and job steps
are preserved.

The local `api/ingest_daily.bat` and Windows scheduled task are unchanged.
TennisAbstract's local ELO refresh stays local because runner IPs receive
Cloudflare blocks. The pre-existing remote player-stats job stays scheduled.

When publishing this split, update all six files together so the old combined
schedule is removed at the same time the new workflow schedules are introduced.
The existing repository registration caveat applies: newly added workflows
need a push touching their files before they appear in Actions. Check the
registered workflow list and subsequent run logs before calling this deployed.
