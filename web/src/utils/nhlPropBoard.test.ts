import { describe, expect, it } from 'vitest'
import type { NhlAdoptedPick, NhlLineOnlyLine, NhlLineOnlyMarket, NhlPropBoardGame } from '~/types/nhl'
import { lastStartMs, nhlBoardGameStatus, nhlBoardLead, nhlBoardMarket, nhlBoardPath, nhlPicksByRow, nhlPicksLead, nhlPropBoard, type NhlBoardGameContext } from './nhlPropBoard'

const NOW = new Date('2026-10-24T20:00:00Z')
const NOW_MS = NOW.getTime()

function line(overrides: Partial<NhlLineOnlyLine> = {}): NhlLineOnlyLine {
  return {
    provider: 'prizepicks', providerPropId: 'a', playerId: 1, playerName: 'Amy', position: 'C', team: 'TBL',
    market: 'shots_on_goal', oddsType: 'standard', line: 2.5, fetchedAt: '2026-10-24T12:00:00Z',
    projection: { modelVersion: 'nhl-reference-v1', value: null, gamesInSample: 0, gap: null, pOver: null, flags: ['few_prior_games'] }, ...overrides,
  }
}

function game(gameId: number, lines: NhlLineOnlyLine[], startUtc: string | null = '2026-10-25T00:00:00Z'): NhlPropBoardGame {
  return { gameId, awayTeam: 'TBL', homeTeam: 'CHI', startUtc, status: 'scheduled', lines }
}

const CONTEXT: NhlBoardGameContext = { gameId: 1, awayTeam: 'TBL', homeTeam: 'CHI', startUtc: '2026-10-25T00:00:00Z', status: 'scheduled' }

describe('nhlPropBoard', () => {
  it('lists every market, including those with no rows', () => {
    const groups = nhlPropBoard([game(1, [line()])], NOW_MS)
    expect(groups).toHaveLength(12)
    expect(groups.find(group => group.market === 'hits')?.rows).toEqual([])
  })

  it('orders rows by puck drop, then player name, with unknown starts last', () => {
    const groups = nhlPropBoard([
      game(3, [line({ playerId: 5, playerName: 'Zed' })], null),
      game(2, [line({ playerId: 4, playerName: 'Zoe' })], '2026-10-25T01:00:00Z'),
      game(1, [line({ playerId: 2, playerName: 'Bo' }), line({ playerId: 1, playerName: 'Amy' })]),
    ], NOW_MS)
    expect(groups[0].rows.map(item => item.row.playerName)).toEqual(['Amy', 'Bo', 'Zoe', 'Zed'])
  })

  it('puts players with a standard line ahead of ladder-only players, even in a later game', () => {
    const [group] = nhlPropBoard([
      game(1, [line({ playerId: 1, playerName: 'Amy', oddsType: 'demon' })]),
      game(2, [line({ playerId: 2, playerName: 'Zoe' })], '2026-10-25T02:00:00Z'),
    ], NOW_MS)
    expect(group.rows.map(item => item.row.playerName)).toEqual(['Zoe', 'Amy'])
  })

  it('keeps one player in two games as two rows', () => {
    const groups = nhlPropBoard([game(1, [line()]), game(2, [line()], '2026-10-25T02:00:00Z')], NOW_MS)
    expect(groups[0].rows.map(item => item.key)).toEqual(['1:shots_on_goal:1', '2:shots_on_goal:1'])
  })

  it('groups one player\'s rungs into a single row with the standard line', () => {
    const groups = nhlPropBoard([game(1, [
      line({ providerPropId: 'a' }), line({ providerPropId: 'b', oddsType: 'demon', line: 4.5 }),
    ])], NOW_MS)
    const [only] = groups[0].rows
    expect(only.row.standard).toBe('2.5')
    expect(only.row.rungs.map(rung => rung.oddsType)).toEqual(['standard', 'demon'])
  })

  it('does not carry the lines onto the game context', () => {
    expect(nhlPropBoard([game(1, [line()])], NOW_MS)[0].rows[0].game).not.toHaveProperty('lines')
  })
})

