import { describe, expect, it } from 'vitest'
import type { NhlLineOnlyLine, NhlProjection } from '~/types/nhl'
import { nhlRowValues, sharedModelNotes } from '~/utils/nhlBoardRows'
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
