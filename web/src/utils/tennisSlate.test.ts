import { describe, expect, it } from 'vitest'
import type { BestPick, MatchPrediction, PropLine } from '~/types/tennis'
import type { UnifiedTennisMatch } from '~/utils/unifiedTennis'
import { OTHER_TOURNAMENT, featuredPicks, filterByTourTab, fmtEv, isGroupedSort, gapCell, gapCountPart, gapRows, matchAnalysisPath, modelGap, modelLeanCell, tableGroups, groupByTournament, slateDayTime, slateRow, slateRows, tennisDigest, tennisRemainingLine, tourTone } from '~/utils/tennisSlate'

function prediction(over: Partial<MatchPrediction> = {}): MatchPrediction {
  return {
    matchId: 1,
    startUtc: '2026-09-28T10:30:00Z',
    p1Name: 'Jakub Mensik',
    p2Name: 'Ben Shelton',
    tour: 'ATP',
    surface: 'Hard',
    tournament: 'Tokyo',
    round: 'R16',
    p1WinProb: 0.524,
    p2WinProb: 0.476,
    p1EloProb: 0.498,
    p1MlProb: 0.541,
    p1MarketProb: 0.456,
    ensembleWeights: {},
    qualityFlags: [],
    p1OddsAmerican: 128,
    p2OddsAmerican: -150,
    h2hP1Wins: 1,
    h2hP2Wins: 0,
    ...over,
  }
}

// Clears isPricedBestBet for STRONG: EV >= 10, Kelly >= 0.02, priced.
function bestBet(over: Partial<BestPick> = {}): BestPick {
  return {
    pickType: 'moneyline',
    label: 'Moneyline',
    pick: 'Mensik ML (+128)',
    playerName: 'Jakub Mensik',
    edgePct: 6.8,
    confidence: 'STRONG',
    reasoning: 'model over market',
    oddsAmerican: 128,
    evPct: 14.2,
    kellyFraction: 0.04,
    ...over,
  }
}

// Unpriced, so it is an angle, never a best bet.
function angle(over: Partial<BestPick> = {}): BestPick {
  return bestBet({ pickType: 'derived', pick: 'Set score 2-0', oddsAmerican: null, evPct: null, kellyFraction: null, ...over })
}

function prop(over: Partial<PropLine> = {}): PropLine {
  return {
    id: 1,
    playerId: 10,
    playerName: 'Jakub Mensik',
    matchId: null,
    source: 'prizepicks',
    statType: 'aces',
    line: '9.5',
    oddsType: 'standard',
    fetchedAt: '2026-09-28T08:00:00Z',
    startTime: '2026-09-28T10:30:00Z',
    pOver: 0.62,
    pUnder: 0.38,
    confidence: 'STRONG',
    ...over,
  }
}

function match(over: Partial<UnifiedTennisMatch> = {}): UnifiedTennisMatch {
  return {
    key: 'm1',
    matchId: 1,
    prediction: prediction(),
    bestMatch: null,
    bestPicks: [],
    props: [],
    inferredPropLink: false,
    ...over,
  }
}

describe('matchAnalysisPath', () => {
  it('uses the canonical ID for matches and linked props without predictions', () => {
    expect(matchAnalysisPath(match({ matchId: 91823 }))).toBe('/tennis/match/91823')
    expect(matchAnalysisPath(match({ matchId: 91823, prediction: null }))).toBe('/tennis/match/91823')
    expect(tennisDigest([{ match: match({ matchId: 91823 }), pick: bestBet() }])[0].analysisPath)
      .toBe('/tennis/match/91823')
  })

  it('gives unlinked props no path, and no digest box, even when their key resembles a match ID', () => {
    expect(matchAnalysisPath(match({ matchId: null, key: 'm-91823', prediction: null }))).toBeNull()
    expect(tennisDigest([{ match: match({ matchId: null, key: 'm-91823' }), pick: bestBet() }])).toEqual([])
  })
})

