import type { NflGameNotes, NflGameOdds, NflLineMove, NflSlateGame, NflTeamContext } from '~/types/nfl'
import { conditionsLabel, recordLabel } from '~/utils/nflGame'
import { nflGameModelSummary, qbChanges, spreadLabel } from '~/utils/nflGameModel'
import { marketLabel } from '~/utils/nflLabels'
import { isReferenceLine } from '~/utils/nflTargets'
import { edgePctLabel } from '~/utils/nflSignal'
import { fmtAmerican } from '~/utils/odds'
import { gapSharePercent, signedGapUnits } from '~/utils/gapUnits'
import { gameState, isFinalStatus, type GamePhase } from '~/utils/gameState'
import { dayClockLocal, latestTime, rowOddsAge } from '~/utils/slatePeriod'
import { CONFIDENT_SAMPLE_GAMES, compareBoardTiers, edgeShare, type NflBoardCategory, type NflBoardLine } from '~/utils/nflPropBoard'
import { groupNflPropRows } from '~/utils/nflPropRows'
import { LOCAL_TZ, tzLabelAt } from '~/utils/format'

// Prime time is the league's schedule, so it is read in Central whatever zone the visitor is in.
const LEAGUE_TZ = 'America/Chicago'
const PRIME_TIME_HOUR = 18
const PRIME_TIME_DAYS = new Set(['Sunday', 'Monday'])
const UNSCHEDULED_KEY = 'unscheduled'
const PRIME_TIME_KEY = 'prime-time'

const WEEKDAY = new Intl.DateTimeFormat('en-US', { timeZone: LOCAL_TZ, weekday: 'long' })
const LEAGUE_WEEKDAY = new Intl.DateTimeFormat('en-US', { timeZone: LEAGUE_TZ, weekday: 'long' })
const LEAGUE_HOUR = new Intl.DateTimeFormat('en-US', { timeZone: LEAGUE_TZ, hour: 'numeric', hourCycle: 'h23' })
const CLOCK = new Intl.DateTimeFormat('en-US', { timeZone: LOCAL_TZ, hour: 'numeric', minute: '2-digit' })

export interface NflKickoffWindow {
  key: string
  title: string
  subtitle: string
  games: NflSlateGame[]
}

export interface NflSlateSummary {
  games: number
  propLines: number
  finals: number
  /** Null while game notes are unavailable. */
  outOrDoubtful: number | null
  /** Latest pre-kickoff odds fetch in local time; null without notes or stored movement. */
  oddsUpdated: string | null
  /** The same fetch as epoch milliseconds, for the stale-odds check. */
  oddsUpdatedMs: number | null
}

function kickoffTime(game: Pick<NflSlateGame, 'startUtc'>): number | null {
  if (game.startUtc === null) return null
  const time = Date.parse(game.startUtc)
  return Number.isNaN(time) ? null : time
}

function windowOf(time: number): { key: string, title: string, day: string } {
  const leagueDay = LEAGUE_WEEKDAY.format(time)
  if (PRIME_TIME_DAYS.has(leagueDay) && Number(LEAGUE_HOUR.format(time)) >= PRIME_TIME_HOUR) {
    return { key: PRIME_TIME_KEY, title: 'Prime time', day: leagueDay }
  }
  const day = WEEKDAY.format(time)
  const clock = CLOCK.format(time)
  return { key: `${day} ${clock}`, title: `${day} · ${clock} ${tzLabelAt(time)}`, day }
}

function gamesLabel(count: number): string {
  return `${count} game${count === 1 ? '' : 's'}`
}

function primeTimeLabel(days: Set<string>): string {
  const nights = [days.has('Sunday') && 'SNF', days.has('Monday') && 'MNF'].filter(Boolean)
  return nights.join(' and ')
}

/**
 * Groups a week into kickoff windows by local weekday and kickoff. Sunday and Monday
 * night games share one "Prime time" window; a game with no kickoff time goes last.
 */
