import type { BriefFact, ForecastStatus, MatchBriefContent } from '~/types/matchBrief'
import type { SoccerMatchDetail, SoccerRecord, SoccerThreeWay } from '~/types/soccer'
import { nhlTimeLabel } from '~/utils/nhlGame'
import { pct, SOCCER_OUTCOMES, type SoccerOutcome } from '~/utils/soccerMatch'
import { competitionLabel } from '~/utils/soccerSlate'
import { researchDate } from '~/utils/tennisResearch'

const PRICE_SOURCE = 'Pinnacle via pinnodds'
const RESULTS_SOURCE = 'Stored league results'
/** In tenths of a percentage point, as shown: a smaller move reads as noise. */
const MIN_MOVE_TENTHS = 5

const PROBABILITY: Record<SoccerOutcome, keyof Pick<SoccerThreeWay, 'homeProbability' | 'drawProbability' | 'awayProbability'>> = {
  home: 'homeProbability', draw: 'drawProbability', away: 'awayProbability',
}

function beforeKickoff(match: SoccerMatchDetail, fetchedAt: string): boolean {
  const fetched = Date.parse(fetchedAt)
  const kickoff = match.startUtc ? Date.parse(match.startUtc) : NaN
  return Number.isFinite(fetched) && Number.isFinite(kickoff) && fetched < kickoff
}

/**
 * Soccer has no match model, so the only number is Pinnacle's de-vigged price, and only while
 * prices may be shown. The API already withholds the market then; the check here keeps the brief honest regardless.
 */
export function soccerForecastStatus(match: SoccerMatchDetail): ForecastStatus {
  return match.pricesShown && match.market && beforeKickoff(match, match.market.fetchedAt) ? 'market' : 'none'
}

function outcomeName(match: SoccerMatchDetail, outcome: SoccerOutcome): string {
  return outcome === 'home' ? match.homeTeamName : outcome === 'away' ? match.awayTeamName : 'Draw'
}

function forecastBlock(match: SoccerMatchDetail, status: ForecastStatus): MatchBriefContent['forecast'] {
  const market = match.market
  if (status !== 'market' || !market) return { status: 'none', headline: null, detail: null }
  const ranked = [...SOCCER_OUTCOMES].sort((a, b) => market[PROBABILITY[b]] - market[PROBABILITY[a]])
  const label = (outcome: SoccerOutcome) => `${outcomeName(match, outcome)} ${pct(market[PROBABILITY[outcome]])}`
  return {
    status,
    headline: label(ranked[0]),
    detail: `${ranked.slice(1).map(label).join(' · ')} · de-vigged Pinnacle 90-minute price, not a model prediction`,
  }
}

function points(record: SoccerRecord): number {
  return record.wins * 3 + record.draws
}

function recordFact(match: SoccerMatchDetail): BriefFact | null {
  const { homeRecord: home, awayRecord: away } = match
  if (home.wins + home.draws + home.losses + away.wins + away.draws + away.losses === 0) return null
  const date = researchDate(match.gameDate)
  const side = (name: string, record: SoccerRecord) => `${name} ${record.wins}-${record.draws}-${record.losses} (${points(record)} pts)`
  return {
    text: `League records before ${date === 'Unavailable' ? 'this match' : date} (W-D-L): ${side(match.homeTeamName, home)}, ${side(match.awayTeamName, away)}`,
    asOf: null,
  }
}

/** Measured on the shown tenths, so float error never drops a move that displays as half a point. */
function moveTenths(from: number, to: number): number {
  return Math.abs(Math.round(to * 1000) - Math.round(from * 1000))
}

function kickoffPassed(match: SoccerMatchDetail, now: Date): boolean {
  const kickoff = match.startUtc ? Date.parse(match.startUtc) : NaN
  return Number.isFinite(kickoff) && now.getTime() >= kickoff
}