describe('slateRow', () => {
  it('carries both players, each probability pair, the odds, and a best bet', () => {
    const row = slateRow(match({ bestPicks: [bestBet()] }))
    expect(row.players).toEqual(['Jakub Mensik', 'Ben Shelton'])
    expect(row.model).toEqual([0.524, 0.476])
    expect(row.market?.[0]).toBe(0.456)
    expect(row.market?.[1]).toBeCloseTo(0.544)
    expect(row.odds).toEqual([128, -150])
    expect(row.primaryPick?.pick).toBe('Mensik ML (+128)')
    expect(row.primaryIsBestBet).toBe(true)
  })

  it('falls back to an angle, marked as not a best bet, so its EV is never shown', () => {
    const row = slateRow(match({ bestPicks: [angle()] }))
    expect(row.primaryPick?.pick).toBe('Set score 2-0')
    expect(row.primaryIsBestBet).toBe(false)
  })

  it('has no pick when the match has neither a best bet nor an angle', () => {
    const row = slateRow(match())
    expect(row.primaryPick).toBeNull()
    expect(row.primaryIsBestBet).toBe(false)
  })

  it('falls back to the first prop in board order, never the highest-EV one (48f)', () => {
    const row = slateRow(match({ props: [prop({ id: 1, evPct: 4 }), prop({ id: 2, statType: 'total_games', evPct: 16.7 }), prop({ id: 3, evPct: null })] }))
    expect(row.primaryPick).toBeNull()
    expect(row.primaryProp?.id).toBe(1)
  })

  it('leaves a probability pair null when the prediction lacks it, instead of inventing a 50/50', () => {
    const row = slateRow(match({ prediction: prediction({ p1MlProb: null, p1EloProb: null }) }))
    expect(row.ml).toBeNull()
    expect(row.elo).toBeNull()
    expect(row.model).not.toBeNull()
  })

  it('builds a prop-only row from the prop players, with no probabilities or tournament', () => {
    const row = slateRow(match({
      key: 'props:mensik',
      matchId: null,
      prediction: null,
      props: [prop(), prop({ id: 2, statType: 'double_faults' })],
    }))
    expect(row.players).toEqual(['Jakub Mensik', null])
    expect(row.model).toBeNull()
    expect(row.tournament).toBeNull()
    expect(row.startUtc).toBe('2026-09-28T10:30:00Z')
    expect(row.propCount).toBe(2)
  })

  it('shows the same quality flags the workspace does', () => {
    const row = slateRow(match({ prediction: prediction({ qualityFlags: ['market_stale'] }) }))
    expect(row.flags).toEqual(['market_stale'])
  })
})

describe('groupByTournament', () => {
  it('orders groups by their first row and keeps rows in the input sort order', () => {
    const rows = slateRows([
      match({ key: 'a', prediction: prediction({ tournament: 'Beijing' }) }),
      match({ key: 'b', prediction: prediction({ tournament: 'Tokyo' }) }),
      match({ key: 'c', prediction: prediction({ tournament: 'Beijing' }) }),
    ])
    const groups = groupByTournament(rows)
    expect(groups.map((group) => group.tournament)).toEqual(['Beijing', 'Tokyo'])
    expect(groups[0].rows.map((row) => row.key)).toEqual(['a', 'c'])
  })

  it('puts rows without a tournament under Other', () => {
    const groups = groupByTournament(slateRows([match({ key: 'p', prediction: null, props: [prop()] })]))
    expect(groups).toEqual([{ tournament: OTHER_TOURNAMENT, rows: [expect.objectContaining({ key: 'p' })] }])
  })
})

describe('fmtEv', () => {
  it('signs positive and negative EV to one decimal', () => {
    expect(fmtEv(61.25)).toBe('+61.3%')
    expect(fmtEv(-6.4)).toBe('-6.4%')
    expect(fmtEv(0)).toBe('0.0%')
  })

  it('shows a dash when the pick is unpriced', () => {
    expect(fmtEv(null)).toBe('—')
    expect(fmtEv(Number.NaN)).toBe('—')
  })
})

