import { describe, expect, it } from 'vitest'
import { attachNflAlts, nflAltRow, nflLineNote } from '~/utils/nflBoardRows'

function line(lineId: number, overrides: Partial<Parameters<typeof attachNflAlts>[0][number]> = {}) {
  return { lineId, playerId: 1, market: 'receiving_yards', segment: 'full_game', oddsType: 'standard', line: 60, ...overrides }
}

describe('attachNflAlts', () => {
  it("puts a player's full-game goblins and demons under their standard row, goblins first", () => {
    const { byRow, attached } = attachNflAlts([line(1)], [
      line(2, { oddsType: 'demon', line: 75.5 }),
      line(3, { oddsType: 'goblin', line: 45.5 }),
      line(4, { oddsType: 'goblin', line: 30, segment: 'first_half' }),
      line(5, { oddsType: 'goblin', line: 40, playerId: 2 }),
      line(6, { oddsType: 'goblin', line: 40, market: 'receptions' }),
    ])
    expect(byRow.get(1)).toEqual([
      { line: '45.5', type: 'goblin', detail: null },
      { line: '75.5', type: 'demon', detail: null },
    ])
    expect([...attached].sort()).toEqual([2, 3])
  })

  it('attaches to the first standard row only when a player has two', () => {
    const { byRow } = attachNflAlts([line(1), line(7, { line: 61 })], [line(2, { oddsType: 'goblin', line: 45.5 })])
    expect(byRow.has(1)).toBe(true)
    expect(byRow.has(7)).toBe(false)
  })

  it('leaves a goblin of a player with no standard row in the other list', () => {
    expect(attachNflAlts([], [line(2, { oddsType: 'goblin' })]).attached.size).toBe(0)
  })
})

describe('nflLineNote', () => {
  it('names the payout and any partial-game segment', () => {
    expect(nflLineNote({ oddsType: 'standard', segment: 'full_game' })).toBe('standard')
    expect(nflLineNote({ oddsType: null, segment: 'full_game' })).toBe('standard')
    expect(nflLineNote({ oddsType: 'goblin', segment: 'full_game' })).toBe('goblin')
    expect(nflLineNote({ oddsType: 'standard', segment: 'first_half' })).toBe('1st half')
    expect(nflLineNote({ oddsType: 'demon', segment: 'q1' })).toBe('demon · 1st quarter')
  })
})

describe('nflAltRow', () => {
  it('turns a goblin or demon row into a chip, with its segment when it is not full-game', () => {
    expect(nflAltRow({ oddsType: 'goblin', segment: 'full_game', line: 45.5 })).toEqual({ line: '45.5', type: 'goblin', detail: null })
    expect(nflAltRow({ oddsType: 'demon', segment: 'first_half', line: 30 })).toEqual({ line: '30.0', type: 'demon', detail: '1st half' })
  })

  it('leaves standard and lineless rows alone', () => {
    expect(nflAltRow({ oddsType: 'standard', segment: 'first_half', line: 30 })).toBeNull()
    expect(nflAltRow({ oddsType: null, segment: 'full_game', line: 30 })).toBeNull()
    expect(nflAltRow({ oddsType: 'goblin', segment: 'full_game', line: null })).toBeNull()
  })
})
