import { describe, expect, it } from 'vitest'
import type { PropLine, TennisBoardMatch } from '~/types/tennis'
import { filterBoardMarkets } from '~/utils/propFilters'
import { DEFAULT_TENNIS_CONTEXT_FILTER } from '~/utils/tennisPropBoard'
import { playerPageOrigin } from '~/utils/tennisPlayerProps'
import { tennisBoardGames, tennisBoardMarket, tennisBoardReturnPath, tennisPropRows, tennisRowValues } from '~/utils/tennisPropRows'

const match: TennisBoardMatch = {
  matchId: 10, p1Id: 1, p1Name: 'Coco Gauff', p2Id: 2, p2Name: 'Iga Swiatek', tour: 'WTA', tourLabel: 'WTA',
  tournament: 'Brisbane', surface: 'Hard', bestOf: 3, startUtc: '2027-01-02T18:00:00Z',
}
const later: TennisBoardMatch = { ...match, matchId: 11, p1Id: 3, p1Name: 'Ana One', p2Id: 4, p2Name: 'Zed Two', tour: 'ATP', tourLabel: 'ATP', surface: 'Clay', bestOf: 5, startUtc: '2027-01-02T20:00:00Z' }
const MATCHES = [match, later]

function prop(id: number, overrides: Partial<PropLine> = {}): PropLine {
  return {
    id, playerId: 1, playerName: 'Coco Gauff', matchId: 10, source: 'prizepicks', statType: 'Aces', line: '5.5', oddsType: 'standard',
    fetchedAt: '2027-01-02T10:00:00Z', startTime: null, pOver: .6, pUnder: .4, confidence: null, recommendation: 'OVER', statAvg: 7,
    breakEvenPct: 57.7, matchesCount: 24, dataQualityFlags: [], projectionStatus: 'ok', audit: null, ...overrides,
  }
}
const zed = (id: number, overrides: Partial<PropLine> = {}) => prop(id, { playerId: 4, playerName: 'Zed Two', matchId: 11, ...overrides })
const pick = (margin: number) => ({ side: 'over' as const, probability: .7, breakEven: .7 - margin, margin, rule: 'r', projectionVersion: 'v' })

function rows(props: PropLine[], filter = DEFAULT_TENNIS_CONTEXT_FILTER) {
  return tennisPropRows(props, MATCHES, filter)[0]?.rows ?? []
}
const names = (props: PropLine[]) => rows(props).map(item => item.row.playerName)

