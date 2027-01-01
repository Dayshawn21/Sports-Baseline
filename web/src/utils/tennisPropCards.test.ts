import { describe, expect, it } from 'vitest'
import type { MatchBestPicks, MatchPrediction, RecentMatchResult } from '~/types/tennis'
import type { TennisBoardLine } from '~/utils/tennisPropBoard'
import { moneylineBoardRows, winASetBoardRows } from '~/utils/tennisPropBoard'
import { decisionOverPct, fantasyScore, pickClass, propCard, recentStatBars, startLabel } from '~/utils/tennisPropCards'

function row(overrides: Partial<TennisBoardLine> = {}): TennisBoardLine {
  return {
    id: 7, playerId: 7, playerName: 'Ben Shelton', matchId: 10, source: 'prizepicks', statType: 'aces', line: '11.5', oddsType: 'standard',
    fetchedAt: '2026-09-28T10:00:00Z', startTime: '2026-09-29T05:10:00Z', pOver: 0.66, pUnder: 0.34, confidence: null, recommendation: 'OVER',
    statAvg: 13.4, evPct: 14.4, hitProbability: 0.66, breakEvenPct: 57.7, matchesCount: 34, surface: 'Hard', opponentStatAvg: 0.61,
    dataQualityFlags: [], projectionStatus: 'ok', audit: { playerResolved: true, matchLinked: true, statsFresh: true, sampleSize: 34, opponentStatsFound: true, predictionFound: true, projectionFound: true },
    matchup: 'Ben Shelton vs Jakub Mensik', tournament: 'Tokyo', tour: 'ATP', bestOf: 3,
    ...overrides,
  }
}

const prediction: MatchPrediction = {
  matchId: 20, startUtc: '2026-09-29T03:00:00Z', p1Name: 'Billy Harris', p2Name: 'Felix Balshaw', tour: 'ATP', surface: 'Hard', tournament: 'Lima', round: 'R32',
  p1WinProb: 0.578, p2WinProb: 0.422, p1EloProb: null, p1MlProb: null, p1MarketProb: null, ensembleWeights: {}, qualityFlags: ['small_sample'],
  p1OddsAmerican: 129, p2OddsAmerican: -160, h2hP1Wins: 0, h2hP2Wins: 0,
}

function boardRow(line: ReturnType<typeof moneylineBoardRows>[number]): TennisBoardLine {
  return { ...line, matchup: null, tournament: null, tour: 'ATP', bestOf: null }
}

const winASet: MatchBestPicks = {
  matchId: 30, startUtc: null, p1Name: 'A', p2Name: 'B', tour: 'WTA', surface: 'Hard', tournament: null, round: null,
  p1WinProb: null, p2WinProb: null, p1OddsAmerican: null, p2OddsAmerican: null, h2hP1Wins: 0, h2hP2Wins: 0,
  picks: [{ pickType: 'derived', label: 'Win a Set', pick: 'A to win a set', playerName: 'A', edgePct: 0, confidence: 'LEAN', reasoning: 'Close match', modelProb: 0.74, oddsSource: 'unpriced', dataQualityFlags: [] }],
}

describe('pickClass', () => {
  const winASetRow = boardRow(winASetBoardRows([winASet])[0])

  it.each([
    ['a Win a Set LOCK', winASetRow, 'LOCK'],
    ['a sportsbook over', row({ source: 'draftkings', recommendation: 'OVER' }), 'OVER'],
    ['a sportsbook under', row({ source: 'draftkings', recommendation: 'UNDER' }), 'UNDER'],
    ['a moneyline', boardRow(moneylineBoardRows([prediction])[0]), '--'],
    ['a PrizePicks line', row(), 'Over / under'],
  ])('leaves %s uncolored until it is adopted', (_name, line, label) => {
    const card = propCard(line)
    expect(card.pickLabel).toBe(label)
    expect(pickClass('side', card)).toBe('side')
  })
})