describe('filterByTourTab', () => {
  const rows = slateRows([
    match({ key: 'atp', prediction: prediction({ tour: 'ATP' }) }),
    match({ key: 'wta', prediction: prediction({ tour: 'WTA', tourLabel: 'WTA' }) }),
    match({ key: 'ch', prediction: prediction({ tour: 'CHALLENGER', tourLabel: 'Challenger' }) }),
    match({ key: 'w125', prediction: prediction({ tour: 'CHALLENGER', tourLabel: 'WTA 125' }) }),
    match({ key: 'props', prediction: null, props: [prop()] }),
  ])
  const keys = (tab: Parameters<typeof filterByTourTab>[1]) => filterByTourTab(rows, tab).map((row) => row.key)

  it('keeps every row, prop-only ones included, on All', () => {
    expect(keys('all')).toEqual(['atp', 'wta', 'ch', 'w125', 'props'])
  })

  it('splits WTA 125 out of Challenger', () => {
    expect(keys('CHALLENGER')).toEqual(['ch'])
    expect(keys('WTA 125')).toEqual(['w125'])
  })

  it('filters the plain tours', () => {
    expect(keys('ATP')).toEqual(['atp'])
    expect(keys('WTA')).toEqual(['wta'])
  })
})

describe('tourTone', () => {
  it('colors WTA 125 as WTA even though the feed files it under CHALLENGER', () => {
    expect(tourTone('CHALLENGER', 'WTA 125')).toBe('wta')
  })

  it('maps the plain tour codes', () => {
    expect(tourTone('ATP')).toBe('atp')
    expect(tourTone('WTA', 'WTA')).toBe('wta')
    expect(tourTone('CHALLENGER', 'Challenger')).toBe('challenger')
    expect(tourTone('CHALLENGER')).toBe('challenger')
  })

  it('has no tone for an unknown or missing tour', () => {
    expect(tourTone(null)).toBeNull()
    expect(tourTone('ITF')).toBeNull()
  })
})

describe('isGroupedSort and tableGroups', () => {
  it('groups by tournament only in time order', () => {
    expect(isGroupedSort('start')).toBe(true)
    expect(isGroupedSort('start_desc')).toBe(true)
    expect(isGroupedSort('opportunity')).toBe(false)
    expect(isGroupedSort('ev')).toBe(false)
  })

  it('keeps a ranking sort as one header-less list, so the best match stays first', () => {
    const rows = slateRows([
      match({ key: 'a', prediction: prediction({ tournament: 'Beijing' }) }),
      match({ key: 'b', prediction: prediction({ tournament: 'Tokyo' }) }),
      match({ key: 'c', prediction: prediction({ tournament: 'Beijing' }) }),
    ])
    const flat = tableGroups(rows, false)
    expect(flat).toHaveLength(1)
    expect(flat[0].tournament).toBeNull()
    expect(flat[0].rows.map((row) => row.key)).toEqual(['a', 'b', 'c'])
    expect(tableGroups(rows, true).map((group) => group.tournament)).toEqual(['Beijing', 'Tokyo'])
  })

  it('returns no groups for no rows, so the table shows its empty state', () => {
    expect(tableGroups([], false)).toEqual([])
  })
})

describe('featuredPicks', () => {
  it('takes the first best bet of each match in input order, skipping matches without one', () => {
    const featured = featuredPicks([
      match({ key: 'angle-only', bestPicks: [angle()] }),
      match({ key: 'x', bestPicks: [bestBet({ pick: 'X' })] }),
      match({ key: 'empty' }),
      match({ key: 'y', bestPicks: [bestBet({ pick: 'Y' }), bestBet({ pick: 'Y2' })] }),
    ], 4)
    expect(featured.map(({ match: m, pick }) => `${m.key}:${pick.pick}`)).toEqual(['x:X', 'y:Y'])
  })

  it('stops at the limit', () => {
    const matches = ['a', 'b', 'c'].map((key) => match({ key, bestPicks: [bestBet()] }))
    expect(featuredPicks(matches, 2).map(({ match: m }) => m.key)).toEqual(['a', 'b'])
  })
})

