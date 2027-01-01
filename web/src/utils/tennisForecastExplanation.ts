import type { MatchDetail, MatchPrediction } from '~/types/tennis'
import { fmtPct } from '~/utils/odds'
import { heroSide, type Side } from '~/utils/tennisMatch'
import { researchTimestamp } from '~/utils/tennisResearch'
import { mlModelLabel } from '~/utils/trackRecord'

type InputKey = 'elo' | 'ml' | 'market'

export interface ForecastInput {
  key: InputKey
  prob: number | null
  /** Null when the forecast was stored without its weights. */
  used: boolean | null
}

export interface ForecastExplanation {
  side: Side
  /** Forecast minus market for `side`, in percentage points. */
  gap: { points: number; text: string } | null
  sentences: string[]
  /** Why ELO had no part in the forecast; null when it was used or the weights were not stored. */
  eloLeftOut: string | null
  inputs: ForecastInput[]
  details: {
    formula: string | null
    eloSource: string | null
    modelVersion: string | null
    time: string | null
  }
  warnings: string[]
}

/** From this version, priced weights are log-odds coefficients; before it they are shares. */
const FIRST_LOG_ODDS_VERSION = 3
export const STALE_ODDS_WARNING = 'The odds were more than 6 hours old when this forecast was made.'
/** Mirrors ELO_MAX_MARKET_GAP in the API's ensemble. */
const ELO_MAX_MARKET_GAP = 0.15

const STORED_ELO_SOURCE: Record<number, string> = { 4: 'Lineform', 5: 'TennisMyLife', 6: 'TennisAbstract' }

function ensembleMajor(modelVersion: string | null): number | null {
  const major = /^ensemble-v(\d+)/.exec(modelVersion ?? '')?.[1]
  return major ? Number(major) : null
}

function mlName(modelVersion: string | null): string {
  const label = mlModelLabel(modelVersion)
  if (label === 'ML model') return label
  return label === 'Logistic' ? 'logistic model' : `${label} model`
}

