import { describe, expect, it } from 'vitest'
import { DASH, dash, isStandardLine, lastFive, splitStandardLine } from '~/utils/propRows'

describe('isStandardLine', () => {
  it('treats standard and an untyped line as standard, and goblin, demon or other types as not', () => {
    expect(isStandardLine('standard')).toBe(true)
    expect(isStandardLine(null)).toBe(true)
    expect(isStandardLine('goblin')).toBe(false)
    expect(isStandardLine('demon')).toBe(false)
    expect(isStandardLine('unpriced')).toBe(false)
  })
})

describe('splitStandardLine', () => {
  const rung = (line: number, oddsType: string | null) => ({ line, oddsType })

  it('keeps the standard line as the main line and lists goblins then demons by line', () => {
    const split = splitStandardLine([rung(9.5, 'demon'), rung(6.5, 'goblin'), rung(9, 'standard'), rung(7.5, 'goblin'), rung(11.5, 'demon')])
    expect(split.standard).toEqual(rung(9, 'standard'))
    expect(split.alts.map(alt => [alt.line, alt.oddsType])).toEqual([[6.5, 'goblin'], [7.5, 'goblin'], [9.5, 'demon'], [11.5, 'demon']])
  })

  it('never promotes a goblin or demon when no standard line is posted', () => {
    const split = splitStandardLine([rung(1.5, 'goblin'), rung(2.5, 'demon')])
    expect(split.standard).toBeNull()
    expect(split.alts.map(alt => alt.oddsType)).toEqual(['goblin', 'demon'])
  })

  it('leaves out line types that are neither standard nor goblin nor demon', () => {
    expect(splitStandardLine([rung(3, 'standard'), rung(4, 'unpriced')]).alts).toEqual([])
  })

  it('takes the first standard line when two are posted', () => {
    expect(splitStandardLine([rung(4, 'standard'), rung(5, 'standard')]).standard).toEqual(rung(4, 'standard'))
  })
})

describe('lastFive', () => {
  it('reads the newest five games oldest first and counts those over the standard line', () => {
    const result = lastFive([8, 10, 12, 11, 7, 30], 9)
    expect(result.bars.map(bar => [bar.value, bar.over])).toEqual([[7, false], [11, true], [12, true], [10, true], [8, false]])
    expect(result.caption).toBe('3 of 5 over')
  })

  it('counts a value equal to the line as not over', () => {
    expect(lastFive([9, 9], 9).caption).toBe('0 of 2 over')
  })

  it('says so when there is no standard line or no games', () => {
    expect(lastFive([4, 5], null).caption).toBe('no standard line')
    expect(lastFive([4, 5], null).bars.every(bar => !bar.over)).toBe(true)
    expect(lastFive([], 4).caption).toBe('Not enough games')
  })

  it('scales the bars to the largest of the values and the line', () => {
    const { bars } = lastFive([5, 10], 20)
    expect(bars.map(bar => bar.heightPct)).toEqual([50, 25])
    expect(lastFive([0, 0], null).bars.map(bar => bar.heightPct)).toEqual([0, 0])
  })
})

describe('dash', () => {
  it('shows a dash for a missing value and passes real text through', () => {
    expect(dash(null)).toBe(DASH)
    expect(dash(undefined)).toBe(DASH)
    expect(dash('--')).toBe(DASH)
    expect(dash('')).toBe(DASH)
    expect(dash('+1.2')).toBe('+1.2')
  })
})
