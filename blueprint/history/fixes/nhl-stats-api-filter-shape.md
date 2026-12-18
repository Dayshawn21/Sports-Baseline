# NHL stats API filter shape

**Type:** Fix
**Status:** verified

## The problem

`python -m app.ingest.nhl_api` fails in GitHub Actions with `400 Bad Request` on
`https://api.nhle.com/stats/rest/en/skater/summary`. The response body is
`{"message":"Unsupported request (SEASON)"}`: the NHL stats API now serves only
the exact filter shapes the nhl.com stats site sends, and rejects the
`cayenneExp` that `fetch_stats` in `api/app/ingest/nhl_api.py` builds:

```
seasonId=20262027 and gameDate>="2026-12-14" and gameDate<="2026-12-17" and (gameTypeId=2 or gameTypeId=3)
```

Probed live on 2026-12-17 against all four reports (`skater/summary`,
`skater/realtime`, `skater/faceoffwins`, `goalie/summary`):

| Shape | Response |
|---|---|
| any `seasonId=X` | 400 `SEASON` |
| no `sort` param | 400 `PARAM` |
| clauses out of order | 400 `CANONICAL_ORDER` |
| season and date together | 400 `SEASON_AND_DATE` |
| `(gameTypeId=2 or gameTypeId=3)` | 400 `GAME_TYPE` |
| upper date bound without a time | 400 `GAME_DATE` |
| `gameDate<="2026-12-17 23:59:59" and gameDate>="2026-12-14" and gameTypeId=2`, with `sort`, `limit=100` | 200 (720 rows for those four days) |

A season-wide query (`gameTypeId=2 and seasonId<=X and seasonId>=X`) answers
with `total` exactly 10000, which looks like a server cap, so date windows stay
necessary.

## The fix

- Add a pure helper that builds the accepted expression for one date window and
  one game type, in exactly this order:
  `gameDate<="{end} 23:59:59" and gameDate>="{start}" and gameTypeId={n}`.
- In `fetch_stats`, for each month window, fetch each report once per game type
  (2, then 3) and combine the rows. `_fetch_report` keeps its paging,
  `STATS_SORT`, `STATS_PAGE_SIZE`, duplicate guard and total check unchanged.
- Drop `seasonId` from the filter. The season bound still holds because `run`
  takes `first`/`last` from that season's schedule, and `select_stat_rows`
  keeps only rows for stored games inside the window. Remove the now-unused
  `season` parameter from `fetch_stats` and its call in `run`.

Must not break: paging past the 100-row cap, the duplicate-row and total
guards, the playoff rows (`gameTypeId=3`), and the `--days-back`/`--dry-run`
behavior.

Not in scope: changing the month window size. A month runs about 5,000 to
6,000 skater rows per game type, under the apparent 10,000 cap.

## Build steps

- [x] **Step 1 - accepted filter shape.** Add the expression helper, switch
  `fetch_stats` to one request set per game type per window, drop the unused
  `season` argument. Tests in `api/tests/test_nhl_api.py`: the helper returns
  the exact string for a sample window and each game type; with a mock
  transport, `fetch_stats` sends one `cayenneExp` per report per game type per
  window, none containing `seasonId` or `or`, and combines both game types'
  rows. Update the existing `_fetch_report` test's placeholder expression.
  Done when the new tests pass and `pytest` is green.

## Verify

- `cd api && .venv\Scripts\python.exe -m pytest tests/test_nhl_api.py`, then
  the full Verify command.
- Live, read-only: `python -m app.ingest.nhl_api --days-back 3 --dry-run`
  completes without a 400 and prints nonzero skater and goalie counts
  (needs a separate yes in chat, since it calls the NHL API).
- After merge and push: rerun the NHL ingest workflow in Actions and confirm it
  passes.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":3375,"specSha256":"a7c1337d257d4e41983b988257dc0dd665394fccdf004f2d9c0a918e19abf60e","branch":"refs/heads/fix/nhl-stats-api-filter-shape","head":"c313bfc5d9bf1355cf832571bdbf9ba056f7ba38","baseRef":"refs/heads/master","baseCommit":"c313bfc5d9bf1355cf832571bdbf9ba056f7ba38","sourceTree":"94b2112448c379014b7641503b14aea03c73c74e","landing":"local-merge","absentOptional":[]} -->

## Try it now

Read-only against the live NHL API; writes nothing to the database. From `api/` with the venv active:

```powershell
python -m app.ingest.nhl_api --days-back 3 --dry-run
```

Expect a `NHL would load ... skater-game rows, ... goalie-game rows` line with nonzero counts and no `400 Bad Request`. Wrong: any 400 with `Unsupported request`, or zero skater rows on a day with games. Run on 2026-12-17: 720 skater rows, 44 goalie rows, nothing skipped.
