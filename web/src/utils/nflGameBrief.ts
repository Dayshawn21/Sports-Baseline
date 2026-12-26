import type { BriefFact, ForecastStatus, MatchBriefContent } from '~/types/matchBrief'
import type { NflGameDetail, NflGameNotes, NflQbChange, NflSlateGame, NflTeamContext } from '~/types/nfl'
import { fmtLocalDate, fmtSigned, fmtLocalTime } from '~/utils/format'
import { isFinalStatus } from '~/utils/gameState'
import { bookLabel } from '~/utils/matchOdds'
import { NFL_GAME_MODEL_CAVEAT, qbChanges } from '~/utils/nflGameModel'
import { devigP1, fmtPct } from '~/utils/odds'

export const NFL_TRACK_RECORD_PATH = '/nfl/model'

const MIN_MARGIN_GAMES = 3
const RESULTS_SOURCE = 'Stored NFL results'

/**
 * The game model is a pure pre-game ELO line, so it counts as a model forecast even
 * though it is display only. Without it, a pre-kickoff moneyline is a market estimate.
 */
export function nflForecastStatus(game: NflSlateGame): ForecastStatus {
  if (game.model) return 'model'
  return marketHomeProbability(game) == null ? 'none' : 'market'
}

function hasKickoff(game: NflSlateGame): boolean {
  return game.startUtc != null && Number.isFinite(Date.parse(game.startUtc))
}

function marketHomeProbability(game: NflSlateGame): number | null {
  // The slate caps odds at kickoff only when kickoff is known; otherwise the price may be post-game.
  if (!hasKickoff(game)) return null
  if (game.model) return game.model.marketHomeWinProbability
  return game.odds ? devigP1(game.odds.homeMoneyline, game.odds.awayMoneyline) : null
}

function favorite(game: NflSlateGame, home: number): string {
  return `${home >= 0.5 ? game.homeTeam : game.awayTeam} ${fmtPct(home >= 0.5 ? home : 1 - home)}`
}

function forecastBlock(game: NflSlateGame, status: ForecastStatus): MatchBriefContent['forecast'] {
  const market = marketHomeProbability(game)
  if (status === 'model' && game.model) {
    const home = game.model.homeWinProbability
    const leader = home >= 0.5 ? 'home' : 'away'
    const marketText = market == null ? 'no market price' : `market ${fmtPct(leader === 'home' ? market : 1 - market)}`
    return { status, headline: favorite(game, home), detail: `Pre-game team-strength ELO, not a pick · ${marketText}` }
  }
  if (status === 'market' && market != null && game.odds) {
    return { status, headline: favorite(game, market), detail: `De-vigged ${bookLabel(game.odds.book)} moneyline, not a model prediction` }
  }
  return { status: 'none', headline: null, detail: null }
}

function record(context: NflTeamContext): string {
  const ties = context.games - context.wins - context.losses
  return `${context.wins}-${context.losses}${ties > 0 ? `-${ties}` : ''}`
}

function recordFact(game: NflSlateGame, week: number): BriefFact | null {
  const { awayContext: away, homeContext: home } = game
  if (!away || !home || away.games + home.games === 0) return null
  return {
    text: `Records before week ${week}: ${game.awayTeam} ${record(away)}, ${game.homeTeam} ${record(home)}`,
    asOf: null,
  }
}

function margin(context: NflTeamContext | null): number | null {
  if (!context || context.games < MIN_MARGIN_GAMES) return null
  return context.pointsForPerGame - context.pointsAllowedPerGame
}

function marginFact(game: NflSlateGame, week: number): BriefFact | null {
  const away = margin(game.awayContext)
  const home = margin(game.homeContext)
  if (away == null || home == null) return null
  return {
    text: `Average point margin this season: ${game.awayTeam} ${fmtSigned(away)}, ${game.homeTeam} ${fmtSigned(home)}`,
    asOf: `games before week ${week}`,
  }
}

/** Outdoor conditions only, and only from a forecast stored before kickoff. */
function weatherFact(game: NflSlateGame): BriefFact | null {
  const { weather } = game
  if (weather.venueType === 'dome' || !weather.forecastFor || !weather.fetchedAt) return null
  const fetched = Date.parse(weather.fetchedAt)
  const kickoff = game.startUtc ? Date.parse(game.startUtc) : NaN
  if (!Number.isFinite(fetched) || !Number.isFinite(kickoff) || fetched >= kickoff) return null
  const parts = [
    weather.temperatureF == null ? null : `${weather.temperatureF.toFixed(0)}°F`,
    weather.windMph == null ? null : `wind ${weather.windMph.toFixed(0)} mph`,
    weather.precipitationProbability == null ? null : `${weather.precipitationProbability.toFixed(0)}% chance of rain`,
  ].filter(Boolean)
  if (parts.length === 0) return null
  const roof = weather.venueType === 'retractable' ? ' (retractable roof)' : ''
  return { text: `Kickoff forecast${roof}: ${parts.join(', ')}`, asOf: `forecast ${fmtLocalDate(weather.fetchedAt)} ${fmtLocalTime(weather.fetchedAt)}` }
}

/** Latest stored time of the report, or null unless every entry was stored before kickoff. */
function preKickoffReportTime(game: NflSlateGame, notes: NflGameNotes): number | null {
  const kickoff = game.startUtc ? Date.parse(game.startUtc) : NaN
  const stored = notes.injuries.map(entry => (entry.updatedAt ? Date.parse(entry.updatedAt) : NaN))
  if (!Number.isFinite(kickoff) || stored.some(time => !Number.isFinite(time))) return null
  const latest = Math.max(...stored)
  return latest < kickoff ? latest : null
}