export function kickoffWindows(games: NflSlateGame[]): NflKickoffWindow[] {
  const ordered = [...games].sort((left, right) =>
    (kickoffTime(left) ?? Infinity) - (kickoffTime(right) ?? Infinity) || left.awayTeam.localeCompare(right.awayTeam))
  const windows = new Map<string, { title: string, days: Set<string>, games: NflSlateGame[] }>()
  for (const game of ordered) {
    const time = kickoffTime(game)
    const slot = time === null ? { key: UNSCHEDULED_KEY, title: 'Kickoff time not set', day: '' } : windowOf(time)
    const window = windows.get(slot.key) ?? { title: slot.title, days: new Set<string>(), games: [] }
    window.days.add(slot.day)
    window.games.push(game)
    windows.set(slot.key, window)
  }
  // A Map keeps insertion order, and games were inserted by kickoff, so windows follow their earliest game.
  return [...windows.entries()].map(([key, window]) => ({
    key,
    title: window.title,
    subtitle: key === PRIME_TIME_KEY ? `${primeTimeLabel(window.days)} · ${gamesLabel(window.games.length)}` : gamesLabel(window.games.length),
    games: window.games,
  }))
}

/** A window narrowed by search keeps its label and says how many of its games are showing ("1 of 7 games"). */
export function searchedKickoffWindow(window: NflKickoffWindow, games: NflSlateGame[]): NflKickoffWindow {
  const total = gamesLabel(window.games.length)
  return { ...window, games, subtitle: window.subtitle.replace(total, `${games.length} of ${total}`) }
}

function latestOddsFetch(notes: NflGameNotes[] | undefined): number | null {
  const times = (notes ?? []).flatMap(game => game.lineMovement.map(move => Date.parse(move.currentFetchedAt)))
    .filter(time => !Number.isNaN(time))
  return times.length ? Math.max(...times) : null
}

/** The slate's summary strip. `notes` is undefined until game notes load, or when they fail. */
export function nflSlateSummary(games: NflSlateGame[], notes: NflGameNotes[] | undefined): NflSlateSummary {
  const oddsUpdatedMs = latestOddsFetch(notes)
  return {
    games: games.length,
    propLines: groupNflPropRows(games.flatMap(game => game.lines)).length,
    finals: games.filter(game => isFinalStatus(game.status)).length,
    outOrDoubtful: notes === undefined ? null : notes.flatMap(game => game.injuries)
      .filter(injury => injury.injuryStatus === 'Out' || injury.injuryStatus === 'Doubtful').length,
    oddsUpdated: oddsUpdatedMs === null ? null : dayClockLocal(oddsUpdatedMs),
    oddsUpdatedMs,
  }
}

interface RankedProp {
  row: NflBoardLine
  edgeShare: number | null
}

/** Ranks rateable lines by the board's tiers then edge share, one per player: the old slate card's top-props order. */
function rankTopProps(categories: NflBoardCategory[], limit: number): RankedProp[] {
  const ranked = categories
    .flatMap(category => category.rateable.map(row => ({ row, edgeShare: edgeShare(row, category.referenceLine) })))
    .sort((left, right) => compareBoardTiers(left.row, right.row)
      || Math.abs(right.edgeShare ?? 0) - Math.abs(left.edgeShare ?? 0)
      || left.row.playerName.localeCompare(right.row.playerName)
      || left.row.lineId - right.row.lineId)
  const players = new Set<number>()
  const top: RankedProp[] = []
  for (const item of ranked) {
    if (top.length === limit) break
    if (players.has(item.row.playerId)) continue
    players.add(item.row.playerId)
    top.push(item)
  }
  return top
}

const MISSING = '--'

/** One plays-digest box; display strings only, gray, never a pick. */
export interface NflSlateDigestItem {
  lineId: number
  gameId: number
  playerId: number
  playerName: string
  market: string
  /** The raw market, for links; `market` is the display label. */
  marketKey: string
  matchup: string
  /** Local kickoff time. */
  when: string
  line: string
  model: string
  modelLabel?: string
  /** Signed edge share against the category's reference line, as on the prop cards (the home page's gaps table). */
  gap: string
  /** The digest box's lead: model minus line in the market's units ("+32.6 yds"). */
  gapUnits: string
  /** The same edge sized against a typical line ("107% of a typical line"); unsigned, so it never reads as a change. */
  gapScaled: string | null
  /** That size alone ("107%"), which the strip ranks by after the sample tier. */
  gapShare: string | null
  /** "7 games" for a line under the confident sample, which the strip ranks after every line with one; else null. */
  shortSample: string | null
}