describe('adopted picks', () => {
  const pick = (providerPropId: string, margin = 0.05, side: NhlAdoptedPick['side'] = 'over'): NhlAdoptedPick =>
    ({ providerPropId, side, probability: 0.7576 + margin, breakEven: 0.7576, margin })
  const goblin = (id: string, playerId: number, playerName: string, overrides: Partial<NhlLineOnlyLine> = {}) =>
    line({ providerPropId: id, playerId, playerName, oddsType: 'goblin', line: 0.5, ...overrides })

  it('joins a pick to its own rung and leaves the row\'s other rungs without one', () => {
    const [group] = nhlPropBoard([{ ...game(1, [line(), goblin('g', 1, 'Amy'), goblin('h', 1, 'Amy', { line: 1.5 })]), adoptedPicks: [pick('g')] }], NOW_MS)
    expect(group.rows[0].picks).toEqual([{ ...pick('g'), oddsType: 'goblin', line: 0.5 }])
  })

  it('leads with picks by margin, then keeps puck drop and player order', () => {
    const [group] = nhlPropBoard([
      { ...game(2, [goblin('z', 4, 'Zoe')], '2026-10-25T01:00:00Z'), adoptedPicks: [pick('z', 0.12)] },
      { ...game(1, [line({ playerId: 1, playerName: 'Amy' }), line({ playerId: 2, playerName: 'Bo' }), goblin('c', 3, 'Cy')]), adoptedPicks: [pick('c', 0.04)] },
    ], NOW_MS)
    expect(group.rows.map(item => item.row.playerName)).toEqual(['Zoe', 'Cy', 'Amy', 'Bo'])
  })

  it('leads only the market the pick is in', () => {
    const groups = nhlPropBoard([{ ...game(1, [
      goblin('g', 2, 'Bo'), line({ playerId: 1, market: 'points' }), line({ playerId: 2, playerName: 'Bo', market: 'points' }),
    ]), adoptedPicks: [pick('g')] }], NOW_MS)
    expect(groups.find(group => group.market === 'points')?.rows.map(item => [item.row.playerName, item.picks.length])).toEqual([['Amy', 0], ['Bo', 0]])
  })

  it('drops a pick at puck drop, or when the start is unknown', () => {
    const at = (startUtc: string | null) => nhlPropBoard([{ ...game(1, [goblin('g', 1, 'Amy')], startUtc), adoptedPicks: [pick('g')] }], NOW_MS)[0].rows[0].picks
    expect(at('2026-10-24T20:01:00Z')).toHaveLength(1)
    expect(at('2026-10-24T20:00:00Z')).toEqual([])
    expect(at(null)).toEqual([])
  })

  it('shows no picks for a response without them, or a pick naming no line', () => {
    expect(nhlPropBoard([game(1, [goblin('g', 1, 'Amy')])], NOW_MS)[0].rows[0].picks).toEqual([])
    expect(nhlPropBoard([{ ...game(1, [goblin('g', 1, 'Amy')]), adoptedPicks: [pick('gone')] }], NOW_MS)[0].rows[0].picks).toEqual([])
  })

  it('does not carry the picks onto the game context', () => {
    expect(nhlPropBoard([{ ...game(1, [goblin('g', 1, 'Amy')]), adoptedPicks: [pick('g')] }], NOW_MS)[0].rows[0].game).not.toHaveProperty('adoptedPicks')
  })

  it('names the validated kind of line in the lead, and says no picks when none show', () => {
    const lead = (picks: NhlAdoptedPick[]) => nhlBoardLead(nhlPropBoard([
      { ...game(1, [line({ providerPropId: 's' }), goblin('g', 1, 'Amy'), goblin('h', 2, 'Bo')]), adoptedPicks: picks },
    ], NOW_MS)[0].rows)
    expect(lead([pick('g'), pick('h')])).toBe('Goblin overs marked Validated passed a forward check; everything else is reference.')
    expect(lead([pick('g'), pick('s')])).toBe('Goblin overs and standard overs marked Validated passed a forward check; everything else is reference.')
    expect(lead([])).toBe('Reference only, no picks.')
  })
})