function movementFact(match: SoccerMatchDetail, now: Date): BriefFact | null {
  if (!match.pricesShown) return null
  const steps = match.priceHistory.filter(entry => beforeKickoff(match, entry.fetchedAt))
  if (steps.length < 2) return null
  const first = steps[0]
  const last = steps[steps.length - 1]
  const moved = SOCCER_OUTCOMES
    .map(outcome => ({ outcome, from: first[PROBABILITY[outcome]], to: last[PROBABILITY[outcome]] }))
    .sort((a, b) => moveTenths(b.from, b.to) - moveTenths(a.from, a.to))[0]
  if (moveTenths(moved.from, moved.to) < MIN_MOVE_TENTHS) return null
  const name = moved.outcome === 'draw' ? 'the draw' : outcomeName(match, moved.outcome)
  return {
    text: `Pinnacle moved ${name} from ${pct(moved.from)} to ${pct(moved.to)} ${kickoffPassed(match, now) ? 'before kick-off' : 'so far'}`,
    asOf: `first price ${nhlTimeLabel(first.fetchedAt, true)}`,
  }
}

function sourcedFacts(match: SoccerMatchDetail, now: Date): Array<{ fact: BriefFact, source: string }> {
  const candidates: Array<[BriefFact | null, string]> = [
    [recordFact(match), RESULTS_SOURCE],
    [movementFact(match, now), PRICE_SOURCE],
  ]
  return candidates.flatMap(([fact, source]) => fact ? [{ fact, source }] : [])
}

export function soccerBriefFacts(match: SoccerMatchDetail, now: Date): BriefFact[] {
  return sourcedFacts(match, now).map(item => item.fact)
}

function isFinal(match: SoccerMatchDetail): boolean {
  return match.status.toLowerCase() === 'final' && match.homeScore != null && match.awayScore != null
}

export function soccerBriefCaveat(match: SoccerMatchDetail, status: ForecastStatus): string {
  if (status === 'market') {
    return "Lineform has no soccer match model. This is Pinnacle's 90-minute price with the margin removed, not a Lineform prediction."
  }
  // A global setting: the API withholds every fixture's market alike, so this cannot say whether one was stored.
  if (!match.pricesShown) return 'The public demo hides soccer prices, so no market estimate is shown.'
  if (match.market) return 'A price is stored, but without a kick-off time it cannot be confirmed as pre-match.'
  return isFinal(match)
    ? 'No pre-kick-off price was stored for this match, so there is no estimate to compare with the result.'
    : 'No price stored for this match yet.'
}

function result(match: SoccerMatchDetail): string | null {
  if (!isFinal(match)) return null
  const { homeScore, awayScore } = match
  const outcome = homeScore === awayScore ? 'Draw' : `${homeScore! > awayScore! ? match.homeTeamName : match.awayTeamName} won`
  return `Full time ${match.homeTeamName} ${homeScore}, ${match.awayTeamName} ${awayScore} · ${outcome}`
}

/** Home team first, as soccer writes a fixture. No track record link: there is no soccer model to track. */
export function soccerMatchBrief(match: SoccerMatchDetail, now: Date): MatchBriefContent {
  const status = soccerForecastStatus(match)
  const shown = sourcedFacts(match, now)
  const priceSource = status === 'market' ? [PRICE_SOURCE] : []
  return {
    matchup: { sides: [match.homeTeamName, match.awayTeamName], joiner: 'v', context: competitionLabel(match.competition), result: result(match) },
    forecast: forecastBlock(match, status),
    facts: shown.map(item => item.fact),
    caveat: soccerBriefCaveat(match, status),
    sources: [...new Set([...priceSource, ...shown.map(item => item.source)])],
    oddsBooks: match.pricesShown && match.market ? ['Pinnacle'] : [],
    updated: status === 'market' && match.market ? { label: 'Price fetched', value: nhlTimeLabel(match.market.fetchedAt, true) } : null,
    trackRecord: null,
  }
}