function injuryFact(game: NflSlateGame, notes: NflGameNotes | undefined): BriefFact | null {
  // An empty list may mean no report was loaded, so it never reads as "0 players out".
  if (!notes || notes.injuries.length === 0) return null
  // Re-ingest rewrites stored reports, so a later copy may carry statuses changed after kickoff.
  const latest = preKickoffReportTime(game, notes)
  if (latest == null) return null
  const storedAt = new Date(latest).toISOString()
  const out = (team: string) => notes.injuries.filter(entry => entry.team === team && entry.injuryStatus?.toLowerCase() === 'out').length
  const plural = (count: number) => `${count} player${count === 1 ? '' : 's'}`
  // A team with no entries may have filed no report, so it is left out rather than read as none out.
  const listed = [game.awayTeam, game.homeTeam]
    .filter(team => notes.injuries.some(entry => entry.team === team))
    .map(team => `${team} with ${plural(out(team))} out`)
  if (listed.length === 0) return null
  return {
    text: `Injury report${listed.length > 1 ? 's list' : ' lists'} ${listed.join(', ')}`,
    asOf: `report stored ${fmtLocalDate(storedAt)} ${fmtLocalTime(storedAt)}`,
  }
}

function sourcedFacts(game: NflSlateGame, week: number, notes: NflGameNotes | undefined): Array<{ fact: BriefFact, source: string }> {
  const candidates: Array<[BriefFact | null, string]> = [
    [recordFact(game, week), RESULTS_SOURCE],
    [marginFact(game, week), RESULTS_SOURCE],
    [weatherFact(game), 'Weather forecast'],
    [injuryFact(game, notes), 'NFL injury reports'],
  ]
  return candidates.flatMap(([fact, source]) => fact ? [{ fact, source }] : []).slice(0, 2)
}

export function nflBriefFacts(game: NflSlateGame, week: number, notes?: NflGameNotes): BriefFact[] {
  return sourcedFacts(game, week, notes).map(item => item.fact)
}

function isFinal(detail: NflGameDetail, notes: NflGameNotes | undefined): boolean {
  return isFinalStatus(detail.status) && notes?.awayScore != null && notes.homeScore != null
}

/** The stored evidence behind a QB flag, with its week; it may predate this game, so it is never called a change. */
function qbEvidence(change: NflQbChange): string | null {
  const { team, usualStarter, injuryStatus, injuryWeek, lastGameQb, lastGameWeek, previousQb1 } = change
  for (const reason of change.reasons) {
    if (reason === 'injured' && injuryStatus !== null && injuryWeek !== null) {
      return `${team}'s usual starter, ${usualStarter}, was listed ${injuryStatus.toLowerCase()} in week ${injuryWeek}.`
    }
    if (reason === 'backup_started' && lastGameQb !== null && lastGameWeek !== null) {
      return `${lastGameQb} led ${team} in pass attempts in week ${lastGameWeek}.`
    }
    if (reason === 'depth_chart' && previousQb1 !== null) {
      return `${usualStarter} replaced ${previousQb1} as ${team}'s QB1 on the latest depth chart.`
    }
  }
  return null
}

export function nflBriefCaveat(detail: NflGameDetail, status: ForecastStatus, notes?: NflGameNotes): string {
  if (status === 'model') {
    const evidence = qbChanges(notes).map(qbEvidence).find(text => text !== null)
    return evidence ? `${evidence} The model does not adjust for QB availability.` : NFL_GAME_MODEL_CAVEAT
  }
  if (status === 'market') return 'No model line for this game. This is the book price with the margin removed, not a Lineform prediction.'
  return isFinal(detail, notes)
    ? 'No model line or pre-kickoff moneyline was stored for this game.'
    : 'No model line or moneyline stored for this game yet.'
}

function result(detail: NflGameDetail, notes: NflGameNotes | undefined): string | null {
  if (!isFinal(detail, notes) || !notes) return null
  const { awayScore, homeScore } = notes
  const outcome = awayScore === homeScore ? 'Tie' : `${awayScore! > homeScore! ? detail.awayTeam : detail.homeTeam} won`
  return `Final ${detail.awayTeam} ${awayScore}, ${detail.homeTeam} ${homeScore} · ${outcome}`
}

/** `game` is the week's slate row: it carries the model, the pre-kickoff price and the team context. */
export function nflGameBrief(detail: NflGameDetail, game: NflSlateGame, notes?: NflGameNotes): MatchBriefContent {
  const status = nflForecastStatus(game)
  const shown = sourcedFacts(game, detail.week, notes)
  const priceSource = status === 'model'
    ? ['Lineform team-strength model (ELO)']
    : status === 'market' && game.odds ? [`${bookLabel(game.odds.book)} moneyline`] : []
  return {
    matchup: { sides: [detail.awayTeam, detail.homeTeam], joiner: '@', context: `Week ${detail.week}`, result: result(detail, notes) },
    forecast: forecastBlock(game, status),
    facts: shown.map(item => item.fact),
    caveat: nflBriefCaveat(detail, status, notes),
    sources: [...new Set([...priceSource, ...shown.map(item => item.source)])],
    oddsBooks: game.odds && hasKickoff(game) ? [bookLabel(game.odds.book)] : [],
    // Neither the model line nor the stored price carries a timestamp; facts date themselves.
    updated: null,
    trackRecord: { path: NFL_TRACK_RECORD_PATH, label: 'NFL Track Record' },
  }
}