const MARKET_UNITS: Record<string, string> = {
  passing_yards: 'yds', rushing_yards: 'yds', receiving_yards: 'yds', rushing_receiving_yards: 'yds', passing_rushing_yards: 'yds',
  passing_attempts: 'att', rushing_attempts: 'att', passing_completions: 'comp', receptions: 'rec', receiving_targets: 'tgt',
  passing_touchdowns: 'TD', passing_rushing_receiving_touchdowns: 'TD', interceptions: 'INT', fantasy_points: 'pts',
  kicking_points: 'pts', field_goals_made: 'FG', punts: 'punts',
}

/** Model minus line in the market's own units: "+32.6 yds", "-2.8 comp"; a market with no unit shows the number alone. */
export function gapUnitsLabel(edge: number | null, market: string): string {
  return signedGapUnits(edge, MARKET_UNITS[market])
}

/** The edge share as a size, not a change: "107% of a typical line". */
export function gapScaledLabel(share: number | null): string | null {
  return share === null ? null : `${Math.round(Math.abs(share) * 100)}% of a typical line`
}

function digestKickoff(startUtc: string | null): string {
  const time = startUtc === null ? NaN : Date.parse(startUtc)
  return Number.isNaN(time) ? 'Kickoff time not set' : dayClockLocal(time)
}

/** The week's largest gaps, from a board built as of now (which already drops started games). */
export function slateDigest(categories: NflBoardCategory[], limit = 4): NflSlateDigestItem[] {
  return rankTopProps(categories, limit).map(({ row, edgeShare: share }) => ({
    lineId: row.lineId,
    gameId: row.gameId,
    playerId: row.playerId,
    playerName: row.playerName,
    marketKey: row.market,
    market: isReferenceLine(row) ? `${marketLabel(row.market)} reference` : marketLabel(row.market),
    matchup: `${row.awayTeam} @ ${row.homeTeam}`,
    when: digestKickoff(row.startUtc),
    line: row.line?.toFixed(1) ?? MISSING,
    model: row.projection?.toFixed(1) ?? MISSING,
    ...(isReferenceLine(row) ? { modelLabel: 'reference' } : {}),
    gap: edgePctLabel(share),
    gapUnits: gapUnitsLabel(row.edge, row.market),
    gapScaled: gapScaledLabel(share),
    gapShare: gapSharePercent(share),
    shortSample: row.gamesInSample < CONFIDENT_SAMPLE_GAMES ? `${row.gamesInSample} game${row.gamesInSample === 1 ? '' : 's'}` : null,
  }))
}

/** `pending`: the game has ended by the clock, but no final is stored yet; `off`: postponed or canceled. */
export type NflSlateRowState = GamePhase

export interface NflSlateRowTeam {
  code: string
  record: string
  /** Null until the game is final. */
  score: number | null
  lost: boolean
}

export interface NflSlateRowCell {
  value: string
  detail: string | null
}

/** One slate table row's display strings; display only, never an input to an edge or rank. */
export interface NflSlateRowModel {
  gameId: number
  state: NflSlateRowState
  /** "Final", "Result pending", "Live", "Postponed" or "Canceled"; null while upcoming. */
  stateLabel: string | null
  /** Local weekday and clock ("Sun 12:00 PM CT"; prime time spans two days); "--" when unscheduled. */
  kickoff: string
  away: NflSlateRowTeam
  home: NflSlateRowTeam
  /** Market lines with their opening move, or the close graded against a final score. */
  spread: NflSlateRowCell
  total: NflSlateRowCell
  /** Favorite first; "--" once final. */
  moneyline: NflSlateRowCell
  /** Muted nfl-elo-v1 spread and total; null when the model has no rating for a team. */
  model: { spread: string, total: string } | null
  /** Stored prop lines, counted as the summary strip counts them. */
  props: number
  /** "Indoor" or the forecast; null until a forecast is published, so the row does not say so on every game. */
  conditions: string | null
  /** Report statuses only; null while game notes are unavailable or once final. */
  injuries: { out: number, doubtful: number, questionable: number } | null
  /** Only a team on a shorter week than its opponent; when both are, as on a Thursday, it says nothing. */
  shortWeek: string[]
  /** Teams whose QB differs from the one the muted model was built on. */
  qbChange: string[]
  /** "as of Sat" while the slate's odds are stale, the game has not ended and its fetch differs from the slate's newest; else null. */
  oddsAge: string | null
  /** Live with no stored score; the score loads after the game. */
  scorePending: boolean
}