describe('propCard', () => {
  it.each(['match_finished', 'match_link_invalid'])('labels an unlinked %s row as finished', flag => {
    const finished = row({ matchup: null, surface: 'Clay', dataQualityFlags: [flag] })
    expect(propCard(finished).meta).toBe('Match finished · Tokyo')
    expect(propCard({ ...finished, tournament: null }).meta).toBe('Match finished')
  })

  it('leaves unavailable match metadata empty', () => {
    expect(propCard(row({ matchup: null, tour: null, surface: null, tournament: null, dataQualityFlags: [] })).meta).toBe('')
  })

  it.each(['match_finished', 'match_link_invalid'])('preserves a relinked matchup despite %s', flag => {
    expect(propCard(row({ dataQualityFlags: [flag] })).meta).toBe('Ben Shelton vs Jakub Mensik · Tokyo')
  })

  it('shows a standard prop gray: projection, gap and P(over) against break-even, no side or tier (48f)', () => {
    const card = propCard(row())
    expect(card).toMatchObject({
      key: 'prizepicks-7', playerName: 'Ben Shelton', meta: 'Ben Shelton vs Jakub Mensik · Tokyo', startText: 'Sep 29, 12:10 AM CT',
      payoutTier: 'standard', pickLabel: 'Over / under', valueLabel: 'Line', valueText: '11.5', unit: 'aces',
      projectionText: '13.4', gapText: '+1.9', hitPct: 66, breakEvenPct: 57.7, breakEvenLabel: 'Break-even 57.7% · standard',
      evText: '+14.4%', opponentText: 'Opp allows 0.6', trust: 'Reference', source: 'PrizePicks', sampleText: 'n=34',
    })
    expect(card).not.toHaveProperty('confidence')
  })

  it('gives an unadopted card no side label and no signal (48g)', () => {
    expect(propCard(row())).toMatchObject({ adopted: false, marginText: null, pickLabel: 'Over / under' })
    expect(propCard(row({ oddsType: 'goblin' }))).toMatchObject({ adopted: false, pickLabel: 'Over only' })
  })

  it('names the side and margin of an adopted line (48g, synthetic slice)', () => {
    const adoptedPick = { side: 'under' as const, probability: 0.642, breakEven: 0.577, margin: 0.065, rule: 'tennis-props-check-v1', projectionVersion: 'props-v3' }
    const card = propCard(row({ adoptedPick }))
    expect(card).toMatchObject({ adopted: true, pickLabel: 'UNDER', marginText: '+6.5 pts vs break-even', trust: 'Pick' })
    expect(pickClass('side', card)).toBe('side is-validated')
  })

  it("gives an adopted under its own hit rate, while hitPct stays the board's P(over)", () => {
    const adoptedPick = { side: 'under' as const, probability: 0.64, breakEven: 0.577, margin: 0.063, rule: 'tennis-props-check-v1', projectionVersion: 'props-v3' }
    const card = propCard(row({ pOver: 0.36, pUnder: 0.64, adoptedPick }))
    expect(card).toMatchObject({ pickLabel: 'UNDER', sideHitPct: 64, hitPct: 36 })
    expect(propCard(row())).toMatchObject({ sideHitPct: 66, hitPct: 66 })
  })

  it('exposes no tier even from a row that still carries one', () => {
    const card = propCard(row({ confidence: 'LEAN' }))
    expect(Object.values(card)).not.toContain('LEAN')
    expect(card.pickLabel).toBe('Over / under')
  })

  it('reads the gap as projection minus line, with its sign', () => {
    expect(propCard(row({ statAvg: 6.9, line: '5.5' })).gapText).toBe('+1.4')
    expect(propCard(row({ statAvg: 3.5, line: '5.0' })).gapText).toBe('-1.5')
    expect(propCard(row({ statAvg: null })).gapText).toBeNull()
  })

  it('names no side on a PrizePicks under and leaves its EV uncolored', () => {
    const card = propCard(row({ recommendation: 'UNDER', evPct: -3.25 }))
    expect(card).toMatchObject({ pickLabel: 'Over / under', evText: '-3.3%' })
    expect(propCard(row({ evPct: 40 })).evText).toBe('+40.0%')
  })

  it('shows a goblin as over only, its P(over) beside the 75.8% goblin break-even', () => {
    const card = propCard(row({ oddsType: 'goblin', pOver: 0.7, pUnder: 0.25, breakEvenPct: 75.8 }))
    expect(card).toMatchObject({ pickLabel: 'Over only', payoutTier: 'goblin', breakEvenLabel: 'Break-even 75.8% · goblin' })
    expect(card.hitPct).toBeCloseTo(73.68, 2)
  })

  it('shows a demon as over only too', () => {
    expect(propCard(row({ oddsType: 'demon', breakEvenPct: 41.3 }))).toMatchObject({ pickLabel: 'Over only', breakEvenLabel: 'Break-even 41.3% · demon' })
  })

  it('keeps a priced book row on its own side, its EV never colored because no check adopted it', () => {
    const dk = propCard(row({ source: 'draftkings', recommendation: 'UNDER', evPct: 5 }))
    expect(dk).toMatchObject({ payoutTier: null, pickLabel: 'UNDER', evText: '+5.0%', breakEvenLabel: 'Break-even 57.7%' })
    for (const evPct of [5, -5]) expect(propCard(row({ source: 'draftkings', evPct }))).not.toHaveProperty('evTone')
    expect(dk.hitPct).toBe(66)
  })

  it('shows a moneyline row as signed odds against the market probability, with no pick or EV', () => {
    const card = propCard(boardRow(moneylineBoardRows([prediction])[0]))
    expect(card).toMatchObject({
      pickLabel: '--', valueLabel: 'Odds', valueText: '+129', unit: null, projectionText: '57.8%',
      hitPct: 57.8, source: 'Market odds', sampleText: '--', flags: ['small_sample'],
    })
    expect(card.breakEvenLabel).toMatch(/^Market \d+\.\d%$/)
    expect(card).toMatchObject({ evText: '--', gapText: null, trust: 'Review' })
  })

  it('shows a win-a-set row as the confidence, unpriced, with no bar', () => {
    const card = propCard(boardRow(winASetBoardRows([winASet])[0]))
    expect(card).toMatchObject({
      pickLabel: 'LOCK', valueLabel: 'Market', valueText: 'Unpriced', projectionText: '74.0%', hitPct: 74,
      breakEvenPct: null, breakEvenLabel: null, evText: '--', startText: 'Time unavailable',
    })
    expect(propCard(boardRow({ ...winASetBoardRows([winASet])[0], confidence: null })).pickLabel).toBe('MODEL')
  })

  it('leaves out the bar when P(over) or break-even is missing', () => {
    expect(propCard(row({ pOver: null })).hitPct).toBeNull()
    const card = propCard(row({ breakEvenPct: null }))
    expect(card.breakEvenPct).toBeNull()
    expect(card.breakEvenLabel).toBeNull()
  })

  it('clamps hit and break-even percentages to 0-100', () => {
    const card = propCard(row({ source: 'draftkings', hitProbability: 1.2, breakEvenPct: -4 }))
    expect(card.hitPct).toBe(100)
    expect(card.breakEvenPct).toBe(0)
  })

  it('passes quality flags through and falls back when fields are missing', () => {
    const card = propCard(row({ dataQualityFlags: ['small_sample', 'ungraded_stat'], playerName: null, matchup: null, tournament: null, line: null, statAvg: null, evPct: null, opponentStatAvg: null, matchesCount: null }))
    expect(card).toMatchObject({
      flags: ['small_sample', 'ungraded_stat'], playerName: 'Unknown player', meta: 'ATP · Hard', valueText: '--',
      projectionText: '--', evText: '--', opponentText: null, sampleText: '--',
    })
  })
})

