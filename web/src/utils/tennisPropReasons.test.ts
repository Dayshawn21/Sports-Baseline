import { describe, expect, it } from 'vitest'
import type { PropEvidence, PropReasonRecentValue } from '~/types/tennis'
import { backgroundReasons, evidenceView as viewAt, hasReasons, reasonsChartSample, type EvidenceRow } from '~/utils/tennisPropReasons'

function recent(matchDate: string, value: number): PropReasonRecentValue {
  return { matchDate, opponentName: 'Iga Swiatek', surface: 'Hard', bestOf: 3, value }
}

describe('hasReasons', () => {
  it('opens for a stored PrizePicks line with a number', () => {
    expect(hasReasons({ id: 336871, source: 'prizepicks', line: '4.5' })).toBe(true)
  })

  it('stays closed for DraftKings, browser-built and number-less rows', () => {
    expect(hasReasons({ id: 12, source: 'draftkings', line: '20.5' })).toBe(false)
    expect(hasReasons({ id: -21, source: 'market', line: '-150' })).toBe(false)
    expect(hasReasons({ id: -103, source: 'model', line: null })).toBe(false)
    expect(hasReasons({ id: 336871, source: 'prizepicks', line: null })).toBe(false)
  })
})

describe('reasonsChartSample', () => {
  it('turns the oldest-first values into the newest-first chart sample', () => {
    const sample = reasonsChartSample([recent('2026-10-20', 6), recent('2026-10-27', 9)], 7.5)
    expect(sample.values.map(item => [item.gameDate, item.value])).toEqual([['2026-10-27', 9], ['2026-10-20', 6]])
    expect(sample.average).toBe(7.5)
  })

  it('keeps a value on the line', () => {
    expect(reasonsChartSample([recent('2026-10-20', 7)], 7).values).toHaveLength(1)
  })

  it('has no average for an empty history', () => {
    expect(reasonsChartSample([], 7.5)).toEqual({ average: null, values: [] })
  })
})

const evidence: PropEvidence = {
  source: 'prizepicks', lineSeenAt: '2027-01-10T14:05:00Z', calculatedAt: '2027-01-10T14:15:00Z',
  projection: 7.92, status: 'ok', matches: 23, statsSurface: 'Hard', statsComputedAt: '2027-01-10T09:00:00Z',
  lengthSource: 'book', matchLength: 23.5, formula: '11.2% × 68.0 × 1.04 × 1.00 = about 7.9', inputs: [], notes: [],
  matchStarted: false,
}
const row = { statAvg: 7.92, projectionStatus: 'ok' }
const NOW = Date.parse('2027-01-10T14:16:00Z')
const evidenceView = (found: PropEvidence, board: EvidenceRow, now = NOW) => viewAt(found, board, now)

describe('evidenceView', () => {
  it('reads a book-length projection in plain text, in the local zone', () => {
    expect(evidenceView(evidence, row)).toEqual({
      source: 'PrizePicks',
      seen: 'Last seen 8:05 AM CT',
      projection: '7.9',
      problem: null,
      sample: '23 matches',
      sampleCourt: 'Hard courts, last 52 weeks',
      length: '23.5 games',
      lengthSource: 'From a book total',
      calculated: 'Calculated 8:15 AM CT using the latest data available then.',
      past: false,
      change: null,
    })
  })

  it('names a model length, and says when the stat does not use one', () => {
    expect(evidenceView({ ...evidence, lengthSource: 'model', matchLength: 25.8 }, row)).toMatchObject({ length: '25.8 games', lengthSource: 'Model estimate' })
    expect(evidenceView({ ...evidence, lengthSource: null, matchLength: null }, row)).toMatchObject({ length: 'Not used', lengthSource: 'This stat ignores it' })
  })

  it('names an all-court sample, a single match and a missing sample', () => {
    expect(evidenceView({ ...evidence, statsSurface: null }, row).sampleCourt).toBe('All courts, last 52 weeks')
    expect(evidenceView({ ...evidence, matches: 1 }, row).sample).toBe('1 match')
    expect(evidenceView({ ...evidence, matches: null, statsSurface: null }, row)).toMatchObject({ sample: 'None stored', sampleCourt: null })
  })

  it.each([
    ['missing_player', 'Player not linked'],
    ['missing_match', 'Match not linked'],
    ['missing_stats', 'No rolling stats'],
    ['unsupported_stat', 'This market has no projection'],
    ['something_new', 'No projection available'],
  ])('explains %s without claiming a match length', (status, problem) => {
    const view = evidenceView({ ...evidence, projection: null, status, lengthSource: null, matchLength: null }, { ...row, projectionStatus: status })
    expect(view).toMatchObject({ projection: null, problem, length: null, lengthSource: null, change: null })
  })

  it('names both numbers when they differ, without claiming which is newer', () => {
    expect(evidenceView(evidence, { ...row, statAvg: 7.6 }).change).toBe('The board shows 7.6 and these details show 7.9, because they loaded at different times.')
    expect(evidenceView(evidence, { ...row, statAvg: null }).change).toBe('The board shows no projection and these details show 7.9, because they loaded at different times.')
    expect(evidenceView({ ...evidence, projection: null, status: 'missing_stats' }, row).change).toBe('The board shows 7.9 and these details show no projection, because they loaded at different times.')
  })

  it('dates a cached answer read after midnight, beside a newer board', () => {
    const cached = { ...evidence, lineSeenAt: '2027-01-11T05:50:00Z', calculatedAt: '2027-01-11T05:58:00Z' }
    const view = evidenceView(cached, { ...row, statAvg: 8.4 }, Date.parse('2027-01-11T06:02:00Z'))
    expect(view.calculated).toBe('Calculated Sun, Jan 10 · 11:58 PM CT using the latest data available then.')
    expect(view.seen).toBe('Last seen Sun, Jan 10 · 11:50 PM CT')
    expect(view.change).toBe('The board shows 8.4 and these details show 7.9, because they loaded at different times.')
    expect(view.change).not.toMatch(/now|updated|then/i)
  })

  it('ignores a difference that does not show at one decimal', () => {
    expect(evidenceView(evidence, { ...row, statAvg: 7.94 }).change).toBeNull()
  })

  it('does not call a number the board could not stand behind a change', () => {
    const unlinked = { ...evidence, projection: null, status: 'missing_match' }
    expect(evidenceView(unlinked, { ...row, statAvg: 5.1, projectionStatus: 'missing_match' }).change).toBeNull()
  })

  it('warns when the API says the match had started, and on a line from an earlier day', () => {
    expect(evidenceView({ ...evidence, matchStarted: true }, row).past).toBe(true)
    expect(evidenceView({ ...evidence, lineSeenAt: '2027-01-08T14:05:00Z' }, row)).toMatchObject({ past: true, seen: 'Last seen Fri, Jan 8 · 8:05 AM CT' })
    expect(evidenceView(evidence, row).past).toBe(false)
  })
})

describe('backgroundReasons', () => {
  const items = [{ key: 'projection', text: 'Model projects 9.4' }, { key: 'hit_rate', text: 'Cleared 8 of 10' }]

  it('drops the projection only when the evidence already shows it', () => {
    expect(backgroundReasons(items, evidence)).toEqual([items[1]])
    expect(backgroundReasons(items, undefined)).toEqual(items)
  })
})
