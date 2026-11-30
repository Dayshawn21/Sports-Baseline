import { describe, expect, it } from 'vitest'
import type { NbaLineOnlyRecent, NbaPropLine } from '~/types/nba'
import { nbaLineOnlyValues, nbaModelledValues } from '~/utils/nbaBoardRows'
import { nbaPropGroups } from '~/utils/nbaProps'
import { DASH } from '~/utils/propRows'

function recent(...values: Array<number | null>): NbaLineOnlyRecent[] {
  return values.map((value, index) => ({ gameDate: `2026-11-${String(28 - index).padStart(2, '0')}`, opponent: 'NY', value }))
}

function line(overrides: Partial<NbaPropLine>): NbaPropLine {
  return {
    playerId: 1, playerName: 'Josh Giddey', position: 'G', team: 'CHI', market: 'assists', injury: null,
    oddsType: 'standard', line: 9, fetchedAt: '2026-11-29T16:30:00Z', recent: recent(8, 10, 12, 11, 7),
    projection: 9.8, gamesInSample: 20, priorMinutes: 33, gap: 0.8,
    pOver: 0.53, pUnder: 0.47, overProbabilityVersion: 'nba-pover-v1', flags: [], ...overrides,
  }
}

const card = (lines: NbaPropLine[]) => nbaPropGroups(lines)[0].cards[0]

describe('nbaModelledValues', () => {
  it('prints the standard line with its own gap and P(over), and the goblins and demons with model P(over)', () => {
    const values = nbaModelledValues(card([
      line({}),
      line({ oddsType: 'goblin', line: 6.5, gap: 3.3, pOver: 0.65 }),
      line({ oddsType: 'demon', line: 11.5, gap: -1.7, pOver: 0.35 }),
    ]))
    expect(values).toMatchObject({ standardLine: '9', model: '9.8', gap: '+0.8', pOver: '53%' })
    expect(values.alts).toEqual([
      { line: '6.5', type: 'goblin', detail: '65%' },
      { line: '11.5', type: 'demon', detail: '35%' },
    ])
    expect(values.lastFive.caption).toBe('3 of 5 over')
  })

  it('shows no standard line, gap or P(over) when only goblins and demons are posted', () => {
    const values = nbaModelledValues(card([
      line({ oddsType: 'goblin', line: 1.5, gap: 0.5, pOver: 0.6 }),
      line({ oddsType: 'demon', line: 2.5, gap: -0.5, pOver: 0.32 }),
    ]))
    expect(values).toMatchObject({ standardLine: null, model: '9.8', gap: DASH, pOver: DASH })
    expect(values.alts.map(alt => alt.detail)).toEqual(['60%', '32%'])
    expect(values.lastFive.caption).toBe('no standard line')
  })

  it('shows dashes for a player with no projection', () => {
    const values = nbaModelledValues(card([line({ projection: null, gap: null, pOver: null, pUnder: null, flags: ['few_prior_games'] })]))
    expect(values).toMatchObject({ standardLine: '9', model: DASH, gap: DASH, pOver: DASH })
  })

  it('leaves P(over) empty on a market without a fitted P(over)', () => {
    const values = nbaModelledValues(card([line({ market: 'points', line: 24.5, gap: -0.3, pOver: null, pUnder: null, flags: ['no_over_probability'] })]))
    expect(values).toMatchObject({ gap: '-0.3', pOver: DASH })
  })
})

describe('nbaLineOnlyValues', () => {
  it('prints lines and recent games with no model, gap or P(over)', () => {
    const values = nbaLineOnlyValues({
      playerId: 2, playerName: 'AJ Green', position: 'G', team: 'MIL', injury: null,
      rungs: [{ line: 1.5, oddsType: 'goblin' }, { line: 0.5, oddsType: 'standard' }],
      recent: recent(0, 2, 3, 0, 0), overCount: 2, count: 5,
    })
    expect(values).toMatchObject({ standardLine: '0.5', model: DASH, gap: DASH, pOver: DASH })
    expect(values.alts).toEqual([{ line: '1.5', type: 'goblin', detail: null }])
    expect(values.lastFive.caption).toBe('2 of 5 over')
  })
})