const NO_CELL: NflSlateRowCell = { value: MISSING, detail: null }

function rowState(game: NflSlateGame, now: Date): { state: NflSlateRowState, stateLabel: string | null } {
  const { phase, label } = gameState(game.status, game.startUtc, now, 'Live')
  return { state: phase, stateLabel: phase === 'upcoming' ? null : label }
}

function rowTeam(code: string, context: NflTeamContext | null, score: number | null, otherScore: number | null): NflSlateRowTeam {
  return { code, record: recordLabel(context), score, lost: score !== null && otherScore !== null && score < otherScore }
}

function lineMove(notes: NflGameNotes | undefined, market: NflLineMove['market']): NflLineMove | null {
  return notes?.lineMovement.find(move => move.market === market) ?? null
}

/** "opened BUF -1.5", "no move", or null when only one line is stored. Stale odds never claim "no move": the line was not checked since. */
function openedLabel(move: NflLineMove | null, format: (line: number) => string, stale: boolean): string | null {
  if (move === null || move.move === null) return null
  if (move.move === 0) return stale ? null : 'no move'
  return `opened ${format(move.openLine)}`
}

function moneylineCell(odds: NflGameOdds | null, homeTeam: string, awayTeam: string): NflSlateRowCell {
  const home = odds?.homeMoneyline ?? null
  const away = odds?.awayMoneyline ?? null
  if (home === null || away === null) return NO_CELL
  // The lower American price is the favorite; a pick'em shows the home side first.
  const homeFavored = home <= away
  const favorite = homeFavored ? `${homeTeam} ${fmtAmerican(home)}` : `${awayTeam} ${fmtAmerican(away)}`
  const other = homeFavored ? `${awayTeam} ${fmtAmerican(away)}` : `${homeTeam} ${fmtAmerican(home)}`
  return { value: favorite, detail: other }
}

function marketSpread(game: NflSlateGame, notes: NflGameNotes | undefined, stale: boolean): NflSlateRowCell {
  if (game.odds === null) return NO_CELL
  const spread = (line: number) => spreadLabel(line, game.homeTeam, game.awayTeam)
  return { value: game.odds.homeSpread === null ? MISSING : spread(game.odds.homeSpread), detail: openedLabel(lineMove(notes, 'spread'), spread, stale) }
}

function marketTotal(game: NflSlateGame, notes: NflGameNotes | undefined, stale: boolean): NflSlateRowCell {
  if (game.odds === null) return NO_CELL
  return { value: game.odds.total?.toFixed(1) ?? MISSING, detail: openedLabel(lineMove(notes, 'total'), line => line.toFixed(1), stale) }
}

/** The game's newest pre-kickoff fetch; the slate's odds carry no time of their own, so this reads the line movement. */
function gameOddsAge(game: NflSlateGame, notes: NflGameNotes | undefined, slateFetchedMs: number, now: Date): string | null {
  if (game.odds === null) return null
  return rowOddsAge(latestTime((notes?.lineMovement ?? []).map(move => move.currentFetchedAt)), slateFetchedMs, now.getTime())
}

/** Home spread in book sign: the home side covers when its margin plus the line is positive. */
function spreadResult(homeLine: number, homeMargin: number, homeTeam: string, awayTeam: string): string {
  const cover = homeMargin + homeLine
  if (cover === 0) return 'push'
  return `${cover > 0 ? homeTeam : awayTeam} covered`
}

function totalResult(line: number, points: number): string {
  const difference = points - line
  if (difference === 0) return 'push'
  return `${difference > 0 ? 'over' : 'under'} by ${Math.abs(difference).toFixed(1)}`
}

