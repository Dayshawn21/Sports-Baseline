import { describe, expect, it } from 'vitest'
import { SPORT_STATUS } from '~/pages/howItWorksContent'
import { SLATE_LEGENDS, type SlateLegendContent, tennisLegend } from '~/utils/slateLegend'
import { SPORTS } from '~/utils/sportNav'

function legendText(legend: SlateLegendContent): string[] {
  return [...legend.parts.flatMap(part => [part.label, part.text]), ...legend.pick]
}

describe('SLATE_LEGENDS', () => {
  it.each(SPORTS.map(sport => sport.code))('gives %s at least one part and one pick sentence', code => {
    expect(SLATE_LEGENDS[code].parts.length).toBeGreaterThan(0)
    expect(SLATE_LEGENDS[code].pick.length).toBeGreaterThan(0)
  })

  it('never states a clock time, which the period line owns', () => {
    const text = SPORTS.flatMap(sport => legendText(SLATE_LEGENDS[sport.code]))
    expect(text.filter(line => /\d:\d\d/.test(line))).toEqual([])
  })

  it('opens with "no picks" for every sport How it works lists with none', () => {
    const noPicks = SPORTS.map(sport => sport.code).filter(code => SPORT_STATUS[code].picks === 'None.')
    expect(noPicks).toEqual(['nfl', 'nba', 'soccer'])
    for (const code of noPicks) expect(SLATE_LEGENDS[code].pick[0]).toMatch(/^No .*picks/)
  })

  it('keeps internal plan codes such as "(27j)" out of the copy', () => {
    const text = [...SPORTS.flatMap(sport => legendText(SLATE_LEGENDS[sport.code])), ...legendText(tennisLegend('DraftKings'))]
    expect(text.filter(line => /\(\d+[a-z]\d*\)/.test(line))).toEqual([])
  })

  it('defines the NFL prop gap in units, its percentage against a typical line, the strip order, and reference only', () => {
    const pick = SLATE_LEGENDS.nfl.pick.join(' ')
    expect(pick).toMatch(/prop gap is the model's projection minus the prop line, in the stat's units/)
    expect(pick).toMatch(/percentage beside it sizes that gap against a typical line/)
    expect(pick).toMatch(/Top gaps lists one line per player: lines with 8 or more games of history first, then the largest percentage/)
    expect(pick).toMatch(/Gaps are reference only/)
    expect(pick).toMatch(/Q and D count questionable and doubtful/)
  })

  it('names the NHL book order once, since the slate cells no longer show a book', () => {
    const text = legendText(SLATE_LEGENDS.nhl).join(' ')
    for (const book of ['DraftKings', 'FanDuel', 'bet365']) expect(text.split(book)).toHaveLength(2)
  })

  it('never says NHL serves no projection, since nhl-reference-v1 is served gray', () => {
    const text = [...legendText(SLATE_LEGENDS.nhl), ...Object.values(SPORT_STATUS.nhl)].join(' ')
    expect(text).not.toMatch(/no projection/i)
    expect(SLATE_LEGENDS.nhl.pick).toContain('Gaps are reference only and stay gray until a forward check on later games passes for that kind of prop.')
  })
})

describe('NHL picks copy', () => {
  it('sends the slate reader to the props board, and names what is a pick, what failed and the assumed payout', () => {
    expect(SLATE_LEGENDS.nhl.pick[0]).toBe('No picks on this slate; validated prop lines are on the NHL props board.')
    expect(SPORT_STATUS.nhl.picks).toMatch(/^Goblin overs .* at least 3 points/)
    expect(SPORT_STATUS.nhl.status).toMatch(/standard unders and demon overs failed/i)
    expect(SPORT_STATUS.nhl.status).toMatch(/1\.32x/)
  })
})

describe('tennisLegend', () => {
  it('says EV appears only with a stored book price, never that every pick carries one', () => {
    const pick = tennisLegend('PrizePicks').pick.join(' ')
    expect(pick).not.toMatch(/carry their expected value/)
    expect(pick).toMatch(/expected value only when a book price is stored/)
    expect(pick).toMatch(/Model lean .* gray/)
    expect(pick).toMatch(/model estimate, not validated/)
  })

  it('defines the gap by player and unit, and what an equal model means', () => {
    const pick = tennisLegend('PrizePicks').pick.join(' ')
    expect(pick).toMatch(/Gap is the model's win probability minus the market's for the first player listed, in percentage points/)
    expect(pick).toMatch(/Model = Market/)
  })

  it('names the active prop source', () => {
    expect(tennisLegend('DraftKings').parts[0]).toEqual({ label: 'Props', text: 'DraftKings' })
    expect(SLATE_LEGENDS.tennis.parts[0].text).toBe('PrizePicks')
  })
})
