import type { ForecastStatus, MatchBriefContent } from '~/types/matchBrief'
import type { MatchDetail } from '~/types/tennis'
import { fmtSurface } from '~/utils/format'
import { bookLabel } from '~/utils/matchOdds'
import { fmtPct } from '~/utils/odds'
import { isFinished, matchContext, type Side } from '~/utils/tennisMatch'
import { researchPair, researchTimestamp } from '~/utils/tennisResearch'

export const TENNIS_TRACK_RECORD_PATH = '/tennis/model'

const NON_MARKET_INPUTS = ['elo', 'ml'] as const

function lastName(name: string): string {
  return name.split(/\s+/).filter(Boolean).pop() ?? name
}

/**
 * The served blend records its weights. ensemble-v3 sets {market: 1} when ELO is
 * gated out, so the number is the de-vigged price and must not read as a model view.
 * Older stored rows can lack weights; then the inputs that were present decide.
 */
export function tennisForecastStatus(detail: MatchDetail): ForecastStatus {
  const p = detail.prediction
  if (!p || p.p1WinProb == null) return 'none'
  const weights = Object.entries(p.ensembleWeights ?? {})
  const modelMoved = weights.length > 0
    ? weights.some(([key, weight]) => key !== 'market' && weight !== 0)
    : NON_MARKET_INPUTS.some(key => (key === 'elo' ? p.p1EloProb : p.p1MlProb) != null)
  if (modelMoved) return 'model'
  return p.p1MarketProb != null ? 'market' : 'none'
}

function sideProb(p1: number, side: Side): number {
  return side === 'p1' ? p1 : 1 - p1
}

function forecastBlock(detail: MatchDetail, status: ForecastStatus): MatchBriefContent['forecast'] {
  const p = detail.prediction
  const p1 = status === 'model' ? p?.p1WinProb : status === 'market' ? p?.p1MarketProb : null
  if (p1 == null) return { status: 'none', headline: null, detail: null }
  const side: Side = p1 >= 0.5 ? 'p1' : 'p2'
  const headline = `${lastName(detail[side].name)} ${fmtPct(sideProb(p1, side))}`
  const stored = detail.predictionSource === 'stored' ? 'Stored before the start' : null
  if (status === 'market') {
    return { status, headline, detail: ['De-vigged book price, not a model prediction', stored].filter(Boolean).join(' · ') }
  }
  const market = p?.p1MarketProb != null ? `market ${fmtPct(sideProb(p.p1MarketProb, side))}` : 'no market price'
  return { status, headline, detail: [stored, market].filter(Boolean).join(' · ') }
}

function eloFact(detail: MatchDetail): string | null {
  const surface = detail.surface && detail.p1.eloSurface != null && detail.p2.eloSurface != null
  const a = surface ? detail.p1.eloSurface : detail.p1.elo
  const b = surface ? detail.p2.eloSurface : detail.p2.elo
  if (a == null || b == null) return null
  const label = surface ? `${fmtSurface(detail.surface).toLowerCase()} ELO` : 'ELO'
  const gap = Math.round(Math.abs(a - b))
  if (gap === 0) return `Level on ${label} (${Math.round(a)})`
  const [high, low] = a > b ? [detail.p1, detail.p2] : [detail.p2, detail.p1]
  return `${lastName(high.name)} is ${gap} points higher on ${label} (${Math.round(Math.max(a, b))} vs ${Math.round(Math.min(a, b))}) than ${lastName(low.name)}`
}

function h2hFact(detail: MatchDetail): string | null {
  const { p1Wins, p2Wins, surfaceP1Wins, surfaceP2Wins } = detail.h2h
  if (p1Wins + p2Wins === 0) return null
  const p2Leads = p2Wins > p1Wins
  const hasSurface = detail.surface && surfaceP1Wins != null && surfaceP2Wins != null && surfaceP1Wins + surfaceP2Wins > 0
  const onSurface = hasSurface
    ? ` (${p2Leads ? `${surfaceP2Wins}-${surfaceP1Wins}` : `${surfaceP1Wins}-${surfaceP2Wins}`} on ${fmtSurface(detail.surface).toLowerCase()})`
    : ''
  if (p1Wins === p2Wins) return `Head-to-head level at ${p1Wins}-${p2Wins}${onSurface}`
  const leader = p2Leads ? detail.p2 : detail.p1
  return `${lastName(leader.name)} leads the head-to-head ${Math.max(p1Wins, p2Wins)}-${Math.min(p1Wins, p2Wins)}${onSurface}`
}