describe('decisionOverPct', () => {
  it('excludes pushes from P(over)', () => {
    expect(decisionOverPct({ pOver: 0.45, pUnder: 0.45 })).toBe(50)
    expect(decisionOverPct({ pOver: 0.6, pUnder: 0.4 })).toBeCloseTo(60)
  })

  it('is null without both sides', () => {
    expect(decisionOverPct({ pOver: null, pUnder: 0.4 })).toBeNull()
    expect(decisionOverPct({ pOver: 0, pUnder: 0 })).toBeNull()
  })
})

describe('startLabel', () => {
  it.each([
    ['2026-01-15T18:00:00Z', 'Jan 15, 12:00 PM CT'],
    ['2026-07-15T18:00:00Z', 'Jul 15, 1:00 PM CT'],
    ['2026-07-01T04:30:00Z', 'Jun 30, 11:30 PM CT'],
    ['2026-07-01T05:00:00Z', 'Jul 1, 12:00 AM CT'],
  ])('formats %s with the Central date and offset', (value, expected) => {
    expect(startLabel(value)).toBe(expected)
  })

  it.each([null, '', 'not a date', '2026-99-99T00:00:00Z'])('handles an unavailable start: %s', value => {
    expect(startLabel(value)).toBe('Time unavailable')
  })
})

function played(matchDate: string, overrides: Partial<RecentMatchResult> = {}): RecentMatchResult {
  return { matchDate, opponentName: `Opp ${matchDate}`, score: '6-4 6-4', result: 'W', aces: 8, doubleFaults: 2, breakChancesCreated: 6, breakPointsConverted: 3, ...overrides }
}