describe('tennisPropRows', () => {
  it('gathers one player\'s standard, goblin and demon lines into one row', () => {
    const [only, ...rest] = rows([prop(3, { oddsType: 'demon', line: '8.5' }), prop(1), prop(2, { oddsType: 'goblin', line: '3.5' })])
    expect(rest).toEqual([])
    expect(only.standard?.id).toBe(1)
    expect(only.alts.map(line => line.id)).toEqual([2, 3])
    expect(only.game).toEqual({ gameId: 10, awayTeam: 'Coco Gauff', homeTeam: 'Iga Swiatek' })
  })

  it('keeps players, markets and matches apart, linked or not', () => {
    expect(rows([prop(1), zed(2), prop(3, { matchId: 11 })])).toHaveLength(3)
    expect(rows([
      prop(1, { matchId: null, playerId: null, playerName: 'New Face', startTime: '2027-01-02T18:00:00Z' }),
      prop(2, { matchId: null, playerId: null, playerName: 'New Face', startTime: '2027-01-03T18:00:00Z' }),
    ])).toHaveLength(2)
    expect(tennisPropRows([prop(1), prop(2, { statType: 'Double Faults' })], MATCHES).map(item => [item.label, item.rated])).toEqual([['Aces', 1], ['Double faults', 1]])
  })

  it('puts standard lines ahead of ladder-only rows, then follows start and name', () => {
    expect(names([prop(1, { oddsType: 'demon' }), zed(2), prop(3, { matchId: 11, playerId: 3, playerName: 'Ana One' })])).toEqual(['Ana One', 'Zed Two', 'Coco Gauff'])
  })

  it('leads with validated rows by margin, on any rung, and never ranks by probability', () => {
    expect(names([prop(1, { adoptedPick: pick(.04) }), zed(2, { oddsType: 'goblin', adoptedPick: pick(.1) })])).toEqual(['Zed Two', 'Coco Gauff'])
    expect(names([prop(1, { pOver: .1, pUnder: .9 }), zed(2, { pOver: .99, pUnder: .01 })])).toEqual(['Coco Gauff', 'Zed Two'])
  })

  it('rates a row when any of its lines is rated and puts the rest last', () => {
    const board = rows([prop(1, { dataQualityFlags: ['stale_stats'] }), zed(2, { oddsType: 'goblin' })])
    expect(board.map(item => [item.row.playerName, item.rated])).toEqual([['Zed Two', true], ['Coco Gauff', false]])
  })

  it('narrows by tour, surface and format, and lists PrizePicks lines only', () => {
    const props = [prop(1), zed(2), prop(3, { source: 'draftkings', playerId: 9, playerName: 'Other' })]
    const ids = (filter: Partial<typeof DEFAULT_TENNIS_CONTEXT_FILTER>) => rows(props, { ...DEFAULT_TENNIS_CONTEXT_FILTER, ...filter }).map(item => item.main.id)
    expect(ids({})).toEqual([1, 2])
    expect(ids({ tour: 'atp' })).toEqual([2])
    expect(ids({ surface: 'hard' })).toEqual([1])
    expect(ids({ bestOf: '5' })).toEqual([2])
  })

  it('works with the shared player and match filters', () => {
    const board = tennisPropRows([prop(1), zed(2)], MATCHES)
    const shown = (filter: { players?: string[], games?: string[] }) =>
      filterBoardMarkets(board, { players: [], team: 'all', games: [], ...filter })[0].rows.map(item => item.main.id)
    expect(shown({ players: ['Zed Two'] })).toEqual([2])
    expect(shown({ games: ['10'] })).toEqual([1])
  })
})

describe('tennisRowValues', () => {
  it('compares the projection with the standard line and gives each pill its own P(over)', () => {
    const [row] = rows([prop(1), prop(2, { oddsType: 'demon', line: '8.5', pOver: .2, pUnder: .8 })])
    expect(tennisRowValues(row)).toEqual({
      standardLine: '5.5', model: '7.0', gap: '+1.5', pOver: '60%', breakEven: 'Needs 57.7%', standardPick: null,
      alts: [{ line: '8.5', type: 'demon', detail: '20%' }],
    })
  })

  it('never promotes a demon to the standard line', () => {
    const [row] = rows([prop(2, { oddsType: 'demon', line: '8.5' })])
    expect(tennisRowValues(row)).toMatchObject({ standardLine: null, model: '7.0', gap: null, pOver: null, breakEven: null })
  })

  it('marks only the validated line', () => {
    const [row] = rows([prop(1), prop(2, { oddsType: 'goblin', line: '3.5', adoptedPick: pick(.123) })])
    const values = tennisRowValues(row)
    expect(values.standardPick).toBeNull()
    expect(values.alts[0].validated).toEqual({ side: 'OVER', detail: 'P(over) 70.0% ·\u00a0+12.3\u00a0pts' })
  })
})

describe('board choices', () => {
  const board = tennisPropRows([prop(1, { dataQualityFlags: ['ungraded_stat'] }), prop(2, { statType: 'Double Faults' })], MATCHES)
  it('opens the linked market, else the first with a rated row', () => {
    expect(tennisBoardMarket('aces', board)).toBe('aces')
    expect(tennisBoardMarket('nope', board)).toBe('double_faults')
    expect(tennisBoardMarket(null, [])).toBeNull()
  })
  it('returns to the same market, filters and length, without unknown params', () => {
    const path = tennisBoardReturnPath(new URLSearchParams('player=Coco+Gauff&market=aces&tour=wta&show=40&line=goblin&utm=x'))
    expect(path).toBe('/tennis/props?player=Coco+Gauff&market=aces&tour=wta&show=40')
    expect(playerPageOrigin({ from: path })).toEqual({ path, label: 'Tennis props' })
    expect(tennisBoardReturnPath(new URLSearchParams())).toBe('/tennis/props')
  })
  it('lists matches by start for the picker', () => {
    expect(tennisBoardGames([later, match]).map(game => game.gameId)).toEqual([10, 11])
  })
})