function surfaceFormFact(detail: MatchDetail): string | null {
  const [a, b] = researchPair(detail, false)
  if (!detail.surface || a?.winRate == null || b?.winRate == null || a.thinSample || b.thinSample) return null
  return `Last 52 weeks on ${fmtSurface(detail.surface).toLowerCase()}: ${lastName(detail.p1.name)} won ${fmtPct(a.winRate, 0)} of matches, ${lastName(detail.p2.name)} ${fmtPct(b.winRate, 0)}`
}

function restFact(detail: MatchDetail): string | null {
  const days = [detail.p1, detail.p2].map(player =>
    detail.research?.players.find(item => item.playerId === player.playerId)?.workload.calendarDaysSinceMatch)
  if (days[0] == null || days[1] == null) return null
  return `Days since last match: ${lastName(detail.p1.name)} ${days[0]}, ${lastName(detail.p2.name)} ${days[1]}`
}

export function tennisBriefFacts(detail: MatchDetail): string[] {
  const facts = [eloFact(detail), h2hFact(detail), surfaceFormFact(detail), restFact(detail)]
    .filter((fact): fact is string => fact != null)
  if (facts.length < 2 && detail.h2h.p1Wins + detail.h2h.p2Wins === 0) facts.push('No previous meeting on record')
  return facts.slice(0, 2)
}

const ELO_LEFT_OUT: Record<string, string> = {
  elo_missing: 'no ELO rating was available',
  elo_unreliable: 'ELO was flagged unreliable for this match',
  elo_fallback_used: 'only a fallback ELO rating was available',
}

function thinSampleName(detail: MatchDetail): string | null {
  const [a, b] = researchPair(detail, false)
  if (a?.thinSample) return detail.p1.name
  if (b?.thinSample) return detail.p2.name
  return null
}

export function tennisBriefCaveat(detail: MatchDetail, status: ForecastStatus): string {
  const flags = detail.prediction?.qualityFlags ?? []
  if (status === 'none') {
    return isFinished(detail)
      ? 'No pre-match forecast was stored for this match, so there is nothing to grade.'
      : 'No forecast yet: a player may be missing the data the model needs.'
  }
  if (status === 'market') {
    const reason = flags.map(flag => ELO_LEFT_OUT[flag]).find(Boolean)
    return `The model added nothing to the book price${reason ? ` because ${reason}` : ''}.`
  }
  if (flags.includes('stale_odds')) return 'Book odds were stale when this forecast was made.'
  const thin = thinSampleName(detail)
  if (thin && detail.surface) return `${thin} has a thin 52-week ${fmtSurface(detail.surface).toLowerCase()} sample.`
  return 'A probability, not a certainty. The Track Record shows how these forecasts have graded.'
}

function newest(values: Array<string | null | undefined>): string | null {
  let best: string | null = null
  for (const value of values) {
    if (value && Number.isFinite(Date.parse(value)) && (best == null || Date.parse(value) > Date.parse(best))) best = value
  }
  return best
}

function updatedAt(detail: MatchDetail, status: ForecastStatus): string | null {
  const research = detail.research
  const value = status !== 'none' && detail.predictionGeneratedAt
    ? detail.predictionGeneratedAt
    : newest([
      ...(research?.odds ?? []).map(item => item.fetchedAt),
      ...(research?.players ?? []).flatMap(item => [item.surfaceStats?.computedAt, item.overallStats?.computedAt]),
    ])
  const formatted = researchTimestamp(value)
  return formatted === 'Unavailable' ? null : formatted
}

function sources(detail: MatchDetail, status: ForecastStatus): string[] {
  const out: string[] = []
  if (status === 'model') out.push('Lineform model')
  if (detail.research) out.push('TennisAbstract ratings and stats')
  const books = (detail.research?.odds ?? []).map(item => bookLabel(item.book))
  if (books.length > 0) out.push(`${books.join(', ')} odds`)
  return out
}

function result(detail: MatchDetail): string | null {
  if (!isFinished(detail) || !detail.winnerSide) return null
  return [detail.score ? `Final ${detail.score}` : 'Final', `${detail[detail.winnerSide].name} won`].join(' · ')
}

export function tennisMatchBrief(detail: MatchDetail): MatchBriefContent {
  const status = tennisForecastStatus(detail)
  return {
    matchup: { sides: [detail.p1.name, detail.p2.name], context: matchContext(detail), result: result(detail) },
    forecast: forecastBlock(detail, status),
    facts: tennisBriefFacts(detail),
    caveat: tennisBriefCaveat(detail, status),
    sources: sources(detail, status),
    updatedAt: updatedAt(detail, status),
    trackRecord: { path: TENNIS_TRACK_RECORD_PATH, label: 'Tennis Track Record' },
  }
}
