import { describe, expect, it } from 'vitest'
import type { NhlLineOnlyLine, NhlProjection } from '~/types/nhl'
import { nhlOtherLines, nhlRowValues, sharedModelNotes } from '~/utils/nhlBoardRows'
import { nhlPropListGroups } from '~/utils/nhlLineOnly'
import { DASH } from '~/utils/propRows'

function line(overrides: Partial<NhlLineOnlyLine> = {}): NhlLineOnlyLine {
  return {
    provider: 'prizepicks', providerPropId: 'a', playerId: 7, playerName: 'Player', position: 'C', team: 'TOR',
    market: 'shots_on_goal', oddsType: 'standard', line: 2.5, fetchedAt: '2026-11-29T12:00:00Z',
    projection: { modelVersion: 'nhl-reference-v1', value: 3.1, gamesInSample: 20, gap: 0.6, pOver: 0.58, flags: [] }, ...overrides,
  }
}

const row = (lines: NhlLineOnlyLine[]) => nhlPropListGroups(lines)[0].rows[0]

describe('nhlRowValues', () => {
  it('prints the standard line with its gap and P(over), and alternates with their gap only', () => {
    const values = nhlRowValues(row([
      line(),
      line({ providerPropId: 'b', oddsType: 'goblin', line: 1.5, projection: { modelVersion: 'nhl-reference-v1', value: 3.1, gamesInSample: 20, gap: 1.6, pOver: 0.8, flags: [] } }),
    ]))
    expect(values).toMatchObject({ standardLine: '2.5', model: '3.1', gap: '+0.6', pOver: '58%' })
    expect(values.alts).toEqual([{ line: '1.5', type: 'goblin', detail: 'gap +1.6' }])
  })

  it('shows none posted, with no gap or P(over), when only alternates are up', () => {
    const values = nhlRowValues(row([line({ oddsType: 'demon', line: 3.5, projection: { modelVersion: 'nhl-reference-v1', value: 3.1, gamesInSample: 20, gap: -0.4, pOver: 0.3, flags: [] } })]))
    expect(values).toMatchObject({ standardLine: null, model: '3.1', gap: DASH, pOver: DASH })
    expect(values.alts.map(alt => alt.type)).toEqual(['demon'])
  })

  it('shows dashes when there is no projection', () => {
    const values = nhlRowValues(row([line({ projection: { modelVersion: 'nhl-reference-v1', value: null, gamesInSample: 2, gap: null, pOver: null, flags: ['few_prior_games'] } })]))
    expect(values).toMatchObject({ model: DASH, gap: DASH, pOver: DASH })
    expect(values.modelNotes).toEqual(['Too few games'])
  })
})

describe('nhlRowValues with adopted picks', () => {
  const lines = [line(), line({ providerPropId: 'b', oddsType: 'goblin', line: 1.5 }), line({ providerPropId: 'c', oddsType: 'demon', line: 1.5 })]
  const picked = { providerPropId: 'b', oddsType: 'goblin' as const, line: 1.5, side: 'over' as const, probability: 0.8857, breakEven: 0.7576, margin: 0.1281 }

  it('marks the picked rung only, with its side, probability and margin', () => {
    const values = nhlRowValues(row(lines), [picked])
    expect(values.alts).toEqual([
      { line: '1.5', type: 'goblin', detail: 'gap +0.6', validated: { side: 'OVER', detail: 'P(over) 88.6% ·\u00a0+12.8\u00a0pts' } },
      { line: '1.5', type: 'demon', detail: 'gap +0.6' },
    ])
    expect(values.standardPick).toBeNull()
    expect(values).toMatchObject({ standardLine: '2.5', gap: '+0.6', pOver: '58%' })
  })

  it('puts a standard pick on the standard line, not on a chip', () => {
    const values = nhlRowValues(row(lines), [{ ...picked, providerPropId: 'a', oddsType: 'standard', line: 2.5, side: 'under', probability: 0.62, margin: 0.0426 }])
    expect(values.standardPick).toEqual({ side: 'UNDER', detail: 'P(under) 62.0% ·\u00a0+4.3\u00a0pts' })
    expect(values.alts.some(alt => alt.validated)).toBe(false)
  })

  it('never puts a pick on another standard line beside the one the row prints', () => {
    const values = nhlRowValues(row(lines), [{ ...picked, providerPropId: 'z', oddsType: 'standard', line: 3.5 }])
    expect(values).toMatchObject({ standardLine: '2.5', standardPick: null })
  })
})

describe('nhlOtherLines', () => {
  const lines = [line(), line({ providerPropId: 'b', oddsType: 'goblin', line: 0.5 }), line({ providerPropId: 'd', oddsType: 'goblin', line: 1.5 }), line({ providerPropId: 'c', oddsType: 'demon', line: 3.5 })]
  const picked = { providerPropId: 'b', oddsType: 'goblin' as const, line: 0.5, side: 'over' as const, probability: 0.8857, breakEven: 0.7576, margin: 0.1281 }

  it('takes the picked rung out of the gray labels and into a chip', () => {
    const others = nhlOtherLines(row(lines), [picked])
    expect(others.validated.map(alt => [alt.line, alt.type, alt.validated?.side])).toEqual([['0.5', 'goblin', 'OVER']])
    expect(others.labels).toEqual(['Goblin 1.5 (+0.6)', 'Demon 3.5 (+0.6)'])
  })

  it('leaves every rung gray without a pick, or when the pick is the standard line', () => {
    const gray = { validated: [], labels: ['Goblin 0.5 (+0.6)', 'Goblin 1.5 (+0.6)', 'Demon 3.5 (+0.6)'] }
    expect(nhlOtherLines(row(lines), [])).toEqual(gray)
    expect(nhlOtherLines(row(lines), [{ ...picked, providerPropId: 'a', oddsType: 'standard', line: 2.5 }])).toEqual(gray)
  })
})

describe('sharedModelNotes', () => {
  const projection = (value: number | null, flags: NhlProjection['flags']): NhlProjection =>
    ({ modelVersion: 'nhl-reference-v1', value, gamesInSample: 20, gap: null, pOver: null, flags })

  it('lifts a note every shown projection carries, ignoring rows with no number', () => {
    expect(sharedModelNotes([
      projection(2.5, ['injury_context_stale']), projection(1.6, ['injury_listed', 'injury_context_stale']), projection(null, ['low_toi']),
    ])).toEqual(['Injury report is stale'])
  })

  it('leaves notes on their rows when one projection lacks them', () => {
    expect(sharedModelNotes([projection(2.5, ['injury_context_stale']), projection(1.6, [])])).toEqual([])
  })

  it('leaves a single projection and an empty board alone', () => {
    expect(sharedModelNotes([projection(2.5, ['injury_context_stale']), projection(null, ['low_toi'])])).toEqual([])
    expect(sharedModelNotes([])).toEqual([])
  })
})
