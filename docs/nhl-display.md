# NHL stored-data display

Feature 45e adds an NHL slate and game page using stored schedule, odds and
PrizePicks observations. The pages are implemented and verified locally;
deployment and GitHub workflow acceptance have not been verified in this work.

Later features added what 45e left out: a gray `nhl-reference-v1` projection and
gap in every market that has one, P(over) in four markets, player pages, and a
forward ranking check with its own Model page. Since 56e, a PrizePicks line whose
slice that check adopted is shown as a validated pick on the props board and on
Today, and since 56f on the game and player pages. Everything else NHL serves is
still gray reference, including the slate and every projection.

Feature 45f extends both pages with stored ESPN injuries and starting goalies;
see [NHL context](nhl-context.md) for source, temporal and operating rules.
Its UI/API are verified locally with controlled snapshots. Migration 0050,
real snapshot write/read acceptance, Actions and deployment remain pending.
Nonempty slate/game reads now require the migration and return an explicit
503 when context tables are absent. Empty context tables after migration
produce Unavailable, never an empty successful report.

## Routes and local review

The SPA uses hash routes:

- `/#/nhl?date=2026-10-23`: dated slate, team/game search and game links.
- `/#/nhl/game/57029`: matchup and Player Props tabs; Player Props opens first.
  Rows keep player-name order; a validated line is tagged in Other lines.
- `/#/nhl/player/364134?date=2026-12-26&market=shots_on_goal`: one player's lines,
  form and projection by market. A validated line's row carries the tag, with its
  own P(over) and margin in green.
- `/#/nhl/props?date=2026-10-24&market=points`: the Props view, one date's stored
  PrizePicks lines for one market with the reference projection, gap and P(over).
  Rows with a validated pick lead by margin until puck drop; players with
  a standard line come next, then rows follow puck drop and player, unranked.
- `/#/how-it-works`: NHL coverage and limitations alongside the other sports.

Run the API and web dev commands in `AGENTS.md`. The usual web origin is
`http://localhost:3001`; the unset web API base uses `/api` through Vite's
proxy to `http://127.0.0.1:8000`. For an isolated API, `VITE_API_URL` overrides
that dev proxy target. `VITE_API_BASE_URL` instead sets the web client's direct
HTTP(S) API origin at build/start time. Existing stored data needs no ingest
to display; NHL context additionally requires migration 0050 as above.

| Public read endpoint | Response |
|---|---|
| `GET /nhl/slate?date=YYYY-MM-DD` | Selected date, nearest previous/next served date, games and markets |
| `GET /nhl/games/{game_id}` | Same game fields as the slate, plus line history |
| `GET /nhl/games/{game_id}/line-only-props` | Game ID, eligible stored offerings and the game's `adoptedPicks` |
| `GET /nhl/players/{player_id}/props?date=YYYY-MM-DD` | One player's lines, projection and recent games by market; each line has an `adoptedPick`, null unless it is one |
| `GET /nhl/props?date=YYYY-MM-DD` | The prop board: the slate's date selection and previous/next dates, each served game with its line-only offerings (identical to that game's endpoint) and its `adoptedPicks` |
| `GET /nhl/props/validated` | The default date's adopted picks alone, largest margin first; an empty list when nothing qualifies |

For example, `curl.exe http://127.0.0.1:8000/nhl/slate?date=2026-10-23`.
Responses use camelCase fields and aware timestamps. Missing, wrong-sport or
preseason game IDs return 404; invalid IDs/dates return 422. Valid empty
collections return 200. Malformed browser dates fall back to default selection;
invalid browser game IDs do not issue a game request.

## Date, identity and market contracts

Only NHL REG/PST games are served. Dates follow stored Eastern schedule dates;
displayed puck-drop and fetch times use the visitor's time zone. Explicit dates remain
selected even when empty. Without a date, selection uses Eastern today if
served, otherwise the next served date, otherwise the latest served date;
an entirely empty schedule defaults to today. Adjacent controls skip dates
without served games. Missing start times remain TBD.

Every shared-table read is scoped to NHL. Odds additionally require
`provider='odds_api_io'` and exactly `draftkings`, `fanduel` or `bet365`
(stored before 2026-10-27). For each game and market, DraftKings is preferred
when eligible observations exist, otherwise the other stored book. Latest price, opening/current movement and chart history use that same
book. Markets can have different books; neither sides nor history splice books.
Latest selection breaks timestamp ties by row ID.

For known starts, observations must be strictly before puck drop. Unknown
starts allow the latest stored prices and props, but no pre-start line history
or movement claim. Puck lines use the home team's signed line. Moneyline, puck
line and total are full-game markets including overtime and shootouts; official
final scores retain the shootout winner's goal. Book win probabilities remove
that book's margin and are reference information, not model confidence.
See [NHL game odds](nhl-odds.md) for the ingestion contract.

Props require PrizePicks, full-game segment, linked NHL player/game, a supported
market and a non-null provider offering ID. The latest eligible observation is
selected per game/provider/offering ID, with timestamp then ID ordering.
Alternate offerings remain distinct, including Standard, Goblin and Demon.
The slate count and detail rows share this predicate. Displayed team comes
from the offering's provider payload only when it matches a game side; it is
not replaced with a player's current roster team.

