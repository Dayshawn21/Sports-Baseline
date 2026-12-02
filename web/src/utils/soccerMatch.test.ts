import { describe, expect, it } from 'vitest'
import type { SoccerPriceStep } from '~/types/soccer'
import { pct, soccerMovementChart } from '~/utils/soccerMatch'

const KICK_OFF = '2026-12-05T15:00:00Z'
const BEFORE = new Date('2026-12-04T12:00:00Z')
const AFTER = new Date('2026-12-05T18:00:00Z')

function step(fetchedAt: string, home: number, draw: number, away: number): SoccerPriceStep {
  return {
    fetchedAt, homeOdds: 100, drawOdds: 250, awayOdds: 300,
    homeProbability: home, drawProbability: draw, awayProbability: away,
  }
}

const OPEN = step('2026-12-03T00:00:00Z', 0.5, 0.25, 0.25)
const MOVED = step('2026-12-04T00:00:00Z', 0.56, 0.24, 0.2)

describe('soccerMovementChart', () => {
  it('draws nothing with fewer than two snapshots', () => {
    expect(soccerMovementChart([], KICK_OFF, BEFORE)).toBeNull()
    expect(soccerMovementChart([OPEN], KICK_OFF, BEFORE)).toBeNull()
  })

  it('names each outcome\'s opening and latest probability and counts the moves', () => {
    const chart = soccerMovementChart([OPEN, MOVED], KICK_OFF, BEFORE)!
    expect(chart.series.map(series => [series.outcome, series.open, series.current])).toEqual([
      ['home', 0.5, 0.56], ['draw', 0.25, 0.24], ['away', 0.25, 0.2],
    ])
    expect(chart.moves).toBe(1)
  })

  it('runs to now before kick-off and stops at kick-off after it', () => {
    expect(soccerMovementChart([OPEN, MOVED], KICK_OFF, BEFORE)!.endMs).toBe(BEFORE.getTime())
    expect(soccerMovementChart([OPEN, MOVED], KICK_OFF, AFTER)!.endMs).toBe(Date.parse(KICK_OFF))
  })

  it('holds each price until the next change, as a step line inside the plot', () => {
    const home = soccerMovementChart([OPEN, MOVED], KICK_OFF, BEFORE)!.series[0]
    expect(home.points).toHaveLength(4)
    expect(home.points[1].y).toBe(home.points[0].y)
    expect(home.points[2].x).toBe(home.points[1].x)
    expect(home.points[3].x).toBe(1)
    for (const point of home.points) {
      expect(point.x).toBeGreaterThanOrEqual(0)
      expect(point.y).toBeGreaterThanOrEqual(0)
      expect(point.y).toBeLessThanOrEqual(1)
    }
    expect(home.points[3].y).toBeLessThan(home.points[0].y)
  })

  it('keeps a small move from filling the plot', () => {
    const even = step('2026-12-03T00:00:00Z', 0.34, 0.33, 0.33)
    const chart = soccerMovementChart([even, step('2026-12-04T00:00:00Z', 0.35, 0.33, 0.32)], KICK_OFF, BEFORE)!
    const ys = chart.series.flatMap(series => series.points.map(point => point.y))
    expect(Math.max(...ys) - Math.min(...ys)).toBeLessThan(0.5)
  })

  it('skips snapshots with an unreadable time', () => {
    expect(soccerMovementChart([OPEN, { ...MOVED, fetchedAt: 'not a time' }], KICK_OFF, BEFORE)).toBeNull()
  })
})

describe('pct', () => {
  it('writes a probability as a one-decimal percentage', () => {
    expect(pct(0.4405)).toBe('44.0%')
    expect(pct(1)).toBe('100.0%')
  })
})