describe('tennisDigest', () => {
  // 2026-09-28 01:00 CT: the same CT day as the 10:30 UTC (5:30 AM CT) start.
  const NOW = Date.parse('2026-09-28T06:00:00Z')

  it('builds a box from a priced pick with the strings the pick card showed', () => {
    const [item] = tennisDigest(featuredPicks([match({ bestPicks: [bestBet()] })], 4), NOW)
    expect(item).toEqual({
      matchKey: 'm1',
      analysisPath: '/tennis/match/1',
      pick: 'Mensik ML (+128)',
      what: 'Moneyline · Jakub Mensik vs Ben Shelton',
      when: 'Tokyo · 5:30 AM CT',
      odds: '+128',
      ev: '+14.2%',
      tier: 'STRONG',
      tourLabel: 'ATP',
      tone: 'atp',
    })
  })

  it('keeps the WTA tone and label for a WTA 125 draw filed under Challenger', () => {
    const [item] = tennisDigest(featuredPicks([
      match({ prediction: prediction({ tour: 'CHALLENGER', tourLabel: 'WTA 125' }), bestPicks: [bestBet()] }),
    ], 4), NOW)
    expect(item.tone).toBe('wta')
    expect(item.tourLabel).toBe('WTA 125')
  })

  it('reads Time TBA when the match has no start time', () => {
    const [item] = tennisDigest(featuredPicks([
      match({ prediction: prediction({ startUtc: null }), bestPicks: [bestBet()] }),
    ], 4), NOW)
    expect(item.when).toBe('Tokyo · Time TBA')
  })

  it('returns no boxes when there is no priced pick', () => {
    expect(tennisDigest([], NOW)).toEqual([])
  })
})

// Noon CT on Tue, Aug 25, 2026.
const NOW_MS = Date.parse('2026-08-25T17:00:00Z')

describe('slateDayTime', () => {
  it('names today, which fmtLocalStart leaves off', () => {
    expect(slateDayTime('2026-08-25T22:30:00Z', NOW_MS)).toEqual({ day: 'Today', time: '5:30 PM CT' })
  })
  it('names tomorrow and later dates', () => {
    expect(slateDayTime('2026-08-26T15:00:00Z', NOW_MS)).toEqual({ day: 'Tomorrow', time: '10:00 AM CT' })
    expect(slateDayTime('2026-08-27T15:00:00Z', NOW_MS)).toEqual({ day: 'Thu, Aug 27', time: '10:00 AM CT' })
  })
  it('splits days on the CT calendar, not a 24-hour offset', () => {
    expect(slateDayTime('2026-08-26T04:30:00Z', NOW_MS).day).toBe('Today')
    expect(slateDayTime('2026-08-26T05:30:00Z', NOW_MS).day).toBe('Tomorrow')
  })
  it.each([null, 'not a date'])('shows TBA with no day for %s', value => {
    expect(slateDayTime(value, NOW_MS)).toEqual({ day: '', time: 'TBA' })
  })
})

describe('modelLeanCell', () => {
  it('shows a priced best bet with its EV', () => {
    expect(modelLeanCell(slateRow(match({ bestPicks: [bestBet()] }))))
      .toEqual({ text: 'Mensik ML (+128)', ev: '+14.2%', link: null })
  })
  it('shows an unpriced lean with no EV', () => {
    expect(modelLeanCell(slateRow(match({ bestPicks: [angle()] }))))
      .toEqual({ text: 'Set score 2-0', ev: null, link: null })
  })
  it('falls back to the first prop, linked to its match props', () => {
    const cell = modelLeanCell(slateRow(match({ props: [prop({ matchId: 77 })] })))
    expect(cell.text).toBe('Jakub Mensik · aces')
    expect(cell.ev).toBeNull()
    expect(cell.link).toMatch(/^\/tennis\/match\/77\?/)
  })
  it('shows the dash placeholder for a row with nothing to show', () => {
    expect(modelLeanCell(slateRow(match()))).toEqual({ text: fmtEv(null), ev: null, link: null })
  })
})

