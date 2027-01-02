# Command reference

Full notes for the ingest and Ask Lineform commands. `AGENTS.md` keeps one line
per command; read this file before running, scheduling or changing one.

## Ingest (`api/`, each runnable standalone)

- Matches: `python -m app.ingest.livetennis --days-back 1 --days-ahead 1`
  - A `Skipped livetennis:...` warning means the feed may have named the wrong real
    player, so nothing was stored. The rules and the reviewed names are in
    `app/core/tennis_identity.py`. If the id clash is only a new spelling, add it to
    `KNOWN_NAME_NORM_ALIASES` in `app/core/tennis_names.py`, which odds matching
    reads too.
- Odds: `python -m app.ingest.odds_api --hours-ahead 4` (Odds-API.io DraftKings
  and FanDuel; both send tennis moneylines only on the free plan, checked on
  2026-10-27 and 2026-10-28, and DraftKings never stored a tennis total. No
  game-spread lines are stored after Bet365 went paid on 2026-10-26; totals
  come from `tennis_totals` below. Stops before any odds batch once the shared
  quota is at `--min-requests-remaining`, or when the balance header is
  missing, unreadable or outside 0-100, the same rule as NFL and NHL)
- **Odds-API.io quota** (tennis, NFL and NHL share one key): 100 requests a
  window. The window was an hour through December 2026; the 23a spec records a
  change to 100 a day from 2027-01-05, which the provider's public docs did not
  confirm on 2026-12-21. NFL and NHL stop at 40 left
  (`TEAM_SPORT_REQUEST_FLOOR`) so tennis, whose odds go stale after 6 hours,
  keeps the rest; tennis stops at 5.
  - **Which window applies:** a tennis run with upcoming matches logs `limit`
    and `reset` after `/events`. A reset more than an hour away means a daily
    window.
  - **If 100 a day is too tight** (repeated `stopped_at_floor` or `http_429`):
    move `nfl-odds-io.yml` and `nhl-odds.yml` to every 6 hours. That caps them
    at about 28 requests a day and leaves 72 for tennis, enough for six of its
    busiest runs (11 each), at the cost of fewer line-movement snapshots. It
    needs its own yes.
- Second-book test: `python -m app.ingest.tennis_book_check [--spend]`
  (`docs/tennis-second-book-plan.md`). Without `--spend` it sends nothing and
  prints the slate size and saved days. `--spend` sends 4 Odds-API.io requests,
  5 on the first day, and needs a separate yes each day. It refuses a slate with
  under 40 Challenger matches, a window that overlaps the first, a third day,
  and a second run at once. Run both days from the same checkout. Counts are saved to
  `api/data/tennis-second-book/`; the account's book selection never changes
- Tennis market inventory: `python -m app.ingest.odds_api --inventory-only
  [--inventory-within-hours 6] [--min-requests-remaining 20]
  [--inventory-output PATH]` (16c, 48d1; read-only, writes Markdown only.
  Costs two Odds-API.io requests from the shared quota: one `/events`,
  one `/odds/multi` for up to 10 events. With `--inventory-within-hours N` it
  sends the ATP and WTA main-tour singles starting soonest within N hours and
  adds one line per event with each book's market names; without it, the
  first 10 listed ids, mostly days out. Skips the odds request when `/events`
  leaves the quota at or under `--min-requests-remaining`, or unreadable. The
  default output overwrites `docs/odds-market-inventory.md`, so pass `--inventory-output`
  for a probe)
- Tennis total games: `python -m app.ingest.tennis_totals [--hours-ahead 24]
  [--min-credits 150] [--dry-run]` (48b; The Odds API. Free `/sports` and
  `/events` calls keep the active `tennis_*` keys with a stored upcoming
  match, then one `/odds` call per kept key for `totals` from Pinnacle,
  Marathonbet, Betsson, NordicBet, 1xBet and Coolbet, 1 credit each, usually
  1 to 4 a day. Stores one `match_odds` `total_games` row per match from the
  first of those books that prices it, over in `p1_odds`. ATP and WTA
  tour-level events only: Challenger and WTA 125 have no keys, so their props
  keep `no_market_total`. Stops below 150 credits, above NBA's 100, so tennis
  goes quiet first in a heavy month. `--dry-run` writes nothing but still
  spends the credits. `tennis-totals.yml` runs it daily at 12:45 UTC)
- Props: `python -m app.ingest.prizepicks` (exits 75 when PrizePicks still
  rate-limits the catalog or every tennis league; `tennis-prop-lines.yml` runs
  it at 13:00 and 19:45 UTC; only the 19:45 run follows with `prop_snapshots`,
  since a snapshot is frozen and the 13:30 one needs that day's predictions)
- NFL schedule + player stats: `python -m app.ingest.nflverse --season 2024`
- NFL props: `python -m app.ingest.prizepicks_nfl` (add `--relink` to re-resolve
  stored lines to players and games without spending a provider request)
- NFL game odds: `python -m app.ingest.nfl_odds --days-ahead 14` (add `--dry-run`
  to report matched and stored market counts without database writes; the dry
  run still spends the paid `/odds` call). With no upcoming game it makes no
  provider call, and it skips `/odds` unless the free `/sports` balance is at
  least `--min-requests-remaining` (default 5).
- NFL ESPN injury statuses: `python -m app.ingest.nfl_espn_injuries [--dry-run]`
  (ESPN keyless feed, free; needs migration `0055`). Stores the current week's
  Out, Doubtful and Questionable statuses, mapped to players through the
  `espn_id` column of the nflverse weekly roster file, never by name. Readers
  show the more severe of this and the nflverse report, so ESPN downgrades a
  player but never clears one. Display only. Offensive linemen and long snappers
  often have no `espn_id` in nflverse and are reported as unmapped. A failed or
  empty fetch leaves the stored week alone. The dry run reads the current week
  and writes nothing. Run by `nfl-prop-odds.yml` and `nfl-weather.yml`, each
  before its slate snapshot.
- NFL depth charts: `python -m app.ingest.nflverse_depth_charts [--season 2024] [--dry-run]`.
  The header picks the parser: 2025 on is ESPN's daily snapshot layout (about
  50 MB, reduced to the last pre-game snapshot per team-week); 2024 is the older
  weekly layout (about 3.4 MB), loaded once for 70b, where `snapshot_at` is the
  team's game date at 00:00 UTC because the file has no timestamp. The import
  holds its database session across the download, so Neon can drop a slow run;
  rerun it. The dry run reads the stored schedule and writes nothing.
- NFL depth and Out coverage (70b1): `python -m app.backtest.nfl_depth_coverage
  [--seasons 2024,2025]`. Read-only counts per season: team-weeks charted, those
  with a QB1/RB1/WR1/TE1, Out players with a chart row that week, and Out
  starters with a charted rank-2 teammate (the cases a usage shift can act on).
  Reads no projection or result, so it spends no holdout.
