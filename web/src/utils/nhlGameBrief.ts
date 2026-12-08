import type { BriefFact, ForecastStatus, MatchBriefContent } from '~/types/matchBrief'
import type { NhlGameDetail, NhlRecord } from '~/types/nhl'
import type { NhlContextSource, NhlGoalieSide, NhlInjury } from '~/types/nhlContext'
import { isFinalStatus } from '~/utils/gameState'
import { nhlContextFreshness } from '~/utils/nhlContext'
import { nhlBookLabel, nhlTimeLabel } from '~/utils/nhlGame'
import { fmtPct } from '~/utils/odds'
import { researchDate } from '~/utils/tennisResearch'

export const NHL_TRACK_RECORD_PATH = '/nhl/model'

const GAME_TYPE_LABELS: Record<NhlGameDetail['gameType'], string> = { REG: 'Regular season', PST: 'Playoffs' }
const RESULTS_SOURCE = 'Stored NHL results'

/**
 * NHL's model projects player props only, so a game number is never a model forecast.
 * The slate accepts any price when puck drop is unknown, so a known puck drop is required here.
 */
export function nhlForecastStatus(game: NhlGameDetail): ForecastStatus {
  const moneyline = game.moneyline
  if (!moneyline || !game.startUtc) return 'none'
  const fetched = Date.parse(moneyline.fetchedAt)
  const puckDrop = Date.parse(game.startUtc)
  return Number.isFinite(fetched) && Number.isFinite(puckDrop) && fetched < puckDrop ? 'market' : 'none'
}

function forecastBlock(game: NhlGameDetail, status: ForecastStatus): MatchBriefContent['forecast'] {
  if (status !== 'market' || !game.moneyline) return { status: 'none', headline: null, detail: null }
  const home = game.moneyline.homeWinProbability
  const homeLeads = home >= 0.5
  return {
    status,
    headline: `${homeLeads ? game.homeTeam : game.awayTeam} ${fmtPct(homeLeads ? home : 1 - home)}`,
    detail: `De-vigged ${nhlBookLabel(game.moneyline.book)} moneyline, includes OT and shootout, not a model prediction`,
  }
}

function reportAsOf(report: NhlContextSource): string {
  return `ESPN report ${nhlTimeLabel(report.fetchedAt, true)}`
}

function isFresh(report: NhlContextSource, game: NhlGameDetail, now: Date): boolean {
  return nhlContextFreshness(report, game.startUtc, now) === 'fresh'
}

function goalieText(side: NhlGoalieSide): string {
  if (!side.playerName || (side.status !== 'confirmed' && side.status !== 'expected' && side.status !== 'unknown')) {
    return `${side.team} not reported`
  }
  return `${side.team} ${side.playerName} (${side.status === 'unknown' ? 'status unclear' : side.status})`
}

function goalieFact(game: NhlGameDetail, now: Date): BriefFact | null {
  const report = game.context.goalies
  if (!isFresh(report, game, now) || (!report.away.playerName && !report.home.playerName)) return null
  return { text: `Starting goalies: ${goalieText(report.away)}, ${goalieText(report.home)}`, asOf: reportAsOf(report) }
}

function recordText(record: NhlRecord): string {
  return `${record.wins}-${record.losses}-${record.otLosses}`
}

function recordFact(game: NhlGameDetail): BriefFact | null {
  const { awayRecord: away, homeRecord: home } = game
  if (away.wins + away.losses + away.otLosses + home.wins + home.losses + home.otLosses === 0) return null
  const date = researchDate(game.gameDate)
  const before = date === 'Unavailable' ? 'this game' : date
  const label = game.gameType === 'REG' ? 'Records' : 'Regular-season records'
  return {
    text: `${label} before ${before} (W-L-OT): ${game.awayTeam} ${recordText(away)}, ${game.homeTeam} ${recordText(home)}`,
    asOf: null,
  }
}

// Statuses meaning the player will not dress; matches OUT_INJURY_STATUSES in api/app/core/nhl_projection.py.
const OUT_STATUSES = new Set(['out', 'injured reserve', 'suspension'])