/** A final's closing spread, graded; "--" until both the score and a pre-kickoff line are stored. */
function closeSpread(game: NflSlateGame, notes: NflGameNotes | undefined): NflSlateRowCell {
  const spread = lineMove(notes, 'spread')
  if (!notes || spread === null || notes.awayScore === null || notes.homeScore === null) return NO_CELL
  const { homeTeam, awayTeam } = game
  return {
    value: spreadLabel(spread.currentLine, homeTeam, awayTeam),
    detail: spreadResult(spread.currentLine, notes.homeScore - notes.awayScore, homeTeam, awayTeam),
  }
}

function closeTotal(notes: NflGameNotes | undefined): NflSlateRowCell {
  const total = lineMove(notes, 'total')
  if (!notes || total === null || notes.awayScore === null || notes.homeScore === null) return NO_CELL
  return { value: total.currentLine.toFixed(1), detail: totalResult(total.currentLine, notes.awayScore + notes.homeScore) }
}

function shortWeekTeams(notes: NflGameNotes | undefined): string[] {
  const short = [notes?.awayForm, notes?.homeForm].flatMap(form => form?.shortWeek ? [form.team] : [])
  return short.length === 2 ? [] : short
}

function injuryCounts(notes: NflGameNotes | undefined): NflSlateRowModel['injuries'] {
  if (notes === undefined) return null
  const count = (status: string) => notes.injuries.filter(injury => injury.injuryStatus === status).length
  return { out: count('Out'), doubtful: count('Doubtful'), questionable: count('Questionable') }
}

function modelLines(game: NflSlateGame): NflSlateRowModel['model'] {
  const summary = nflGameModelSummary(game.model, game.odds, game.homeTeam, game.awayTeam)
  if (summary === null) return null
  return { spread: summary.spread.model, total: summary.total.model }
}

function rowKickoff(game: NflSlateGame): string {
  const time = kickoffTime(game)
  return time === null ? MISSING : dayClockLocal(time)
}

/** One slate row, from the slate game and its game notes. `staleSince` is the slate's newest fetch while its odds are stale. */
export function nflSlateRow(game: NflSlateGame, notes: NflGameNotes | undefined, now: Date, staleSince: number | null = null): NflSlateRowModel {
  const { state, stateLabel } = rowState(game, now)
  const final = state === 'final'
  const off = state === 'off'
  // An ended game drops its pre-game tags and odds age, as a final does, but keeps its market: there is no score to grade.
  // A postponed or canceled game drops them too, and its lines with them, as the NBA card does.
  const ended = final || off || state === 'pending'
  // Its market is still the stale fetch, so it never claims "no move" either.
  const stale = staleSince !== null && !final
  const awayScore = notes?.awayScore ?? null
  const homeScore = notes?.homeScore ?? null
  return {
    gameId: game.gameId,
    state,
    stateLabel,
    kickoff: final ? 'Final' : rowKickoff(game),
    away: rowTeam(game.awayTeam, game.awayContext, awayScore, homeScore),
    home: rowTeam(game.homeTeam, game.homeContext, homeScore, awayScore),
    spread: off ? NO_CELL : final ? closeSpread(game, notes) : marketSpread(game, notes, stale),
    total: off ? NO_CELL : final ? closeTotal(notes) : marketTotal(game, notes, stale),
    moneyline: final || off ? NO_CELL : moneylineCell(game.odds, game.homeTeam, game.awayTeam),
    model: modelLines(game),
    props: groupNflPropRows(game.lines).length,
    conditions: off ? null : game.weather.venueType !== 'dome' && !game.weather.forecastFor ? null : conditionsLabel(game.weather),
    injuries: ended ? null : injuryCounts(notes),
    shortWeek: ended ? [] : shortWeekTeams(notes),
    qbChange: ended ? [] : qbChanges(notes).map(change => change.team),
    oddsAge: staleSince !== null && !ended ? gameOddsAge(game, notes, staleSince, now) : null,
    scorePending: state === 'live' && (awayScore === null || homeScore === null),
  }
}