describe('one game\'s picks', () => {
  const lines = [line({ oddsType: 'goblin', line: 0.5, providerPropId: 'g' }), line({ playerId: 2, playerName: 'Bo' })]
  const adoptedPicks: NhlAdoptedPick[] = [{ providerPropId: 'g', side: 'over', probability: 0.88, breakEven: 0.76, margin: 0.12 }]
  const at = (startUtc: string | null) => nhlPicksByRow({ startUtc, lines, adoptedPicks }, NOW_MS)

  it('are keyed by the row they belong to', () => {
    expect([...at('2026-10-25T00:00:00Z')]).toEqual([['shots_on_goal:1', [{ ...adoptedPicks[0], oddsType: 'goblin', line: 0.5 }]]])
  })

  it('are gone at puck drop, with no start time, and from an older API', () => {
    expect(at('2026-10-24T20:00:00Z').size).toBe(0)
    expect(at(null).size).toBe(0)
    expect(nhlPicksByRow({ startUtc: '2026-10-25T00:00:00Z', lines }, NOW_MS).size).toBe(0)
  })

  it('have no lead when none is shown', () => {
    expect(nhlPicksLead([])).toBeNull()
    expect(nhlPicksLead([{ oddsType: 'goblin', side: 'over' }])).toBe('Goblin overs marked Validated passed a forward check; everything else is reference.')
  })
})

describe('lastStartMs', () => {
  const games = [game(1, [], '2026-10-24T18:00:00Z'), game(2, [], '2026-10-24T21:00:00Z'), game(3, [], null)]

  it('moves only when another game starts, so the board is not rebuilt every minute', () => {
    expect(lastStartMs(games, NOW_MS)).toBe(Date.parse('2026-10-24T18:00:00Z'))
    expect(lastStartMs(games, NOW_MS + 60_000)).toBe(lastStartMs(games, NOW_MS))
    expect(lastStartMs(games, Date.parse('2026-10-24T21:00:00Z'))).toBe(Date.parse('2026-10-24T21:00:00Z'))
    expect(lastStartMs([], NOW_MS)).toBe(0)
  })
})

describe('nhlBoardMarket', () => {
  const groups = nhlPropBoard([game(1, [line({ market: 'points' })])], NOW_MS)

  it('keeps a requested market, even an empty one', () => {
    expect(nhlBoardMarket('hits', groups)).toBe('hits')
  })

  it('falls back to the first market with rows for a missing or unknown value', () => {
    const expected: NhlLineOnlyMarket = 'points'
    expect(nhlBoardMarket(null, groups)).toBe(expected)
    expect(nhlBoardMarket('nonsense', groups)).toBe(expected)
  })

  it('falls back to Shots on goal when nothing has rows', () => {
    expect(nhlBoardMarket(null, nhlPropBoard([], NOW_MS))).toBe('shots_on_goal')
  })
})

describe('nhlBoardPath', () => {
  it('builds a dated, market-pinned path and is null without a date', () => {
    expect(nhlBoardPath('2026-10-24', 'power_play_points')).toBe('/nhl/props?date=2026-10-24&market=power_play_points')
    expect(nhlBoardPath(null, 'points')).toBeNull()
  })
})

describe('nhlBoardGameStatus', () => {
  it('labels terminal states and started games, and leaves upcoming or unknown starts blank', () => {
    expect(nhlBoardGameStatus({ ...CONTEXT, status: 'completed' }, NOW)).toBe('Final')
    expect(nhlBoardGameStatus({ ...CONTEXT, startUtc: '2026-10-24T19:00:00Z' }, NOW)).toBe('Started')
    expect(nhlBoardGameStatus(CONTEXT, NOW)).toBeNull()
    expect(nhlBoardGameStatus({ ...CONTEXT, startUtc: null }, NOW)).toBeNull()
  })

  it('says result pending once the game is over by the clock with no final stored', () => {
    expect(nhlBoardGameStatus({ ...CONTEXT, startUtc: '2026-10-24T14:00:00Z' }, NOW)).toBe('Result pending')
  })

  it('reads a stored status in any case and either spelling of canceled', () => {
    expect(nhlBoardGameStatus({ ...CONTEXT, status: 'COMPLETED' }, NOW)).toBe('Final')
    expect(nhlBoardGameStatus({ ...CONTEXT, status: 'cancelled' }, NOW)).toBe('Canceled')
  })
})