/**
 * The ESPN feed is league-wide, so a team with no entries in a fresh report has nobody listed.
 * A status outside the known labels is still counted, so a new ESPN label never hides a player.
 */
function injuryText(team: string, entries: NhlInjury[]): string {
  if (entries.length === 0) return `${team} none listed`
  const statuses = entries.map(entry => entry.status.trim().toLowerCase())
  const out = statuses.filter(status => OUT_STATUSES.has(status)).length
  const dayToDay = statuses.filter(status => status === 'day-to-day').length
  const other = statuses.length - out - dayToDay
  const parts = [
    out > 0 ? `${out} out` : null,
    dayToDay > 0 ? `${dayToDay} day-to-day` : null,
    other > 0 ? `${other} other listed` : null,
  ].filter(Boolean)
  return `${team} ${parts.join(', ')}`
}

function injuryFact(game: NhlGameDetail, now: Date): BriefFact | null {
  const report = game.context.injuries
  if (!isFresh(report, game, now)) return null
  return {
    text: `ESPN injury list: ${injuryText(game.awayTeam, report.away)}; ${injuryText(game.homeTeam, report.home)}`,
    asOf: reportAsOf(report),
  }
}

function sourcedFacts(game: NhlGameDetail, now: Date): Array<{ fact: BriefFact, source: string }> {
  const candidates: Array<[BriefFact | null, string]> = [
    [goalieFact(game, now), 'ESPN goalie report'],
    [recordFact(game), RESULTS_SOURCE],
    [injuryFact(game, now), 'ESPN injury report'],
  ]
  return candidates.flatMap(([fact, source]) => fact ? [{ fact, source }] : []).slice(0, 2)
}

export function nhlBriefFacts(game: NhlGameDetail, now: Date): BriefFact[] {
  return sourcedFacts(game, now).map(item => item.fact)
}

function isFinal(game: NhlGameDetail): boolean {
  return isFinalStatus(game.status) && game.awayScore != null && game.homeScore != null
}

export function nhlBriefCaveat(game: NhlGameDetail, status: ForecastStatus): string {
  if (status === 'market') return 'NHL has no game model yet. This is the book price with the margin removed, not a Lineform prediction.'
  if (isFinal(game)) return 'No pre-puck-drop moneyline was stored for this game, so there is no estimate to compare with the result.'
  return game.moneyline
    ? 'A moneyline is stored, but its pre-game timing could not be verified.'
    : 'No moneyline stored for this game yet.'
}

function result(game: NhlGameDetail): string | null {
  if (!isFinal(game) || game.awayScore === game.homeScore) return null
  const winner = game.awayScore! > game.homeScore! ? game.awayTeamName : game.homeTeamName
  const ending = game.endPeriod === 'OT' || game.endPeriod === 'SO' ? ` (${game.endPeriod})` : ''
  return `Final ${game.awayTeam} ${game.awayScore}, ${game.homeTeam} ${game.homeScore}${ending} · ${winner} won`
}

export function nhlGameBrief(game: NhlGameDetail, now: Date): MatchBriefContent {
  const status = nhlForecastStatus(game)
  const shown = sourcedFacts(game, now)
  const priceSource = status === 'market' && game.moneyline ? [`${nhlBookLabel(game.moneyline.book)} moneyline`] : []
  const books = [game.moneyline, game.spread, game.total].flatMap(market => market ? [nhlBookLabel(market.book)] : [])
  return {
    matchup: { sides: [game.awayTeamName, game.homeTeamName], joiner: '@', context: GAME_TYPE_LABELS[game.gameType], result: result(game) },
    forecast: forecastBlock(game, status),
    facts: shown.map(item => item.fact),
    caveat: nhlBriefCaveat(game, status),
    sources: [...new Set([...priceSource, ...shown.map(item => item.source)])],
    oddsBooks: [...new Set(books)],
    updated: status === 'market' && game.moneyline
      ? { label: 'Price fetched', value: nhlTimeLabel(game.moneyline.fetchedAt, true) }
      : null,
    trackRecord: { path: NHL_TRACK_RECORD_PATH, label: 'NHL Track Record' },
  }
}