- NFL usage-shift counts (70b2): `python -m app.backtest.nfl_usage_shift_counts
  --transfer T --min-own-volume M --max-multiplier X`. Loads 2024's replay rows
  (the development season) and prints, per shifted market (rushing yards and
  attempts, receiving yards, receptions): RB/WR/TE rows, rows a usage shift
  would change, the multiplier's median and range, and receivers left at 1.0
  for too little own volume; then how many Out players gave volume and how
  many were missed (`not_fresh`, `no_chart_row`). All three parameters are
  required, with no defaults: 70b3 pre-registers the values. It prints no
  projection, error or actual value, and refuses any `--season` but 2024, since
  2025 is the holdout. Slow: it replays 18 weeks through the slate query.
- NFL usage-shift backtest (70b3): `python -m app.backtest.nfl_usage_shift`
  scores production against `usage_shift_t05` and `usage_shift_t10` on 2024
  shifted rows only and prints each market's MAE at transfer 0, 0.5 and 1 with
  the pre-registered pick (rule in `a0941c32`: `min_own_volume` 2, cap 3,
  holdout minimum 60 shifted cases). `--count-only` prints rated and shifted
  rows per market with no projection, error or actual. `--season 2025
  --holdout` scored the committed pick once on 2026-11-22: rushing attempts,
  receiving yards and receptions all `insufficient` (13, 49 and 49 cases), with
  receiving MAE 17-22% worse. That read is spent; do not run it again. Every
  other season is refused. Slow: about 15 minutes per run.
- NFL ranking snapshots: `python -m app.ingest.nfl_ranking_snapshot
  [--season 2026] [--dry-run]` (stores all three `/nfl/model/ranking` versions
  in `report_snapshots` as `nfl_model_ranking_<version>`; run by the Tuesday
  `nfl-ingest.yml`; a real run writes to the shared database, the dry run
  writes nothing)
- ELO: `python -m app.ingest.elo --web`
- Player stats: `python -m app.ingest.player_stats --today-only`
- TennisMyLife box scores: `python -m app.ingest.tennismylife [--days-back 21]
  [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--dry-run]` (tracked players only, men labelled `ATP`
  or `CHALLENGER`; the daily run looks back 21 days, so newly matched players
  need one `--since` run for older matches; TennisAbstract
  remains authoritative, and TennisMyLife fills display gaps without changing
  grading or model inputs). In January, a current-year file the provider has
  not published yet is skipped with a warning, here and in the candidate ELO;
  any other missing file fails the run. A file without the expected columns
  also fails the run, after the readable files are stored
  - **Serve points (80, migration `0063`):** serve points, first serves in, and points won on
    first and second serve are stored together or left empty, never as zero. A
    total of 0 in the source means not recorded, and one above 32,767 would not
    fit the column, so both are stored empty. A file without those columns
    only warns, because a failed run also blocks the candidate ELO.
  - `--until` is the last tournament start date, included, with no end by default:
    qualifying is played before its event's start date. Each file's SHA-256 is
    logged, so two runs can be shown to have read the same files.
  - Read serve points only through `get_serve_points` in
    `app/repositories/player_match_stats.py`. The shared join prefers the
    TennisAbstract row, which has none. Stored copies of one box score that
    disagree on serve points return nothing.
- Candidate tennis ELO: `python -m app.ingest.tennis_elo` (dry run by
  default; `--write` stores an isolated, immutable current-UTC-day roster;
  `--manifest <path>` reuses reviewed cached inputs). Runs after the 11:00 UTC
  TennisMyLife job, with a separate `tennis-elo` dispatch choice. **Men's
  Challenger forecasts serve these ratings**, from the newest daily run, so a
  stopped job leaves them ageing until `tennis challenger elo` alerts. When an ongoing file's copy
  of a match differs from the annual file only in event date or tournament name,
  the annual copy is kept and counted in a warning; any other difference stops
  the run.
- Tennis ELO shadow freeze: `python -m app.ingest.tennis_elo_comparison`
  (dry run by default; `--write` requires reviewed activation and the first
  full UTC day; `--cycle <aware-ISO-time>` retries an immutable cycle).
  **v5 is closed** and never started: its ATP and WTA incumbent was
  TennisAbstract's ELO, which those tours no longer serve. Its pins are left as
  they were, so a run stops with "inputs changed"; the scheduled job skips it.
  `--scheduled` skips inactive/partial-first-day experiments cleanly; it runs
  after the 13:30 UTC predictions and existing prop snapshots, or by the
  `tennis-elo-comparison` dispatch choice. `--check-snapshot` only validates
  today's complete roster and original cached files. The jobs share an exact
  UTC-day/pinned-implementation Actions cache. Missing or invalid originals
  freeze no pairs; active cycles retain eligible attempts for coverage. Never
  substitute newly downloaded files for the originals of a stored daily roster.
- Tennis ELO report: `python -m app.backtest.tennis_elo --count` (default,
  no winners or losses loaded). `--score --group ATP|WTA|ATP_CHALLENGER`
  requires a separate once-only scoring approval after the sample matures.
  Preserve `api/data/tennismylife-elo/reports/` with the experiment evidence:
  its locked sample/report artifacts prevent repeating the test. No workflow
  scores or activates the experiment automatically.
- PrizePicks projection snapshots: `python -m app.ingest.prop_snapshots
  [--dry-run]` (after predictions; safe to re-run, a stored prop row is
  skipped). Each eligible line is stored twice: the page's `props-v3` row and
  the match simulation's `props-v4` shadow row (48c), never shown or picked
  until 48e adopts a slice. `--dry-run` builds both and prints counts per
  version without inserting.
- Tennis forward prop check (48e): `python -m app.backtest.tennis_prop_check
  [--version props-v3] [--as-of YYYY-MM-DD]`. Read-only. Applies the rule
  pre-registered in `app/core/tennis_prop_check.py` (`tennis-props-check-v1`)
  to one projection version's settled snapshots, never pooling versions. A
  slice is stat, tour, anchor (book total of 17+ games or model), payout and
  side; it reads adopt only when its fixed 200-pick, 4-week sample clears
  break-even by 3 SE, and a reject is final for that version. Undecided slices
  print size only, no running hit rate. The first real run needs a separate
  yes in chat; changing a rule constant means a new rule name and sample. The
  book anchor means a stored line of 17+, not that `props-v3` used it: when the
  average the line implies is under 17, v3 uses the model's match length. The
  snapshot's `projection_inputs.projection_source` records which one it used.
