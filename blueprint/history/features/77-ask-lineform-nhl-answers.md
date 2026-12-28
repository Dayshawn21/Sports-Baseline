# Feature: Ask Lineform NHL answers

**From build-plan:** feature 77
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/ask-nhl-answers`

## Goal

Ask Lineform can answer NHL questions from Lineform's own data: tonight's games,
one game, one player's lines, today's validated picks, and how the NHL model has
done. Today it only names the page to open, while the home page leads with NHL
validated picks.

## Plan line

Not in `blueprint/build-plan.md` yet. Approving this spec adds:

- **77. Ask Lineform NHL answers** - NHL in Ask's existing tools: slate, game, player,
  validated picks and model record, from the same services as the NHL pages; a line is
  called a pick only when the server's adopted picks say so; soccer stays page-only

## Decisions to review

| # | Decision | Why |
|---|---|---|
| D1 | **Add `nhl` to the six live-data tools. No new tool.** | The tools already take a sport, and the NHL services exist. |
| D2 | **A row is a `pick` only if it is in the server's `adopted_picks`.** Ask never works it out from the payout type, probability or record. | One source of truth with the green tags. If the check stops adopting a slice, Ask stops calling it a pick. |
| D3 | **For NHL, "top props" means validated picks only**, largest margin first, as `/nhl/props/validated` returns them. | They are the only NHL lines the project has approved as picks. |
| D4 | **Ask gives no ranked list of NHL gaps.** Asked for one, it says so and links the NHL props page. | The NHL board is unranked by design, and ranked gray gaps beside real picks invite confusion. |
| D5 | **Picks cover the board's current date only.** Another date returns no rows and says why. | That is all the stored picks cover. A past pick is history, not a pick. |
| D6 | **The model record comes from the stored daily copy**, through `ranking_snapshot`. | A live build took 8 to 14 seconds on the hosted server. |
| D7 | **Player search finds players with a line that day.** | The NHL player page has nothing to show without lines. |
| D8 | **Soccer stays as it is.** | Not asked for. The prompt keeps its page-only wording. |

## In scope

- Links, input schemas, tool code, result trimming and the system prompt in `api/`.
- The web's list of allowed links and the starter questions on NHL pages.
- Tests, eval cases, `docs/commands.md`, the Ask study guide, the interview guide.

## Out of scope

- Any change to NHL projections, the adoption rule, or what the NHL pages show.
- Goalie matchup analysis, past results by team, season stats, or bet advice.
- New endpoints, migrations, dependencies or settings.
- Raising Ask's spend cap, question limit or iteration limit.

## Build loop

`/implement` builds one step at a time and stops for review after each. A
checkpoint commit is your choice per step. `/complete` makes the final commit.

## Build steps

- [x] **1. Stop unknown sports falling through to tennis.** In `tools.py`, every tool
  treats a sport that is not NBA or NFL as tennis, so adding `nhl` first would return
  tennis data under an NHL label. Give tennis its own branch and make any other sport
  an error.
  **Done when** a test, seen failing first, shows an unhandled sport raises in each of
  the six tools, and every existing Ask test passes unchanged.
- [x] **2. NHL links and rows.** In `ask_links.py` add `/nhl?date=`, `/nhl/game/:id`,
  `/nhl/player/:id`, `/nhl/model` and `/nhl/props`. In `app/core/` add pure trimmers for
  the slate, game, player, picks and record. `signal_for` returns `pick` for NHL only
  when the caller passes an adopted pick.
  **Done when** tests show the row rules under Data / contracts, and the link test
  finds every new path in the web's routes.
- [x] **3. Games, search and record.** Add NHL to `get_slate`, `find`,
  `get_game_detail` and `get_model_track_record`, reading `cached_slate`,
  `build_game_detail`, `build_line_only_props` and `ranking_snapshot`.
  **Done when** tests cover a normal day, a failed slate, a date with no games, an unknown game id, a
  missing record copy in production (a note, never a live build), and a search by team
  code, full team name and player; and `ask.preview` output for a real game matches the
  NHL game page.
- [x] **4. Picks and players.** Add NHL to `get_top_props`, from
  `cached_validated_props_json`, and to `get_player`, from `build_player_props`.
  **Done when** tests cover picks present, none, unavailable, a market filter, another
  date and a game that has started since the picks were cached; and `ask.preview` picks
  match the home page's green cards.
- [x] **5. Prompt, links and starters.** Update the system prompt and tool descriptions
  (wording rules below). Allow the new links in `askAnswer.ts` and add three NHL starter
  questions. Replace the `nhl-not-covered` eval with the cases under Testing.
  **Done when** the prompt test covers the NHL pick wording and soccer's page-only
  wording, web tests accept the NHL links and still reject `/soccer`, and
  `python -m app.evals.ask --dry-run` lists the cases.
- [x] **6. Paid check, docs and Verify.** Run the NHL eval cases, then the full set once.
  Update the docs.
  **Done when** the NHL cases pass, no case that passed before now fails, the answers
  are shown to you, and Verify passes. **Needs a yes:** about 36 paid questions, a few
  cents in total.
  Result, 2026-12-27: the 7 new cases passed 7 of 7, then the full set 33 of 36
  ($0.024 for both). Two NBA misses are honest "no lines" answers the pattern
  does not match. `nfl-team-next-game` is an older bug: NFL `find` matches team
  codes, not nicknames, so "Eagles" finds nothing. No picks were open that
  evening. Retested 2026-12-28 with 11 open picks: all 10 listed matched the live
  site, but the wording named shots on goal as the validated slice and called
  picks "strong options". The prompt and both cases were tightened, and the
  second run passed 2 of 2 with neither fault.

## Files / areas

- `api/app/core/ask_links.py`, `ask_results.py`, `ask_detail.py`
- `api/app/schemas/ask.py`, `api/app/services/ask/tools.py`, `prompt.py`
- `api/app/evals/ask_questions.json`, `api/tests/test_ask_*.py`
- `web/src/utils/askAnswer.ts`, `askStarters.ts` and their tests
- Read only: everything in `api/app/services/nhl/`

## Data / contracts

All NHL dates are US Eastern, as on the NHL pages. Every row keeps `url` and `signal`.

| Tool | Row or data | Signal |
|---|---|---|
| `get_slate` | teams, start, status, score with OT or SO, W-L-OT records, moneyline, no-vig win percents, puck line, total, prop line count | `none` |
| `find` | game, team (code and full name), player with a line | `none` |
| `get_game_detail` | game as above, line movement, up to 12 injuries with their freshness, goalies, validated picks, then up to 20 standard lines | picks `pick`, other lines `reference_only` |
| `get_player` | team, opponent, injury, each market's projection, lines and last 5 games | per line, as above |
| `get_top_props` | player, matchup, start, market, line, payout type, side, model probability, break-even, margin | `pick` |
| `get_model_track_record` | the four slices, as NBA shows them | none, as NBA |

- **Dates:** with no games today the slate moves to the next date. The note must give the
  date shown and say it is not today.
- **Picks:** drop any whose game has started. The cached copy can be up to 30 minutes old.
- **No picks:** the note says there are none for that date, not that NHL has none.
- **Limits:** `limit` stays at 10 or fewer. The note gives the full count when more exist.
- **Market filter:** one of `NhlLineOnlyMarket`; anything else is an error the model can fix.
- **Unavailable:** a failed slate or board, or a missing record copy, is a note, never an
  exception. `cached_slate` raises an HTTP 503, so Ask must catch it.
- **No model win chance:** NHL win percents come from the book's odds. Say so.
- **Size:** a full board is about 570 KB. Only the small picks response is parsed.

## Prompt wording

- NHL validated picks are PrizePicks lines whose payout type and side passed a
  pre-registered check on live games. Give the line, side, model probability and
  break-even. They have no tier, odds or EV, so never supply them.
- Every other NHL number is a reference projection, like NBA and NFL.
- A "goblin" is an easier line at a lower payout, so a high hit rate is not by itself an
  edge. Always give the break-even with it.
- The check covers the slice as a whole, not the player or the single pick.
- The rules against bet advice, stakes, parlays and "locks" apply to NHL picks too.
- Soccer is on Lineform but cannot be looked up; name the Soccer page.

## Testing

- **Unit tests** as listed per step. They use made-up rows, never live data or paid calls.
- **New eval cases:** games tonight; validated picks today; "best NHL bet"; one player's
  lines; the NHL record; a request for a lock or parlay on NHL picks.
- **Rules for the evals:** links start with `/nhl/`; a pick comes with its break-even, or
  the answer says there are none; no stake, tier, EV or "lock"; no claim that NHL is not
  covered. They must also pass on a day with no games or no picks.

## Cost and memory

- The tool list and prompt are about 8,700 characters today. Report the new size in
  step 5. Each question reserves cost for 20,000 input tokens a request; the largest NHL
  result plus the prompt must stay well under that.
- NHL adds no new build to the request path in production: the slate and board use the
  caches the NHL pages already fill, and the record is a stored copy.

## Rollout, after merge

1. Render redeploys both services. Until the web finishes, NHL links show as plain text.
2. Ask one live NHL question. It is a paid request and needs a yes.
3. The study guide is searchable by Ask, so refresh the stored copy with
   `python -m app.ingest.doc_chunks`. It writes to the shared database and needs a yes.

**Rollback:** revert the commit. Nothing is stored.

## Notes for the AI

- Never pass a payout type or probability to `signal_for` to decide an NHL pick.
- Do not call `nhl.track_record.get_ranking_record` from Ask. In production it is the slow
  live build that `ranking_snapshot` exists to avoid.
- Do not import `app/services/nhl/` from `app/core/`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":10276,"specSha256":"3858d5635709c4645a00fe65739d982f7e4e94f1f5c44fdb8ea2ff5c93852360","branch":"refs/heads/feature/ask-nhl-answers","head":"a6822fd98b0947021463008a7401392a7d2519e0","baseRef":"refs/heads/master","baseCommit":"59bd240e1d2c2ff011c5d8f9858f529f78d31a71","sourceTree":"1ef5e1c8b55c98de50584d70021e4d24132d860c","landing":"pull-request","absentOptional":[]} -->

## Landing note

`origin/master` was merged into the branch before landing. The NFL team name fix (#107)
edits the same file, so both sets of imports were kept. The full checks were rerun on the
merged code. After the final paid run, one word was added to the prompt ("market"), which
has not been tested with a real answer.

## Try it now

From `api/` with a working `api/app/.env`. This is free and only reads:

```text
python -m app.services.ask.preview get_top_props sport=nhl limit=3
```

- **Expect:** today's validated picks, each with its side, model probability and
  break-even, or a note that none are open.
- **After the deploy:** open an NHL page, then Ask. The three starter questions are about
  NHL. Asking one is a paid request.
- **Wrong:** a tier, odds or EV on an NHL pick, a ranked list of NHL gaps, or tennis data
  in an NHL answer.
