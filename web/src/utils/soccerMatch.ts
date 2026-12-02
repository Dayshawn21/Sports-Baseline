import type { SoccerPriceStep } from '~/types/soccer'

export type SoccerOutcome = 'home' | 'draw' | 'away'

export const SOCCER_OUTCOMES: readonly SoccerOutcome[] = ['home', 'draw', 'away']

const PROBABILITY: Record<SoccerOutcome, 'homeProbability' | 'drawProbability' | 'awayProbability'> = {
  home: 'homeProbability', draw: 'drawProbability', away: 'awayProbability',
}

/** Keeps a price that barely moves from filling the plot and reading as a big swing: 10 points at least. */
const MIN_SPAN = 0.1

export interface SoccerMovementSeries {
  outcome: SoccerOutcome
  /** Step vertices as 0-1 plot fractions: a price holds until the next change. */
  points: Array<{ x: number, y: number }>
  open: number
  current: number
}

export interface SoccerMovementChart {
  startMs: number
  endMs: number
  series: SoccerMovementSeries[]
  /** Price changes after the first snapshot. */
  moves: number
}

/**
 * The three de-vigged probabilities over time, on one shared scale. Null with fewer than two steps,
 * since one price has no movement to draw. The chart runs to kick-off, or to now while kick-off is ahead.
 */
export function soccerMovementChart(steps: readonly SoccerPriceStep[], startUtc: string | null, now: Date): SoccerMovementChart | null {
  const timed = steps.map(step => ({ step, at: Date.parse(step.fetchedAt) })).filter(entry => Number.isFinite(entry.at))
  if (timed.length < 2) return null
  const startMs = timed[0].at
  const last = timed[timed.length - 1].at
  const kickoff = startUtc === null ? Number.NaN : Date.parse(startUtc)
  const endMs = Math.max(last, Number.isFinite(kickoff) ? Math.min(kickoff, now.getTime()) : now.getTime())
  const values = timed.flatMap(({ step }) => SOCCER_OUTCOMES.map(outcome => step[PROBABILITY[outcome]]))
  const middle = (Math.max(...values) + Math.min(...values)) / 2
  const span = Math.max(Math.max(...values) - Math.min(...values), MIN_SPAN)
  const low = Math.max(0, Math.min(middle - span / 2, 1 - span))
  const x = (at: number) => endMs === startMs ? 0 : (at - startMs) / (endMs - startMs)
  const clamp = (value: number) => Math.min(1, Math.max(0, value))
  const y = (probability: number) => clamp(1 - (probability - low) / span)
  const series = SOCCER_OUTCOMES.map(outcome => {
    const key = PROBABILITY[outcome]
    const vertices = timed.flatMap(({ step, at }, index) => index === 0
      ? [{ at, value: step[key] }]
      : [{ at, value: timed[index - 1].step[key] }, { at, value: step[key] }])
    vertices.push({ at: endMs, value: timed[timed.length - 1].step[key] })
    return {
      outcome,
      points: vertices.map(vertex => ({ x: x(vertex.at), y: y(vertex.value) })),
      open: timed[0].step[key],
      current: timed[timed.length - 1].step[key],
    }
  })
  return { startMs, endMs, series, moves: timed.length - 1 }
}

/** "44.0%" for a probability in 0-1. */
export function pct(probability: number): string {
  return `${(probability * 100).toFixed(1)}%`
}