function joinList(items: string[]): string {
  return items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`
}

/** Uses the displayed values, so the page's own arithmetic always agrees. */
function gapPoints(forecast: number, market: number): number {
  const shown = (p: number) => Math.round(Number((p * 100).toFixed(1)) * 10)
  return (shown(forecast) - shown(market)) / 10
}

function gapText(points: number): string {
  if (points === 0) return 'Same as market'
  return `${points > 0 ? '+' : ''}${points.toFixed(1)} points vs market`
}

function comparison(forecast: number, market: number, points: number): string {
  const change = points === 0
    ? 'the same as the market'
    : `${Math.abs(points).toFixed(1)} points ${points > 0 ? 'higher' : 'lower'}`
  return `Market ${fmtPct(market)}. Lineform ${fmtPct(forecast)}, ${change}.`
}

function eloLeftOutText(p: MatchPrediction, major: number | null): string {
  const because = (reason: string) => `ELO was left out because ${reason}.`
  if (major != null && major >= FIRST_LOG_ODDS_VERSION) {
    if (p.p1EloProb == null) return because('no usable ELO rating was available for both players')
    if (p.qualityFlags.includes('elo_fallback_used')) return because('only a fallback ELO rating was available')
    if (p.qualityFlags.includes('elo_unreliable')) {
      return p.p1MarketProb != null && Math.abs(p.p1EloProb - p.p1MarketProb) >= ELO_MAX_MARKET_GAP
        ? because('it differed from the market by 15 points or more')
        : because('a player had too few rated matches')
    }
  }
  return 'ELO was not used for this forecast.'
}

function formulaText(p: MatchPrediction, major: number | null, ml: string): string | null {
  const entries = (['market', 'elo', 'ml'] as const)
    .map(key => ({ key, weight: p.ensembleWeights[key] ?? 0 }))
    .filter(({ weight }) => weight !== 0)
  if (major == null || entries.length === 0) return null
  const names: Record<InputKey, string> = { market: 'market', elo: 'ELO', ml }
  if (p.p1MarketProb != null && major >= FIRST_LOG_ODDS_VERSION) {
    if (entries.every(({ key }) => key === 'market')) return 'The market price, unchanged'
    const terms = entries.map(({ key, weight }) => `${weight.toFixed(3)} x ${names[key]}`)
    return `${terms.join(', ')}. These apply to log odds and are not percentages.`
  }
  const shares = entries.map(({ key, weight }) => `${names[key]} ${fmtPct(weight, 0)}`).join(', ')
  return shares.charAt(0).toUpperCase() + shares.slice(1)
}

function warningTexts(flags: string[], mlUsed: boolean): string[] {
  const out: string[] = []
  if (flags.includes('stale_odds')) out.push(STALE_ODDS_WARNING)
  if (flags.includes('high_overround')) out.push("The bookmaker's margin was unusually high, so the market estimate is less precise.")
  if (mlUsed && flags.includes('ml_features_partial')) out.push('Some inputs to the statistical model were missing.')
  return out
}

function isUsed(p: MatchPrediction, key: InputKey): boolean {
  return (p.ensembleWeights[key] ?? 0) !== 0
}

interface Served {
  prediction: MatchPrediction
  tour: string
  major: number | null
  ml: string
  forecast: number
  probs: Record<InputKey, number | null>
  points: number | null
  eloLeftOut: string | null
}

function inputSentences({ prediction: p, tour, major, ml, forecast, probs, points, eloLeftOut }: Served): string[] {
  const intro = probs.market == null || points == null
    ? 'No market price was available.'
    : comparison(forecast, probs.market, points)
  if (Object.keys(p.ensembleWeights).length === 0) return [`${intro} The inputs used were not recorded.`]

  const eloUsed = isUsed(p, 'elo')
  const leftOut = eloLeftOut ? [eloLeftOut] : []
  if (probs.market != null && !eloUsed && !isUsed(p, 'ml')) {
    return [`Lineform followed the market at ${fmtPct(probs.market)}.`, ...leftOut]
  }
  if (probs.market != null && eloUsed && major != null && major >= FIRST_LOG_ODDS_VERSION) {
    const group = ['ATP', 'WTA'].includes(tour.toUpperCase()) ? tour.toUpperCase() : 'Challenger'
    const formula = `The ${group} formula used the market price and an ELO estimate of ${fmtPct(probs.elo)}.`
    return p.ensembleWeights.elo < 0
      ? [`${intro} ${formula}`, 'ELO has a negative weight in this formula, so a higher ELO estimate lowers the forecast.']
      : [`${intro} ${formula}`]
  }
  const names: string[] = []
  if (isUsed(p, 'market')) names.push('the market price')
  if (eloUsed) names.push(`ELO (${fmtPct(probs.elo)})`)
  if (isUsed(p, 'ml')) names.push(`the ${ml} (${fmtPct(probs.ml)})`)
  return [`${intro} This forecast used ${joinList(names)}.`, ...leftOut]
}

function eloSource(detail: MatchDetail, p: MatchPrediction, major: number | null): string | null {
  if (!isUsed(p, 'elo')) return null
  if (detail.predictionSource === 'stored') return STORED_ELO_SOURCE[major ?? 0] ?? null
  return detail.research?.eloSource.split(';')[0] ?? null
}

function forecastTime(detail: MatchDetail): string | null {
  if (detail.predictionSource !== 'stored') return 'Calculated when this page loaded'
  const at = researchTimestamp(detail.predictionGeneratedAt)
  return at === 'Unavailable' ? null : at
}

/**
 * Explains the forecast that was served, from its own stored inputs. Current ratings never
 * enter a finished match's explanation: they can postdate the forecast.
 */
export function explainForecast(detail: MatchDetail): ForecastExplanation | null {
  const p = detail.prediction
  const side = heroSide(detail)
  const forecast = side === 'p1' ? p?.p1WinProb : p?.p2WinProb
  if (!p || forecast == null) return null

  const major = ensembleMajor(detail.modelVersion)
  const ml = mlName(detail.modelVersion)
  const forSide = (p1Prob: number | null) => p1Prob == null ? null : side === 'p1' ? p1Prob : 1 - p1Prob
  const probs = { elo: forSide(p.p1EloProb), ml: forSide(p.p1MlProb), market: forSide(p.p1MarketProb) }
  const points = probs.market == null ? null : gapPoints(forecast, probs.market)
  const recorded = Object.keys(p.ensembleWeights).length > 0
  const eloLeftOut = recorded && !isUsed(p, 'elo') ? eloLeftOutText(p, major) : null

  return {
    side,
    gap: points == null ? null : { points, text: gapText(points) },
    sentences: inputSentences({ prediction: p, tour: detail.tour, major, ml, forecast, probs, points, eloLeftOut }),
    eloLeftOut,
    inputs: (['elo', 'ml', 'market'] as const)
      .map(key => ({ key, prob: probs[key], used: recorded ? isUsed(p, key) : null })),
    details: {
      formula: formulaText(p, major, ml),
      eloSource: eloSource(detail, p, major),
      modelVersion: detail.modelVersion,
      time: forecastTime(detail),
    },
    warnings: warningTexts(p.qualityFlags, isUsed(p, 'ml')),
  }
}

/** Null when the forecast was stored without its weights, so the page makes no claim. */
export function usageLabel(explanation: ForecastExplanation | null, key: InputKey): 'Used' | 'Not used' | null {
  const used = explanation?.inputs.find(input => input.key === key)?.used
  return used == null ? null : used ? 'Used' : 'Not used'
}