describe('model-market gap', () => {
  const row = (model: number | null, market: number | null, id = 1) => slateRow(match({
    key: `m${id}`, matchId: id,
    prediction: prediction({ matchId: id, p1WinProb: model, p2WinProb: model === null ? null : 1 - model, p1MarketProb: market }),
  }))

  it('is the model minus the market for the top-listed player, in points', () => {
    expect(modelGap(row(0.524, 0.456))).toBe(6.8)
    expect(modelGap(row(0.322, 0.353))).toBe(-3.1)
  })

  it('equals the difference between the two percentages the row prints', () => {
    // 60.8% against 63.2%: the unrounded difference, -2.46, would print as -2.5.
    expect(modelGap(row(0.60755, 0.63215))).toBe(-2.4)
  })

  it('is 0 when both percentages print the same', () => {
    expect(modelGap(row(0.5004, 0.5))).toBe(0)
    expect(modelGap(row(0.4996, 0.5))).toBe(0)
    expect(modelGap(row(0.5006, 0.5))).toBe(0.1)
  })

  it('is unknown, not zero, without a model or a market price', () => {
    expect(modelGap(row(0.5, null))).toBeNull()
    expect(modelGap(row(null, 0.5))).toBeNull()
  })

  it('prints a signed gap, and says when the model only repeats the market', () => {
    expect(gapCell(row(0.524, 0.456))).toEqual({ text: '+6.8 pts', hasGap: true, matchesMarket: false })
    expect(gapCell(row(0.322, 0.353))).toEqual({ text: '-3.1 pts', hasGap: true, matchesMarket: false })
    expect(gapCell(row(0.5, 0.5))).toEqual({ text: '0.0 pts', hasGap: false, matchesMarket: true })
    expect(gapCell(row(0.5, null))).toEqual({ text: fmtEv(null), hasGap: false, matchesMarket: false })
  })

  it('never claims the model equals the market when only the rounded percentages match', () => {
    const close = row(0.5004, 0.5)
    expect(gapCell(close)).toEqual({ text: '<0.1 pts', hasGap: true, matchesMarket: false })
    expect(gapCountPart([close])).toBe('1 model-market gap')
  })

  it('keeps only rows with a gap, in slate order', () => {
    const rows = [row(0.5, 0.5, 1), row(0.6, 0.5, 2), row(0.5, null, 3), row(0.4, 0.5, 4)]
    expect(gapRows(rows).map(item => item.key)).toEqual(['m2', 'm4'])
  })

  it('counts the gaps for the banner, and stays silent when nothing could be compared', () => {
    expect(gapCountPart([row(0.5, 0.5, 1), row(0.6, 0.5, 2), row(0.4, 0.5, 3)])).toBe('2 model-market gaps')
    expect(gapCountPart([row(0.6, 0.5)])).toBe('1 model-market gap')
    expect(gapCountPart([row(0.5, 0.5)])).toBe('no model-market gaps')
    expect(gapCountPart([row(0.5, null)])).toBe('')
    expect(gapCountPart([])).toBe('')
  })
})

describe('tennisRemainingLine', () => {
  const row = (id: number, startUtc: string | null) => slateRow(match({
    key: `m${id}`, matchId: id, prediction: prediction({ matchId: id, startUtc: startUtc ?? undefined }),
  }))

  it('counts matches yet to start and names the next start', () => {
    const rows = [row(1, '2026-08-25T16:00:00Z'), row(2, '2026-08-25T20:00:00Z'), row(3, '2026-08-25T18:00:00Z')]
    expect(tennisRemainingLine(rows, NOW_MS)).toBe('2 matches to start · next Tue 1:00 PM CT')
  })
  it('drops "next" for a single match and skips unreadable times', () => {
    expect(tennisRemainingLine([row(1, '2026-08-25T18:00:00Z'), row(2, 'not a date')], NOW_MS)).toBe('1 match to start · Tue 1:00 PM CT')
  })
  it('says when every match has started, and is empty for an empty slate', () => {
    expect(tennisRemainingLine([row(1, '2026-08-25T16:00:00Z')], NOW_MS)).toBe('Every match has started')
    expect(tennisRemainingLine([], NOW_MS)).toBe('')
  })
})