- Tennis shrinkage diagnostic (66a): `python -m app.backtest.tennis_shrink_diagnostic
  --live | --history [--data-dir DIR]`. Read-only exploration, never a verdict.
  `--live` replays `ensemble-v3` on settled live matches that never had a v3
  prediction; `--history` applies v3 to the Valuebetennis Pinnacle open, 2023
  to 2026-09-30 (the CSVs live in the main checkout's `api/data/valuebetennis`).
  Both print log loss and CLV by ensemble-market gap bucket and score the
  frozen `shrink-v1` rule; neither may retune it. Run once each for 66a.
- Tennis shrinkage forward check (66a): `python -m app.backtest.tennis_shrink_check
  [--as-of YYYY-MM-DD] [--score --slice ATP+WTA|CHALLENGER]`. Read-only.
  `tennis-shrink-check-v1`, pre-registered in `app/core/tennis_shrink.py`
  (commit `5d99a7f0`): the `shrink-v1` shadow (at a 3+ point gap to the
  market, keep half the gap) is stored in `prediction_shadows` beside each
  prediction with a market price by the predictions job (daily and after each
  odds update). The default prints counts only (coverage, affected matches,
  days, status) and reads no result. `--score` refuses until a slice has 400 affected settled matches on
  30 UTC days with 98% coverage, then locks that sample once and adopts only
  if the shadow beats the served model by more than 2 SE; `keep served` is
  final for `shrink-v1`. Each slice pins its served version (`ATP+WTA`
  `ensemble-v4+logit-v1`, `CHALLENGER` `ensemble-v5+lgbm-none`); a version
  change interrupts the slice, except `ensemble-v6` Challenger rows, which are
  ignored. ATP+WTA restarted with the logistic model (76a, amendment A3) and
  with our own ELO (A4), and Challenger with its TennisMyLife ratings (A5).
  Each starts the first full UTC day after its pinned version's first shadow. The first `--score` run per slice needs a
  separate yes in chat. Needs migration `0054`.
- WTA market-only check: `python -m app.backtest.tennis_wta_market_check
  [--as-of YYYY-MM-DD] [--score]`. Read-only on the database.
  `wta-market-only-check-v1`, pre-registered in
  `app/core/tennis_wta_market_check.py` (plan:
  `docs/tennis-wta-market-only-plan.md`), decides whether WTA matches with odds
  show the market price alone. The default prints counts only. Counting starts
  2027-01-01 UTC. `--score` refuses until 1,200
  matches on 30 UTC days have settled, runs **once, ever**, needs a separate yes
  in chat, and creates `api/data/tennis-wta-market/score.txt` before it reads
  a winner, for the locked matches only. Commit that file: its presence refuses
  a second run. Never delete it to retry a run that failed. A new served WTA
  version ends the check with no verdict.
- ELO weight study: `python -m app.backtest.tennis_elo_weight_study [--fit]
  [--data-dir DIR]`. Refits 26d's blend on 2023-2025 to explain ELO's negative
  weight (`docs/tennis-elo-weight-study-plan.md`). Offline. The default prints counts
  and checks the 2022 weights; `--fit` runs once, needs a separate yes, and no
  weight it finds may be served. It never opens the 2026 file.
- ELO price check, stage 1: `python -m app.backtest.tennis_elo_price_check [--fit]
  [--data-dir DIR]`. Asks whether ELO adds anything to Pinnacle's opening price on
  2023-2025, choosing matches by that price (`docs/tennis-elo-price-check-plan.md`).
  Offline. The default prints counts; `--fit` runs once, needs a separate yes, and no
  weight it finds may be served.
- Match length fit: `python -m app.backtest.tennis_match_length --fit
  [--data-dir DIR]`. No database or network: it reads the stored 2022
  Valuebetennis and TennisMyLife files (about 3 minutes) and never opens 2021,
  the reserved test season. Plan and result: `docs/tennis-match-length-plan.md`.
- Match length 2021 test: `python -m app.backtest.tennis_match_length_check
  [--rehearse | --score] [--data-dir DIR]`. No database or network. The default
  checks the stored files without reading a score, and `--rehearse` runs the
  same steps on 2022. `--score` is **spent**: it ran once on 2026-12-31 with
  verdict **FAIL** (WTA games bias past its limit), and the committed
  `api/data/tennis-match-length/score.txt` refuses a second run. Never delete
  it. No match-length correction is adopted.
- Own ELO check: `python -m app.backtest.tennis_own_elo_check [--score]`.
  Read-only on the database. `tennis-own-elo-check-v1`, pre-registered in
  `app/core/tennis_own_elo_check.py` (plan: `docs/tennis-own-elo-plan.md`),
  decides whether our computed ELO replaces TennisAbstract's in predictions.
  The default prints counts only. `--score` runs **once, ever**, needs a
  separate yes in chat, and saves its report to
  `api/data/tennis-own-elo/score.txt` before printing it; commit that file,
  because its presence is what refuses a second run.
- Challenger ELO check: `python -m app.backtest.tennis_challenger_elo_check
  [--score]`. Read-only on the database; each run downloads the free
  TennisMyLife files. `tennis-challenger-elo-check-v1`, pre-registered in
  `app/core/tennis_challenger_elo_check.py` (plan:
  `docs/challenger-elo-plan.md`), decides whether TennisMyLife ELO replaces
  TennisAbstract's for men's Challenger. The default prints counts only.
  `--score` runs **once, ever**, needs a separate yes in chat, and saves
  `api/data/tennis-challenger-elo/score.txt`; commit it, because its presence
  refuses a second run.
- Tennis model comparison (75): `python -m app.backtest.tennis_model_comparison
  [--count | --count-unpriced | --dev-a | --dev-b | --verdict-a | --verdict-b]
  [--data-dir DIR] [--export CSV]`. Offline; it never changes what is served.
  Rules are pre-registered in `app/core/tennis_model_comparison.py` (commit
  `b55d6137`). **Both 2026 runs are spent (2026-12-25). Never rerun them, even
  from a checkout without the saved `verdict-*.txt` files;** a new idea needs its
  own pre-registration and newer matches.
  - **No price (Study A), n = 8,048:** logistic regression was as good as the
    LightGBM recipe (-0.0007 +/- 0.0007 log loss, margin 0.005). Both beat ELO
    alone, by 0.0193 and 0.0186. Follow-up: 76a replaces LightGBM with logistic for
    matches with no odds. Not shown: that logistic is better, or
    how the served v6 files compare, since both arms were refitted without
    rankings.
  - **Against the close (Study B), n = 2,625:** LightGBM starting from the
    Pinnacle close was not shown to beat it (-0.0007 +/- 0.0006, needing 2.24
    SE). A small edge is not ruled out. The logistic version failed in
    development and was not scored.
  - **Read before:** 2023 to 2025 was already spent by 26c, 26d and 66a, and 66a
    had read 2026 matches through 2026-09-30. A 2026 pass makes a candidate, not
    an adoption.
  - **Data:** a `train_model.py --export-only` CSV from the app database (read
    only) and the Valuebetennis files 26c uses (CC BY 4.0). `--count-unpriced`
    reads the database; the other modes read files.
- **Served tennis model (76a):** ATP and WTA serve `ensemble-v4+logit-v1`, a
  logistic regression in `api/models/logit_tennis_v1_{atp,wta}.json`. It has a
  say only when a match has no price. A missing or refused file, or a player with
  no computed ELO, gives no model number; it never falls back to LightGBM. The
  LightGBM package and v4 to v6 files stay in the repo until 76b.
  - `python -m app.backtest.tennis_logit_fit --export CSV --through DATE [--write]`
    fits both tours from an
    `--export-only` CSV. Offline. A refit that changes the served files is a new
    version name, and it interrupts the ELO experiment and the 66a check.
  - `python -m app.backtest.tennis_input_check [--save-read FILE | --from-read FILE]`
    compares served and training inputs. Reads the database unless `--from-read`.
- **Served tennis ELO:** `app/services/tennis/served_elo.py` is the one place that
  picks the source. It never mixes two in one match, and each has its own version
  of the same blend:
  - `ensemble-v4`, ATP and WTA: our computed ELO (`app/ml/elo_history.py`). A player
    with no computed rating reads as missing ELO.
  - `ensemble-v5`, men's Challenger: the newest daily TennisMyLife ratings, when both
    players' rest on 10 or more matches. That count replaces stored results in the
    under-10 ELO gate, as the check scored it.
  - `ensemble-v6`, other Challenger matches, women's 125 included: the market alone
    when priced; else TennisAbstract's list, and no win chance once it is more than
    62 days old.
- **Tennis rankings are not point in time before late August 2026.** `matches`
  holds a later ranking for older matches, so `d_rank_log` leaks results into any
  model trained or tested on them. The v6 models that 76a replaced were trained with it.
- `train_model.py --export-only` counts a match that two feeds both stored once:
  same players, starts within 12 hours, the copy with a finished score kept.
- Tennis coverage report (79): `python -m app.ingest.tennis_coverage --start
  YYYY-MM-DD --end YYYY-MM-DD [--cutoff ISO-TIME] [--json PATH]`. Read-only, in
  one database transaction that refuses writes. No provider request, winner,
  score or settled prop. Prints tables and, with `--json`, also writes the same
  numbers to a local file. Both dates are whole UTC days and included.
  - **Denominator:** distinct singles that start in the window and by the
    cutoff, as ATP, WTA, Challenger and WTA 125. Stored copies of a match count
    once. Cancelled and not yet started matches are left out and counted, and
    any other tour prints as `UNCLASSIFIED`.
  - **Before the start:** a linked odds event, a two-sided moneyline from one
    book, a forecast, both players' 52-week stats, and a PrizePicks line.
    Each is covered, missing or unknown. Prop lines are counted once per player,
    match, stat, payout and line, and never split by stat, so the report
    cannot show the registered ace and total-games counts early.
  - **Unknown** means a row exists but its stored time cannot show it was there
    before the start. Rolling stats and same-day prop refreshes overwrite their
    times, so those need a forecast or prop projection frozen before the start.
    Expect high unknown counts for past matches, above all Challenger.
  - **After the match:** box scores for both players, over completed matches.
    They are linked by opponent and date, never by result or score, so the
    count can differ from what grading joins.
  - **Limits:** pulled PrizePicks lines are deleted and count as missing, and so
    does an odds event that gave no price. Only the latest start, status and tour
    are kept, so a past `--cutoff` cannot undo later changes to them. Covered
    does not mean fresh. The report prints the full list.
  - **Repeatable:** the cutoff defaults to now and is printed. Pass it back to
    get the same output from the same stored data.
- Tennis serve-point coverage (80): `python -m app.ingest.tennis_serve_coverage
  --start YYYY-MM-DD --end YYYY-MM-DD [--cutoff ISO-TIME] [--json PATH]
  [--check-sources]`. Read-only, in one transaction that refuses writes. Counts
  completed singles by tour where both players have a box score from any source,
  a TennisMyLife box score, and serve points, with item 79's matches, tours and
  name-and-date linking.
  - **Fingerprint:** row count and a hash of the stored values per source, for box
    scores dated in the window, without `fetched_at`. To compare two loads, give
    the report the same dates as `--since` and `--until`. Equal hashes prove the
    stored values only; `tests/postgres/test_tennis_serve_points.py` proves that
    grading and projection outputs do not move.
  - **`--check-sources`** reads winners and scores to link rows, and prints counts
    only. Every stored serve point that links by name and date must come back from
    `get_serve_points`, unless the shared join refuses the row (counted by
    reason), and the shared join must still return TennisAbstract where it has
    stats. The row and source are checked, not only the values. Any miss is
    `FAIL`. A pass needs at least one player-match that proves both. None, or a tour whose eligible rows
    were all refused, is `INSUFFICIENT EVIDENCE`. Both exit 1. Players with
    several rows that could be theirs are counted as not judged.
  - **After a `--since` reload** every refreshed box score has a new `fetched_at`,
    so either report run with an older cutoff calls those rows unknown.
- Tennis prop adoption (48g): `python -m app.ingest.tennis_prop_adoption
  [--version props-v3] [--as-of YYYY-MM-DD] [--dry-run]`. Runs the 48e check
  the same way and stores only the adopted slice keys and counts (no hit
  rates) in `report_snapshots` as `tennis_prop_adoption:<version>`, season 0.
  `/tennis/props/prizepicks` and `/tennis/props/board` (one shared build) read
  the row for the version the board shows
  (`PROJECTION_VERSION`, `props-v3`) and rank and color only lines whose
  slice it adopts; a missing, malformed or other-version row means nothing is
  adopted and the board stays gray (never a 503). Every run, dry run included,
  reads settled outcomes, so the first one needs a separate yes in chat. Runs
  by hand from Actions (`tennis-prop-adoption.yml`, dry run by default); no
  schedule yet.
- Tennis model page reports: `python -m app.ingest.tennis_model_snapshot
  [--dry-run]` (stores the three `/tennis/model/*` responses in
  `report_snapshots` as `tennis_model_predictions:<version>`,
  `tennis_model_prizepicks_lines` and `tennis_model_prop_tiers:<version>`,
  season 0; run daily by `tennis-box-scores.yml` after the box scores; a
  report that fails keeps its stored copy and the run exits 1)
- NBA schedule + box scores: `python -m app.ingest.hoopr_nba [--season 2025]
  [--days-back 3] [--dry-run]` (no `--season`: the season in progress, whole
  schedule plus box scores from the last 3 days; `--season` backfills it all)
- NBA preseason: `python -m app.ingest.espn_nba_preseason [--start YYYY-MM-DD]
  [--end YYYY-MM-DD] [--dry-run]` (ESPN site API; default Oct 1 to today + 14;
  stored as `game_type = 'PRE'`, never used by baselines or grading)
- NBA props: `python -m app.ingest.prizepicks_nba [--dry-run]` (full-game
  lines, every market line-only until 20g; add `--relink` to re-resolve stored
  lines to players and games without a provider request)
- NBA injuries: `python -m app.ingest.nba_injuries [--dry-run]` (ESPN keyless
  display snapshots; dry run fetches and reads player IDs without writing).
  Migration `0048` must be applied manually before real writes/API reads.
  `nba-injuries.yml` refreshes every two hours at minute 43 UTC, October-June,
  independently of PrizePicks. Six-hour freshness and historical pre-tip
  selection remain visible. See `docs/nba-injuries.md` for operational limits.
- NBA game odds: `python -m app.ingest.nba_odds [--days-ahead 2]
  [--min-credits 100] [--dry-run]` (3 The Odds API credits a run, dry run
  included; skips the paid call below the credit floor or with no game in the
  window)
- NBA ranking snapshot: `python -m app.ingest.nba_ranking_snapshot
  [--season N] [--dry-run]` (stores `/nba/model/ranking` as
  `nba_model_ranking`; no `--season` means the season the page shows by
  default; run by the daily `nba-ingest.yml` after its ranking check)
- NHL schedule + box scores: `python -m app.ingest.nhl_api [--season 2025]
  [--days-back 3] [--dry-run]` (no `--season`: the season in progress, whole
  REG/PST schedule plus box scores from 3 days ago through today;
  `--season` backfills it all, 2023-24 onward). Migration `0049` is applied
  to the shared database. `nhl-ingest.yml` runs at 09:45 UTC, September-June.
  NHL API reachability from GitHub Actions remains unverified until its
  first post-push run.
- NHL props: `python -m app.ingest.prizepicks_nhl [--dry-run]` (full-game
  PrizePicks lines, every market line-only; add `--relink` to repair stored
  player/game links without a provider request). Time On Ice lines stay in
  provider minutes; NHL box scores store seconds. `nhl-prop-lines.yml` is
  configured for 14:37, 18:22 and 21:27 UTC daily, September-June, with manual
  dispatch; rate-limit exhaustion exits 75. `nhl-ingest.yml` relinks after
  the daily schedule/box-score load. A local snapshot stored 941 lines with
  all player/game links resolved; both subsequent relinks changed zero rows.
  GitHub registration and runner acceptance remain unverified until an
  approved push and actual run.
- NHL frozen predictions (56c4): `python -m app.ingest.nhl_prop_predictions
  [--dry-run]`. For the current regular-season week it freezes, for every
  linked full-game line not yet at puck drop (all 12 markets, every odds
  type), the `nhl-reference-v1` projection and, in the four shown markets,
  `nhl-pover-v1` P(over), into `sport_prop_predictions`. Gated lines freeze
  with a null projection and their flag. Reads stored goalie and injury
  context only. Safe to re-run (a line already stored for its versions is
  skipped). It runs as a step of `nhl-prop-lines.yml` after the snapshot and
  talks to the database directly, never the hosted API. Playoff games have no
  week and are not frozen.
- NHL ranking snapshot: `python -m app.ingest.nhl_ranking_snapshot
  [--season N] [--dry-run]` (stores `/nhl/model/ranking` as
  `nhl_model_ranking`; no `--season` means the season the page shows by
  default; run by the daily `nhl-ingest.yml` after its ranking check)
- NHL game odds: `python -m app.ingest.nhl_odds_io [--days-ahead 2]
  [--min-requests-remaining 40] [--dry-run]` (DraftKings and FanDuel full-game
  moneyline with OT/SO, +/-1.5 puck line and total, per-book de-vigged, stored
  under `sport='nhl'`, `provider='odds_api_io'`). Dry run spends quota requests
  but makes no inserts or commits; no eligible games means no provider calls.
  The default floor is 40 requests of the quota shared with tennis/NFL;
  no The Odds API credits are spent. `nhl-odds.yml` runs every three hours at
  minute 40 UTC, September-June, with manual dispatch and serialized runs.
  Two local write runs appended 84 snapshots each; read-back checked all 168,
  and a following dry run left counts and row hashes unchanged. Prior
  snapshots are never updated. GitHub registration, runner acceptance
  and deployment remain unverified pending an approved push and actual run.
  See `docs/nhl-odds.md` for contracts, failure handling and freshness limits.
- NHL injuries and starting goalies:
  `python -m app.ingest.nhl_context [--dry-run] [--date YYYY-MM-DD]`
  (ESPN keyless reports; default goalies cover Eastern today/tomorrow;
  injuries are always current, even with `--date`). Dry run reads existing
  candidates with read-only transactions and needs no context tables. Omitting
  `--dry-run` writes immutable batches with independent per-feed commits.
  Migration `0050` is prepared but unapplied by this work; nonempty NHL
  slate/game reads require it and return an explicit 503 if tables are absent.
  `nhl-context.yml` proposes hourly minute 17 UTC, September-June, plus manual
  dispatch, with serialized runs and only DATABASE_URL. Real snapshot writes,
  PostgreSQL read acceptance, GitHub registration/runner acceptance and
  deployment remain pending. Display is gray context only; no model or picks
  change. See `docs/nhl-context.md` for activation order and verification limits.
- NHL projection backtest (56b):
  `python -m app.backtest.nhl_projections [--season 2024] [--arms reference,last_10]`.
  Read-only replay of box scores game by game under the rule pre-registered in
  commit `237c2bcc01caf68495c88982eedd4cdbf57da2a0`; the default is the 2024-25
  development season (about 17 s). Only 2024-25 runs without `--holdout`; the CLI
  refuses every other season (2025-26 is the holdout and 2026-27's window reads it)
  and `--holdout` needs a separate yes in chat. Backtest only: nothing
  is served or stored.
- NHL opposing-goalie arms (67a):
  `python -m app.backtest.nhl_projections --arms reference,opp_goalie_b05,opp_goalie_b10`.
  Scales the reference projection in Shots on Goal, Points, Goals, Assists and
  Power Play Points by the opposing starter's shrunk save percentage against the
  league's, under the rule pre-registered in commit
  `2a74cfbfbdfb2a5c828f2251fbbbf4a4371689be`; the report adds a missing-starter
  count and the per-market exponent pick (about 100 s). The 2024-25 run picked
  `beta = 0` in all five markets (`OPP_GOALIE_BETA_BY_MARKET`), so there is no
  `opp_goalie` arm and no holdout candidate; the 2025-26 holdout was not read for
  this input. A different metric or input ships as a new version under its own
  pre-registration, never as a retune of `nhl-opp-goalie-v1`.
- Soccer fixtures and results (23b): `python -m app.ingest.espn_soccer
  [--season 2026] [--competition eng.1] [--dry-run]`. ESPN's keyless site
  API, one scoreboard call per league per month (July to June), paced one a
  second: about 60 calls and 70 seconds a run. No `--season` reloads the
  whole season in progress (the start year, rolling over on 1 July), so a
  re-dated postponement lands wherever it moves. A league that still fails
  after retries (403, 429, 5xx, network) fails the run and nothing is
  written, since a missing league could hold week 1; `--competition` is for
  dry runs only for the same reason. The dry run calls only ESPN. Stores the
  90-minute result for `final`; `scheduled`, `postponed`, `canceled` and
  `abandoned` keep no score, and an unknown ESPN status is stored as
  `scheduled` without a score and counted. Migration `0060` is applied;
  2021-22 through 2026-27 are backfilled (10,660 matches, 2026-12-02).
  `soccer-ingest.yml` runs daily at 08:15 UTC, year-round, with backup
  slots at 14:15 and 20:15 because GitHub skips many scheduled runs; it
  registers only after a push. ESPN never closed five played La Liga
  2022-23 matches (11 to 15 February 2023), so they stay `scheduled`.
  - **MLS (23g1):** `--group mls` loads ESPN `usa.1` alone, with its own
    season rule and its own week 1. `season` is ESPN's `season.year`, the
    calendar year for MLS (2026 = the 2026 season), and `--season` takes that
    year. One call per month, January to December (12 calls); the 2027 Sprint
    Season stops at June (6 calls), because MLS switches to a summer-to-spring
    calendar from July 2027 and ESPN's season year for 2027-28 is unknown.
    From 1 July 2027 every MLS run exits 1, an explicit `--season` and a dry
    run included, until a follow-up sets that rule. Only `regular-season` and
    `sprint-season` events are kept
    (an allow-list): play-offs, MLS Cup and the All-Star game are skipped,
    because play-off penalty finals (`STATUS_FINAL_PEN`) would otherwise be
    stored as `scheduled`. ESPN filed the 2026 All-Star game under
    `regular-season`, so MLS runs also skip any event with an `All-Star` team
    name (`all_star_game` in the summary); European runs do not. `soccer-ingest.yml` runs it as a second step after
    the European one.
- Soccer three-way odds (23c): `python -m app.ingest.pinnodds_soccer
  [--days-ahead 14] [--dry-run]`. Pinnacle's full-time home, draw and away
  price from pinnodds' prematch board, de-vigged, into `sport_game_odds` as
  `moneyline_3way` (provider `pinnodds`, book `pinnacle`) for every scheduled
  league match in the window.
  - **Quota:** one request a run, the dry run included; it makes none when no
    game is in the window. The trial key (`PINNODDS_API_KEY`) allows 100 a day,
    100 an hour and 20 a minute, shared with the tennis probe, and sends no
    remaining-count header. `soccer-odds.yml` runs every 6 hours at :35, with
    backup slots 3 hours later because GitHub skips scheduled runs, so at most
    8 a day; it registers only after a push and needs the `PINNODDS_API_KEY`
    repository secret.
  - **No retry.** A 429 writes nothing and exits 75 (the job fails, so it
    shows in Actions); any other failure is reduced to a category
    (`http_<code>`, `network_error`, `invalid_json`, `invalid_payload`),
    writes nothing and exits 1.
  - **Matching:** names through `app/core/soccer_names.py` (ESPN,
    football-data.co.uk and pinnodds spellings), same league, same home and
    away, kick-off within 6 hours. An unmapped name is logged and counted;
    add the spelling to the map with a test. A reversed fixture is never
    stored flipped.
  - **Window:** 14 days by default, because Pinnacle prices the next round
    about two weeks out; a shorter window stops writes across an
    international break and trips the freshness check.
  - **Terms:** pinnodds forbids passing on the raw feed or bulk data. Store
    per-match prices only; no export, raw-odds endpoint or Ask Lineform tool
    returns them.
  - Migration `0061` is applied; the first real run stored 58 matches
    (2026-12-02).
- Soccer team-strength backtest (23e): `python -m app.backtest.soccer_team_strength
  --count | --develop | --score [--season 2023] [--holdout]`. Tests whether a
  goal-based team rating (`soccer-rating-v1`, a dynamic Poisson attack and
  defense rating) adds information to Pinnacle's de-vigged closing three-way
  price, blended through `outcome_blend.log_linear_pool`. Backtest only:
  nothing is stored or served, and soccer stays gray.
  - **Data:** `python -m app.backtest.soccer_closing_lines --download` fetches
    15 keyless football-data.co.uk files (five leagues, 2022-23 to 2024-25, one
    a second) into the gitignored `api/data/football-data/`; never commit or
    republish them. Results come from `sport_games` in a read-only session,
    from 2021-22 (the history floor) on. No API quota is spent.
  - **Modes:** `--count` prints closing coverage and the join to stored games
    (counts only); `--develop` scores the 108-point rating grid on 2022-23 and
    2023-24, fits the blend weights and applies the development gate (about
    12 s); `--score` scores the frozen blend, and `--holdout` (2024 only) was
    meant to be read once.
  - **Result (2026-12-02):** rule pre-registered in
    `632f6574c742fe4afff7415c0b221ad0d00d0d0d`, pick and weights frozen in
    `9c585c6ca87b4f79a9521de5cdf657a33920613c`. The fitted rating weight was
    -0.1114 (SE 0.1028), so the development gate failed: verdict `no
    candidate`. The 2024-25 holdout was never read, 2025-26 stays reserved,
    and `--score` now refuses. A new rating ships as a new version under its
    own pre-registration, never as a retune of `soccer-rating-v1`.
- Data freshness check (73): `python -m app.ingest.data_freshness [--markdown]`.
  Reads the newest write time of 29 feeds (tennis, NBA, NHL, NFL and soccer games,
  odds, each requested Odds-API.io book, prop lines, injuries and context, tennis ELO, and the stored report snapshots)
  inside a `SET TRANSACTION READ ONLY` session and compares each with its
  allowed age in `FEEDS` (`app/core/data_freshness.py`). It writes nothing and
  spends no API quota.
  - **Exit codes:** 0 when every active feed is fresh, 1 when any is stale or
    missing. A database error also exits non-zero.
  - **Active feeds:** a feed counts only with a game of its sport starting
    within 72 h either side of now, so off-seasons stay quiet. A tennis season
    ends in a few days of thin Challenger slates, so tennis odds and predictions
    also need at least 3 matches in the past 24 h, and prop lines at least 12.
    `tennis matches` keeps the 72 h window: a shorter one can hide a stopped
    ingest when GitHub skips the backup checks. It may therefore alert briefly
    after a season's last matches. NHL and NBA odds are judged only with a game
    starting in the next 20 h (NHL) or 24 h (NBA). Their jobs store only
    unstarted games about two days ahead, so a league break leaves nothing to
    write. The window is the job's reach minus the allowed age, so after a break
    the job gets that full age to write first. An outage during a break
    therefore alerts on the day games resume, not during it. NFL odds need a
    game in the next 132 h: their jobs store only regular-season games, so the
    feed goes quiet at the last Week 18 kickoff instead of alerting through the
    playoffs. Every Week 18 game is stored for Sunday until the league sets the
    times, and a shorter window would miss an outage early that week. An outage
    in the season's last day may go unreported. The other NFL feeds keep the
    72 h window, because their jobs still write after the last game. NBA preseason games count for
    every NBA feed except odds, whose job skips them. An empty PrizePicks tennis
    board on a busier slate still alerts (it happened 2026-12-07 and 12-08), so
    read the prop run's `Total props` before treating that alert as an outage.
  - **Books:** each book the tennis, NFL and NHL Odds-API.io jobs request has its
    own row with a 36 h limit, because a lost book leaves the sport's odds feed
    fresh. Tennis books need 12 matches in the past 24 h, NFL a game in the next
    132 h and NHL one in the next 12 h. A test fails when a requested book has no
    row. A book marked `known_lost` (DraftKings, gone since 2026-12-08) is listed
    as `known lost` without failing; drop the mark if it returns, or the row when
    the jobs stop requesting it.
  - **Schedule:** `data-freshness.yml` runs at 14:00 UTC daily, with backup
    slots at 18:07 and 22:07 because GitHub skips many scheduled runs, and
    writes the `--markdown` table to the run summary. The failed run's email is the alert.
  - **Allowed ages** are 1.25 x the longest gap between writes from 2026-11-17
    to 12-01, rounded up to an even hour. GitHub starts schedules late and
    skips some, so ages built from the cron gaps failed on healthy feeds. For
    a feed stored by upsert (games, report snapshots), measure its writer
    workflow's successful runs instead, since the table keeps only the latest
    time. Re-measure before tightening an age. Never widen one just to turn a
    real stop green.
  - **Tennis ELO** (`tennis challenger elo`) reads the date of the newest
    TennisMyLife ratings men's Challenger forecasts serve; three days is two
    missed daily runs. An alert means the `tennis-elo` job in
    `tennis-box-scores.yml` is failing or skipped. TennisAbstract's list is no
    longer watched: only Challenger matches without a good rating or a price read
    it, and `ensemble-v6` drops it by age.
  - **Not covered:** NFL ESPN injuries (the writer skips existing rows, so the
    time moves only weekly).
- Local daily job: `api\ingest_daily.bat`, run by the Windows scheduled task
  `Lineform ingest_daily`. A failed step does not stop the later ones. The log
  names each as `STEP FAILED <step> exit <code>`, ends with
  `Done with FAILED steps: ...`, and the job exits 1, which Task Scheduler shows
  as Last Run Result `0x1`. Windows sends no notification for it.
- **Team-sport game odds share two runners.** `nfl_odds`, `nba_odds`,
  `nfl_odds_io` and `nhl_odds_io` are thin wrappers: each keeps its flags,
  defaults and exit codes and passes a per-sport source to a runner.
  - `app/ingest/game_odds_the_odds_api.py` (The Odds API): a free `/sports`
    balance check, then one paid `/odds` call (`us` region, or Pinnacle alone
    with `--pinnacle`) only at or above the credit floor.
  - `app/ingest/game_odds_io.py` (Odds-API.io): one `/events` call plus one
    `/odds/multi` call per 10 matched games from the quota shared with tennis,
    never retried, stopping at the request floor; no request without an
    upcoming game.
  - Both write through `sport_game_odds.insert_snapshot`, which stores a row
    only while the game is scheduled, of an allowed type and unstarted (an NFL
    game with no kickoff time set yet counts as unstarted), and
    both reduce a failed request to a category (`http_429`, `network_error`)
    because the key is a query parameter.
  - **Adding a sport:** write a source in `app/services/<sport>/odds_source.py`
    (`TheOddsApiSource` or `OddsApiIoSource` in `app/services/game_odds.py`:
    sport code, provider sport or league keys, books, game types, a game loader
    and an event matcher; an Odds-API.io source also parses markets), a
    wrapper like `nba_odds.py` or `nhl_odds_io.py`, and a workflow. Markets
    are two-way: draws (soccer) wait for build-plan item 22.
  - `tests/test_game_odds_characterization.py` pins what each wrapper stores,
    counts and requests; add the new sport there, and regenerate its golden
    file (`GAME_ODDS_GOLDEN_UPDATE=1`) only for a change you mean to make.

## Ask Lineform (`api/`, 47)

- Tool preview: `python -m app.services.ask.preview <tool> key=value ...`
  (e.g. `get_top_props sport=nba limit=3`). Runs one tool against the local
  database and prints exactly what the model receives, or the one-line error
  it would get. Sports are `nba`, `nfl`, `nhl` and `tennis` (77 added NHL;
  `get_top_props` takes no `nfl`, `get_player` no `nba`). For NHL,
  `get_top_props` returns only the server's validated picks for the current
  board, and a started game with no stored result reads
  `started_score_not_loaded`. Arguments are `key=value` because Windows PowerShell strips the
  quotes from a JSON argument. Makes no Anthropic API call.
- Chat: `python -m app.services.ask.chat <question>` (quotes optional). Runs
  the full tool loop (`run_ask` in `app/services/ask/loop.py`) against the
  local database and the real API, printing tool status live, then the
  answer, stop, each tool call and token usage including cache reads. Needs
  `ANTHROPIC_API_KEY`; every run is a paid request. Never part of Verify or CI.
- Evals (47e): `python -m app.evals.ask --dry-run` validates
  `app/evals/ask_questions.json` and lists the cases (no API call);
  `python -m app.evals.ask --confirm-spend [--only id1,id2] [--out]` runs them
  through `run_ask` against the local database and the real API, one at a
  time, then prints PASS/FAIL/ERROR per case with failure reasons and
  ungrounded numbers, the pass count, tokens and estimated cost (47d's
  `estimate_cost_usd`). Every real run is paid and refuses without
  `--confirm-spend`; 36 cases cost about $0.02. `--out` writes results JSON
  (answers, no tool content) to `api/data/ask-evals/`, which is gitignored.
  Exit 0 only when every case passed, 1 otherwise, 2 on setup errors. Never
  part of Verify or CI. Case rules (`app/core/ask_eval.py`) describe the shape
  of a good answer, never today's values, because data is live; regex
  backslashes are doubled in the JSON. Ungrounded numbers are reported, never
  a failure (percentages of 0-1 rates land there).
- Retrieval evals (71d): `--file retrieval` runs
  `app/evals/ask_retrieval_questions.json` (16 cases: 10 answerable with an
  expected source and heading, 3 the docs do not cover, 3 live-data questions
  that must not search) instead of the 30. `--mode` picks what Claude gets:
  `tools` (default, today's six tools), `search` (adds `search_docs`; needs
  `VOYAGE_API_KEY`) or `full` (six tools with every doc section inlined in the
  system prompt, about 39,000 Claude input tokens as measured in the 2026-11-29 run, cached). Answerable cases also report
  in-loop recall@4 (an expected section in the first successful search, in
  `search` mode only) and citation (the answer names an expected source and
  heading); both sit beside the pass rule, never in it. The summary adds
  search calls, Voyage tokens and cost per question; `--out` files are named
  by file and mode.
  `--file retrieval --recall --confirm-spend [--out]` scores retrieval alone:
  the 10 answerable questions embedded in one Voyage request and searched
  read-only, with hit@1, hit@4 and distances; no Claude call.
- Retrieval corpus (71b): `python -m app.ingest.doc_chunks [--dry-run]`.
  Splits `CORPUS` (`app/core/doc_chunks.py`: `blueprint/context/findings.md`,
  `docs/audit-evidence.md`, `docs/ask-lineform-study-guide.md`,
  `docs/glossary.md`) at `##`/`###`
  headings into chunks of at most 3,000 characters, then embeds only new or
  changed chunks with Voyage `voyage-4` (1,024 dimensions,
  `input_type=document`) into `doc_chunks` and deletes chunks the corpus no
  longer produces; a rerun with no edits embeds nothing. `--dry-run` reads the
  table and prints the plan with no Voyage call. A missing corpus file stops
  the run before anything is deleted. Needs migration `0057` and
  `VOYAGE_API_KEY` (a Voyage AI dashboard key for `api.voyageai.com`, read
  only through `Settings`; an Atlas model API key instead needs
  `VOYAGE_BASE_URL=https://ai.mongodb.com/v1`;
  a real run without it fails before any read). Cost is $0.06 per million
  tokens after 200 million free; the first full ingest of the corpus measured 26,314 Voyage tokens
  (2026-11-29; counted by Voyage's tokenizer, not Claude's, so it differs from the Claude figure above). Without a payment method on the Voyage account the limits
  drop to 3 requests and 10K tokens a minute, which a first ingest cannot fit.
  Manual only: the database holds whatever was last ingested, so rerun after
  editing a corpus file (including the findings ledger). Dated audit
  evidence goes in `docs/audit-evidence.md`, not the ledger, because
  `/complete` resets the ledger and two retrieval cases expect evidence
  sections (moved 2026-11-30, F-91; the 71d runs read the same text under
  the ledger's path). Never part of
  Verify or CI.
- `ANTHROPIC_API_KEY` is read only through `Settings` (`anthropic_api_key`) and
  passed to the client explicitly; it is never needed by tests or CI. The model,
  max tokens, tool-iteration cap and effort are `ask_model`, `ask_max_tokens`,
  `ask_max_tool_iterations` and `ask_effort` (default `low`). Max tokens
  (256-4,096) and tool iterations (1-8) are bounded in `Settings`, so a bad
  environment value fails at startup.
- **Off unless `ASK_ENABLED=true`** (`ask_enabled`, default false). With it off,
  `GET /ask/status` reads `{"enabled": false}`, the web shows no Ask button and
  `POST /ask` is a 404. Production refuses to start with it on and no
  `ANTHROPIC_API_KEY` (`validate_production_settings`). In production both
  are dashboard values (`sync: false` in `render.yaml`); never commit
  `ASK_ENABLED=true`. Unsetting it in the dashboard turns Ask off without a
  deploy.
- **Guardrails (47d, in memory, one process; a restart resets both):**
  - Global daily spend cap, `ask_daily_spend_cap_usd` (default $1, UTC day):
    `POST /ask` is a 503 "Ask Lineform has reached today's limit..." once
    today's estimated spend plus what questions in flight hold would pass it.
  - Per-client daily questions, `ask_daily_questions_per_ip` (default 20, a
    rolling 24 hours): past it, a 429 with `Retry-After`. Checked after the
    cap and after body validation, so a refused or invalid question uses
    none. The client is Cloudflare's `CF-Connecting-IP`, else the socket
    peer (`core/rate_limits.client_key`); `X-Forwarded-For`, which Render
    passes through with client-written entries, never sets the key while
    Cloudflare's header is present (F-19).
  - Both refuse before a client exists, so a refused question costs nothing.
  - Each admitted question holds a worst-case cost against the cap (F-26):
    `ask_max_tool_iterations + 1` requests at `ask_max_tokens` output and an
    assumed 20,000 input tokens each (`max_question_cost_usd` in
    `app/core/ask_cost.py`, about $0.021 at the defaults, against a typical
    $0.001). When the question ends, the hold becomes its estimated cost; a
    429, a missing key or a disconnect before the stream starts releases it.
    A disconnect that cuts a round off mid-stream settles the finished rounds'
    estimate plus one request's worst case for the cut-off round (about
    $0.0035 at the defaults), capped at the hold (F-81, F-82): that round was
    billed, but its tokens are never known.
    So questions in flight cannot overshoot the cap together; only a question
    whose real input passes the assumption can overshoot, by that excess. The
    last hold's worth of the cap goes unused. **The Anthropic Console monthly
    spend limit is the hard stop.**
  - Cost is estimated from token usage and the `ask_price_*_per_mtok`
    settings (Haiku 5.5's up-to-100K rates; update them with `ask_model`).
    Every question that reached Claude logs one INFO line from
    `app.services.ask.answer_stream`: `ask question stop= requests= input=
    output= cache_read= cache_write= cost_usd= spent_today_usd= tools= ms=
    partial=` (`stop` also `cancelled` on a disconnect; `partial=1` when that
    disconnect cut a round off and `cost_usd` includes its worst case). It
    never carries the question, the answer or the IP. A provider error
    mid-stream still counts only the finished rounds (F-83, unverified).
- Stream: `POST /ask` with `{"question": "..."}` (1-500 characters) returns
  server-sent events: `tool_start` (`name`, `sport`), `tool_end` (`name`,
  `ok`), `text` (`delta`), `: ping` comments through slow tools, then one
  `done` (`stop`, `text`; the final text replaces the deltas) or one `error`
  (fixed copy; the exception is logged, never sent). 503 when enabled without a
  key; `/ask` is also on the heavy rate limit (10 a minute per client). Every
  question is a paid request:
  `curl -N -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" -d "{\"question\":\"who plays in the NBA tonight?\"}"`
- To try the drawer locally, set `ASK_ENABLED=true` in `api/app/.env` (or in
  the API process's environment) and restart the API.

## Production report snapshots (Render, 37d)

The API runs on Render's `0.5c-512mb` plan, so heavy reports are served from
copies stored in `report_snapshots` (503 when one is missing). Why each one is
there:

- `/nfl/slate` (`nfl_slate_snapshot`): the stored body writes each history
  sample once (`app/core/nfl_slate_wire.py`) and `fetchNflSlate` expands it,
  which halved a 25 MB week. To change that shape, ship a web that reads both
  shapes first, deploy it, and only then rewrite the stored weeks.
- `/nfl/slate/home` (`nfl_slate_home_<week>`, same run): week 11 of 2026 was
  2.1 MB against 14.2 MB for the full week, and the full week was the slowest
  home call (2026-11-23).
- `/nfl/model/ranking` and `/nba/model/ranking`: their live builds overlapped
  and crashed the API on 2026-11-08.
- `/nhl/model/ranking`: its live build took 8.3 s cold and 14 s beside the home
  page's other builds on 2026-11-22.
- `/tennis/model/predictions`, `/prizepicks-lines` and `/prop-tiers`
  (`tennis_model_snapshot`): 1.8, 6.9 and 3.0 s live whenever the cache had
  expired (2026-12-22). Stored for speed, not memory, so unlike the others a
  copy that is missing or over 2 days old is built live, never a 503.

## Error tracking (Sentry, 74)

The API reports unhandled exceptions, logged errors and 5xx responses except
503 to Sentry, only when `SENTRY_DSN` is set. 503 is the deliberate answer for a
missing snapshot or Ask turned off. Events are tagged with `API_ENV` and the
Render commit, and Sentry's own email is the alert. The web app and the ingest
jobs do not report.

Setup:

1. Create a Python (FastAPI) project in Sentry and copy its DSN.
2. In the Render dashboard, set `SENTRY_DSN` on `sportapp-api` and redeploy.
   Render does not sync `render.yaml`, so the entry there is documentation.
3. Check the deploy log for `Error tracking on: Sentry project <id>`; the id is
   the number at the end of the DSN. `Error tracking off` gives the reason: no
   DSN, or one that is not valid. A bad DSN never stops the API.
4. To turn it off, remove the value and redeploy.

To report from a local run, install `requirements.txt` and set `SENTRY_DSN` in
`api/app/.env`. Never commit it. Remove it afterwards: while it is set, local
test runs report their deliberate errors too.

What is sent: exception type and message, stack frames with source lines, URL,
method, environment, release and server name. `app/core/error_tracking.py`
keeps out request headers, cookies, bodies, user fields, frame local variables
and breadcrumbs (uvicorn's access log puts the visitor's IP in them), and turns
off session tracking and the trace headers the SDK adds to outgoing requests.
