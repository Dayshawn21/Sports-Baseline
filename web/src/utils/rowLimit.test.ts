import { describe, expect, it } from 'vitest'
import { ALL_ROWS, ROW_STEP, parseRowLimit, shownRowCount, withRowLimit } from '~/utils/rowLimit'

const params = (query: string) => new URLSearchParams(query)

describe('parseRowLimit', () => {
  it('reads a step count or all', () => {
    expect(parseRowLimit(params('show=40'))).toBe(40)
    expect(parseRowLimit(params('show=all'))).toBe(ALL_ROWS)
  })

  it('falls back to one step for anything else', () => {
    for (const query of ['', 'show=', 'show=0', 'show=33', 'show=-20', 'show=abc', 'show=20.5', 'show=1e3', 'show=99999999999999999999']) {
      expect(parseRowLimit(params(query))).toBe(ROW_STEP)
    }
  })
})

describe('shownRowCount', () => {
  it('never passes the total', () => {
    expect(shownRowCount(20, 79)).toBe(20)
    expect(shownRowCount(80, 79)).toBe(79)
    expect(shownRowCount(ALL_ROWS, 349)).toBe(349)
    expect(shownRowCount(20, 0)).toBe(0)
  })
})

describe('withRowLimit', () => {
  it('round trips and keeps other params', () => {
    const next = withRowLimit(params('market=points&player=A&player=B'), 40)
    expect(next.toString()).toBe('market=points&player=A&player=B&show=40')
    expect(parseRowLimit(withRowLimit(next, ALL_ROWS))).toBe(ALL_ROWS)
  })

  it('leaves the default out and does not change its input', () => {
    const start = params('show=60&date=2026-12-25')
    expect(withRowLimit(start, ROW_STEP).toString()).toBe('date=2026-12-25')
    expect(start.get('show')).toBe('60')
  })
})