The twelve markets are Points, Goals, Assists, Shots On Goal, Goalie Saves,
Blocked Shots, Hits, Faceoffs Won, Time On Ice, Power Play Points, Goals Allowed
and Plus/Minus. Time On Ice lines stay in provider minutes; box scores store
seconds. Offerings use neutral gray styling; only an adopted pick is green.

### Adopted picks (56e, 56f)

`adoptedPicks` names lines by `providerPropId` with the side, probability,
break-even and margin. The player endpoint puts the same object on the line itself
as `adoptedPick`. The board, game and player pages share one decision, so they
agree on the same stored lines; the board is cached and can lag the other two
briefly. The web never works out a pick, and drops the tag at puck drop without a
refetch. A line is a pick only when all of these hold:

- Its slice (payout and side) reads `adopt` in the stored `nhl_model_ranking`
  row for that season, under the served model version, P(over) version and rule.
  A missing or untrusted row logs a warning and means no picks; the check is
  never graded on request.
- The game is a regular-season game still to start, and the line has a P(over)
  at least 3 points above the payout's break-even.
- It is the best rung of that player's ladder for the market and payout, and
  PrizePicks still offers it. A weaker rung never replaces a withdrawn one.
- "Still offers it" means the line is in the newest stored NHL pull, whichever
  games that pull covers, and the pull is under 24 hours old. A game missing from
  the newest pull loses its picks until a later pull lists it again.

The newest pull is read before the lines. A pull stored between the two reads
would otherwise make every line look withdrawn.

The break-even assumes a goblin leg pays 1.32x; PrizePicks does not publish leg
payouts.

## Freshness, coverage and request cost

These are stored snapshots, not live scores or live odds. Schedule/box-score
refreshes follow the ingestion schedule. Each market and offering retains its
own fetch timestamp; missing prices, history, scores or props remain explicit.
Five-minute browser query freshness does not promise five-minute source data.
Partial markets and source outages never trigger another provider or sport.

The game endpoint reads the stored check only while the game is still to start, and
the newest pull only when a slice is adopted. The player endpoint reads the newest
pull on every request, because it learns its game from the lines.
Reads use batched database queries over selected games and stored histories.
They do not invoke provider APIs, ingest, model inference, statistical history
reports, scoring or database writes. The 512 MB production API must continue
to keep heavy reports off request paths. Local response sizes and timings
below establish bounded observed reads; they do not measure production peak
memory, concurrent load or every future history size.

## Local acceptance evidence

Verified on October 23, 2026 Central time (final API sample at
`2026-10-24T03:12:15Z`) through sessions enforcing PostgreSQL read-only
transactions and a 10-second statement timeout. No provider calls or writes
were made. The ignored `output/45e-step6-http.json` records individual requests.

| Stored date | Games | Eligible offers | Displayed market coverage |
|---|---:|---:|---|
| 2026-10-23 | 2 | 495 | All three markets for both games, DraftKings |
| 2026-10-24 | 12 | 1,721 | All three markets for all games, DraftKings |

The selected odds were fetched October 23 around 23:59 UTC, approximately
3 hours 13 minutes before this verification. Selection of DraftKings does not
establish Bet365 coverage; fallback is separately tested with fixed fixtures.
Game 57029 returned 324 offerings (35 Standard, 38 Goblin, 251 Demon); game
57040 returned 221. Each count matched the slate and detail fields agreed.
Sample prop timestamps were strictly before the respective starts.

| Read | Bytes | Local elapsed time |
|---|---:|---:|
| October 23 slate | 2,169 | 576 ms |
| October 24 slate | 12,610 | 493 ms |
| Game 57029 detail | 1,259 | 424 ms |
| Game 57029 props | 72,270 | 379 ms |
| Game 57040 detail | 1,270 | 438 ms |
| Game 57040 props | 49,119 | 353 ms |

Real stored historical game 60898 showed its final score with empty markets
and props. Date 1900-01-01 stayed selected and empty. Absent and wrong-sport
IDs returned 404; malformed date/ID requests returned 422. These observations
do not establish complete historical or future provider coverage.

Desktop (1440x1000) and phone (390x844) evidence covers slate, game, props,
movement, dates, direct refresh, search by team/code/accent-free names,
keyboard activation, navigation and no horizontal overflow. Fixed browser
fixtures separately cover loading, errors/retry, null starts, shootout finals,
zero scores, partial markets and empty histories. Earlier evidence inventories
are `output/45e-step4-browser-evidence.json` and
`output/45e-step5-browser-evidence.json`; screenshots share `45e-nhl-` names.
Deliberate fixture failures are distinguished from clean live checks.

The final live pass repeated desktop/phone slate and phone props checks with
no console errors, failed responses, page exceptions or horizontal overflow.
Screenshots are `output/45e-final-slate-desktop.png`,
`output/45e-final-slate-phone.png` and `output/45e-final-props-phone.png`.
The exact root Verify command passed with the API venv on PATH:
`npm --prefix web run verify && cd api && python -m pytest`.
Typecheck, 878 web tests, production build and 4,173 API tests passed.
Existing Vite chunk-size and Starlette/AnyIO deprecation warnings remain;
`git diff --check` passed. No deployment or workflow-run acceptance was tested.

To review manually, open the dated slate, search for Montreal or Tampa, open a
game, switch tabs, inspect source timestamps and Time On Ice units, then repeat
at phone width. Try an empty date and historical game as above.
