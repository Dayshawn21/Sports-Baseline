import type { BriefFact, ForecastStatus, MatchBriefContent } from '~/types/matchBrief'
import type { NbaGameDetail, NbaTeamSeasonStats } from '~/types/nba'
import { isFinalStatus } from '~/utils/gameState'
import { bookLabel } from '~/utils/matchOdds'
import { nbaInjuryFreshness, nbaInjuryTime } from '~/utils/nbaInjuries'
import { fmtPct } from '~/utils/odds'
import { researchDate } from '~/utils/tennisResearch'

export const NBA_TRACK_RECORD_PATH = '/nba/model'

const GAME_TYPE_LABELS: Record<NbaGameDetail['gameType'], string> = { REG: 'Regular season', PIN: 'Play-in', PST: 'Playoffs' }
const MIN_MARGIN_GAMES = 3

/**
 * NBA's model projects player props only, so a game number is never a model forecast.
 * A price counts only when it was stored before a known tip-off; without a tip time
 * there is no way to tell a closing price from an in-game one.
 */
export function nbaForecastStatus(game: NbaGameDetail): ForecastStatus {
  const moneyline = game.moneyline
  if (!moneyline || !game.startUtc) return 'none'
  const fetched = Date.parse(moneyline.fetchedAt)
  const tip = Date.parse(game.startUtc)
  return Number.isFinite(fetched) && Number.isFinite(tip) && fetched < tip ? 'market' : 'none'
}

function forecastBlock(game: NbaGameDetail, status: ForecastStatus): MatchBriefContent['forecast'] {
  if (status !== 'market' || !game.moneyline) return { status: 'none', headline: null, detail: null }
  const home = game.moneyline.homeWinProbability
  const homeLeads = home >= 0.5
  return {
    status,
    headline: `${homeLeads ? game.homeTeam : game.awayTeam} ${fmtPct(homeLeads ? home : 1 - home)}`,
    detail: `De-vigged ${bookLabel(game.moneyline.book)} moneyline, not a model prediction`,
  }
}

function recordFact(game: NbaGameDetail): BriefFact | null {
  const { awayRecord: away, homeRecord: home } = game
  if (away.wins + away.losses + home.wins + home.losses === 0) return null
  return {
    text: `Regular-season records before this game: ${game.awayTeam} ${away.wins}-${away.losses}, ${game.homeTeam} ${home.wins}-${home.losses}`,
    asOf: null,
  }
}

/** From season totals: per-game rates arrive rounded, and their difference can be 0.1 off. */
function margin(team: NbaTeamSeasonStats): number | null {
  const { for: scored, allowed } = team.stats.points
  const full = scored.games === team.completedGames && allowed.games === team.completedGames
  if (!full || team.completedGames < MIN_MARGIN_GAMES || scored.total == null || allowed.total == null) return null
  return (scored.total - allowed.total) / team.completedGames
}

function signed(value: number): string {
  const rounded = value.toFixed(1)
  return value > 0 ? `+${rounded}` : rounded === '-0.0' ? '0.0' : rounded
}

function marginFact(game: NbaGameDetail): BriefFact | null {
  const context = game.teamStats
  if (!context) return null
  const away = margin(context.away)
  const home = margin(context.home)
  if (away == null || home == null) return null
  const before = researchDate(context.beforeDate)
  return {
    text: `Average point margin this season: ${game.awayTeam} ${signed(away)}, ${game.homeTeam} ${signed(home)}`,
    asOf: before === 'Unavailable' ? null : `games before ${before}`,
  }
}

function injuryFact(game: NbaGameDetail, now: Date): BriefFact | null {
  const report = game.injuryReport
  if (nbaInjuryFreshness(report, game.startUtc, now) !== 'fresh') return null
  const out = (team: string) => report.injuries.filter(entry => entry.team === team && entry.status.toLowerCase() === 'out').length
  const plural = (count: number) => `${count} player${count === 1 ? '' : 's'}`
  return {
    text: `ESPN lists ${game.awayTeam} with ${plural(out(game.awayTeam))} out, ${game.homeTeam} with ${plural(out(game.homeTeam))} out`,
    asOf: `report ${nbaInjuryTime(report.fetchedAt)}`,
  }
}

const RESULTS_SOURCE = 'Stored NBA results and box scores'

function sourcedFacts(game: NbaGameDetail, now: Date): Array<{ fact: BriefFact, source: string }> {
  const candidates: Array<[BriefFact | null, string]> = [
    [recordFact(game), RESULTS_SOURCE],
    [marginFact(game), RESULTS_SOURCE],
    [injuryFact(game, now), 'ESPN injury report'],
  ]
  return candidates.flatMap(([fact, source]) => fact ? [{ fact, source }] : []).slice(0, 2)
}

export function nbaBriefFacts(game: NbaGameDetail, now: Date): BriefFact[] {
  return sourcedFacts(game, now).map(item => item.fact)
}

function isFinal(game: NbaGameDetail): boolean {
  return isFinalStatus(game.status) && game.awayScore != null && game.homeScore != null
}

export function nbaBriefCaveat(game: NbaGameDetail, status: ForecastStatus): string {
  if (status === 'market') return 'NBA has no game model yet. This is the book price with the margin removed, not a Lineform prediction.'
  return isFinal(game)
    ? 'No pre-tip moneyline was stored for this game, so there is no estimate to compare with the result.'
    : 'No moneyline stored for this game yet.'
}

function result(game: NbaGameDetail): string | null {
  if (!isFinal(game) || game.awayScore === game.homeScore) return null
  const winner = game.awayScore! > game.homeScore! ? game.awayTeamName : game.homeTeamName
  return `Final ${game.awayTeam} ${game.awayScore}, ${game.homeTeam} ${game.homeScore} · ${winner} won`
}

export function nbaGameBrief(game: NbaGameDetail, now: Date): MatchBriefContent {
  const status = nbaForecastStatus(game)
  const shown = sourcedFacts(game, now)
  const factSources = shown.map(item => item.source)
  const priceSource = status === 'market' && game.moneyline ? [`${bookLabel(game.moneyline.book)} moneyline`] : []
  const books = [game.moneyline, game.spread, game.total].flatMap(market => market ? [bookLabel(market.book)] : [])
  return {
    matchup: {
      sides: [game.awayTeamName, game.homeTeamName],
      joiner: '@',
      context: GAME_TYPE_LABELS[game.gameType],
      result: result(game),
    },
    forecast: forecastBlock(game, status),
    facts: shown.map(item => item.fact),
    caveat: nbaBriefCaveat(game, status),
    sources: [...new Set([...priceSource, ...factSources])],
    oddsBooks: [...new Set(books)],
    updated: status === 'market' && game.moneyline
      ? { label: 'Price fetched', value: nbaInjuryTime(game.moneyline.fetchedAt) }
      : null,
    trackRecord: { path: NBA_TRACK_RECORD_PATH, label: 'NBA Track Record' },
  }
}