describe('recentStatBars', () => {
  const matches = [
    played('2026-09-25', { aces: 12, doubleFaults: 4, breakPointsConverted: 2 }),
    played('2026-09-20', { aces: 5, doubleFaults: 1, breakPointsConverted: 5 }),
    played('2026-09-27', { aces: null, doubleFaults: 3, breakPointsConverted: null }),
  ]

  it('reads aces oldest first and compares each to the line', () => {
    expect(recentStatBars(matches, 'aces', 7.5)).toEqual([
      { matchDate: '2026-09-20', opponentName: 'Opp 2026-09-20', value: 5, vsLine: 'below' },
      { matchDate: '2026-09-25', opponentName: 'Opp 2026-09-25', value: 12, vsLine: 'above' },
      { matchDate: '2026-09-27', opponentName: 'Opp 2026-09-27', value: null, vsLine: null },
    ])
  })

  it('reads double faults and every break-points market key', () => {
    expect(recentStatBars(matches, 'double_faults', 2.5)?.map(bar => bar.value)).toEqual([1, 4, 3])
    for (const key of ['break_points', 'break_points_converted', 'Break Points Won']) {
      expect(recentStatBars(matches, key, 2.5)?.map(bar => bar.vsLine)).toEqual(['above', 'below', null])
    }
  })

  it('marks a value equal to the line as a push', () => {
    expect(recentStatBars([played('2026-09-01', { aces: 7 })], 'aces', 7)?.[0].vsLine).toBe('push')
  })

  it('returns null for markets neither the score nor a box score can settle', () => {
    expect(recentStatBars(matches, 'winners', 21.5)).toBeNull()
    expect(recentStatBars(matches, 'unforced_errors', 9.5)).toBeNull()
  })

  it('reads score-derived markets from the player-oriented score, a 7-6 set as 13 games', () => {
    const scored = [played('2026-09-01', { score: '4-6 7-6(5) 7-5', result: 'W' })]
    const value = (stat: string) => recentStatBars(scored, stat, 0)?.[0].value
    expect(value('total_games')).toBe(35)
    expect(value('total_games_won')).toBe(18)
    expect(value('total_sets')).toBe(3)
    expect(value('total_tie_breaks')).toBe(1)
    expect(value('1st_set_total_games')).toBe(10)
    expect(value('1st_set_total_games_won')).toBe(4)
  })

  it('gives no score-derived value for a retirement or a missing score', () => {
    expect(recentStatBars([played('2026-09-01', { score: '6-3 2-1 RET' })], 'total_games', 20.5)?.[0].value).toBeNull()
    expect(recentStatBars([played('2026-09-01', { score: '3-6 3-5', result: 'W' })], 'total_games', 20.5)?.[0].value).toBeNull()
    expect(recentStatBars([played('2026-09-01', { score: '6-4 3-6', result: 'W' })], 'total_sets', 2.5)?.[0].value).toBeNull()
    expect(recentStatBars([played('2026-09-01', { score: null })], 'total_sets', 2.5)?.[0].value).toBeNull()
  })

  it('does not reorder the input list', () => {
    recentStatBars(matches, 'aces', 7.5)
    expect(matches.map(match => match.matchDate)).toEqual(['2026-09-25', '2026-09-20', '2026-09-27'])
  })
})

describe('fantasyScore', () => {
  it('scores games, sets, aces and double faults the PrizePicks way', () => {
    // 10 + (12 - 7) + 3 * (2 - 0) + 0.5 * 8 - 0.5 * 2
    expect(fantasyScore(played('2026-09-01', { score: '6-4 6-3', aces: 8, doubleFaults: 2 }))).toBe(24)
    // 10 + (17 - 18) + 3 * (1 - 2) + 0.5 * 4 - 0.5 * 3
    expect(fantasyScore(played('2026-09-01', { score: '6-4 5-7 6-7(3)', result: 'L', aces: 4, doubleFaults: 3 }))).toBe(6.5)
  })

  it('needs the score and both box-score counts', () => {
    expect(fantasyScore(played('2026-09-01', { aces: null }))).toBeNull()
    expect(fantasyScore(played('2026-09-01', { doubleFaults: null }))).toBeNull()
    expect(fantasyScore(played('2026-09-01', { score: '6-4 1-0 RET' }))).toBeNull()
  })
})
