import type { SoccerRecord, SoccerSlateGame, SoccerThreeWay } from '~/types/soccer'
import { gameState } from '~/utils/gameState'
import { fmtAmerican } from '~/utils/odds'
import { countPart, dayClockLocal, oddsAgeLabel, slatePeriodLine, staleOddsSince } from '~/utils/slatePeriod'

export { parseSlateDate, slateDateLabel } from '~/utils/slateDates'

/** 23a's five leagues and MLS (23g1), in the order the filter lists them. */
export const SOCCER_COMPETITIONS = ['eng.1', 'esp.1', 'ger.1', 'ita.1', 'fra.1', 'usa.1'] as const
export type SoccerCompetition = typeof SOCCER_COMPETITIONS[number]

const COMPETITION_LABELS: Record<SoccerCompetition, string> = {
  'eng.1': 'Premier League', 'esp.1': 'LaLiga', 'ger.1': 'Bundesliga', 'ita.1': 'Serie A', 'fra.1': 'Ligue 1',
  'usa.1': 'MLS',
}

function isCompetition(value: string): value is SoccerCompetition {
  return (SOCCER_COMPETITIONS as readonly string[]).includes(value)
}

/** The league's name; an unknown slug shows as stored rather than guessed. */
export function competitionLabel(slug: string): string {
  return isCompetition(slug) ? COMPETITION_LABELS[slug] : slug
}

/** `season` is ESPN's season year: the calendar year for MLS, the start year for the European leagues. */
export function seasonLabel(competition: string, season: number): string {
  return competition === 'usa.1' ? `${season} season` : `${season}-${String(season + 1).slice(2)} season`
}

/** A `?league=` value the filter knows, else null (all leagues). */
export function parseCompetition(value: string | null): SoccerCompetition | null {
  return value !== null && isCompetition(value) ? value : null
}

/** The leagues with a match on the date, in filter order. */
export function slateCompetitions(games: readonly Pick<SoccerSlateGame, 'competition'>[]): SoccerCompetition[] {
  const present = new Set(games.map(game => game.competition))
  return SOCCER_COMPETITIONS.filter(slug => present.has(slug))
}

export function filterByCompetition<T extends Pick<SoccerSlateGame, 'competition'>>(games: readonly T[], competition: string | null): T[] {
  return competition === null ? [...games] : games.filter(game => game.competition === competition)
}

export type SoccerGameState = 'upcoming' | 'started' | 'pending' | 'final' | 'off'

/** Soccer stores `final` (90 minutes) where the other sports store `completed`, and `abandoned` keeps no score. */
export function soccerGameState(status: string, startUtc: string | null, now: Date): { state: SoccerGameState, label: string } {
  const stored = status.toLowerCase()
  if (stored === 'final') return { state: 'final', label: 'Full time' }
  if (stored === 'abandoned') return { state: 'off', label: 'Abandoned' }
  const { phase, label } = gameState(status, startUtc, now, 'Kicked off')
  return { state: phase === 'live' ? 'started' : phase, label }
}

/** "9-2-1" as wins, draws, losses; "No matches yet" before a team's first in the competition. */
export function soccerRecordLabel({ wins, draws, losses }: SoccerRecord): string {
  return wins + draws + losses === 0 ? 'No matches yet' : `${wins}-${draws}-${losses}`
}

export function kickoffLabel(startUtc: string | null): string {
  const time = startUtc === null ? NaN : Date.parse(startUtc)
  return Number.isFinite(time) ? dayClockLocal(time) : 'Time TBD'
}

export interface SoccerPriceCell {
  /** The de-vigged probability, one decimal. */
  value: string
  /** The American price. */
  detail: string
}

export function priceCells(market: SoccerThreeWay): { home: SoccerPriceCell, draw: SoccerPriceCell, away: SoccerPriceCell } {
  const cell = (probability: number, odds: number) => ({ value: `${(probability * 100).toFixed(1)}%`, detail: fmtAmerican(odds) })
  return {
    home: cell(market.homeProbability, market.homeOdds),
    draw: cell(market.drawProbability, market.drawOdds),
    away: cell(market.awayProbability, market.awayOdds),
  }
}

export interface SoccerSlateSide { name: string, record: string, score: number | null }

export interface SoccerSlateRowModel {
  gameId: number
  competition: string
  competitionLabel: string
  state: SoccerGameState
  stateLabel: string
  kickoff: string
  home: SoccerSlateSide
  away: SoccerSlateSide
  /** Null when no price is stored or prices are hidden; the cells then show the empty marker. */
  prices: ReturnType<typeof priceCells> | null
}

export function soccerSlateRow(game: SoccerSlateGame, now: Date): SoccerSlateRowModel {
  const { state, label } = soccerGameState(game.status, game.startUtc, now)
  const final = state === 'final'
  return {
    gameId: game.gameId, competition: game.competition, competitionLabel: competitionLabel(game.competition),
    state, stateLabel: label, kickoff: kickoffLabel(game.startUtc),
    home: { name: game.homeTeamName, record: soccerRecordLabel(game.homeRecord), score: final ? game.homeScore : null },
    away: { name: game.awayTeamName, record: soccerRecordLabel(game.awayRecord), score: final ? game.awayScore : null },
    prices: game.market === null ? null : priceCells(game.market),
  }
}

/** The counts the period line reads; finals are soccer's own `final` status. */
export function soccerSlateSummary(games: readonly SoccerSlateGame[]) {
  const times = games.flatMap(game => game.market === null ? [] : [Date.parse(game.market.fetchedAt)]).filter(Number.isFinite)
  const oddsUpdatedMs = times.length ? Math.max(...times) : null
  return {
    games: games.length,
    finals: games.filter(game => game.status.toLowerCase() === 'final').length,
    oddsUpdated: oddsUpdatedMs === null ? null : dayClockLocal(oddsUpdatedMs),
    oddsUpdatedMs,
    priced: games.filter(game => game.market !== null).length,
  }
}

/** "Sun, Nov 29 · 20 matches · 12 finals · prices Sun 9:00 AM CT", with the age while prices are stale. */
export function soccerSlateLine(period: string, games: readonly SoccerSlateGame[], startsMs: readonly number[], now: number): string {
  const summary = soccerSlateSummary(games)
  if (summary.games === 0) return period
  const staleSince = staleOddsSince(summary.oddsUpdatedMs, startsMs, now)
  return slatePeriodLine([
    period,
    countPart(summary.games, 'match', 'matches'),
    summary.finals > 0 && countPart(summary.finals, 'final'),
    summary.oddsUpdated && `prices ${summary.oddsUpdated}${staleSince === null ? '' : ` · ${oddsAgeLabel(staleSince, now)}`}`,
  ])
}

/** A `/soccer/match/:id` segment as a positive safe integer, else null. */
export function parseMatchId(value: string | undefined): number | null {
  if (!value || !/^\d+$/.test(value)) return null
  const id = Number(value)
  return Number.isSafeInteger(id) && id > 0 ? id : null
}
