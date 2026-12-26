import { describe, expect, it } from 'vitest'
import { ALL_MARKETS, gameMarketChips, gameMarketView, gamePath, mergeMarketCounts } from '~/utils/gameMarket'

const MARKETS = [{ market: 'points', count: 0 }, { market: 'rebounds', count: 3 }, { market: 'blocks', count: 2 }]
const view = (asked: string | null, patch: Partial<Parameters<typeof gameMarketView>[0]> = {}) =>
  gameMarketView({ asked, markets: MARKETS, playerFiltered: false, pending: false, ...patch })

describe('gameMarketView', () => {
  it('opens on the first market with rows', () => {
    expect(view(null)).toBe('rebounds')
  })

  it('opens on every market when players are chosen', () => {
    expect(view(null, { playerFiltered: true })).toBe(ALL_MARKETS)
  })

  it('keeps an explicit choice, players chosen or not', () => {
    expect(view('blocks')).toBe('blocks')
    expect(view('blocks', { playerFiltered: true })).toBe('blocks')
    expect(view('all')).toBe(ALL_MARKETS)
  })

  it('gives way to a market with rows when the choice is emptied or unknown', () => {
    expect(view('points')).toBe('rebounds')
    expect(view('nope')).toBe('rebounds')
  })

  it('waits while the choice may still be loading', () => {
    expect(view(null, { markets: [], pending: true })).toBeNull()
    expect(view('double_double', { pending: true })).toBeNull()
    expect(view(null, { pending: true })).toBe('rebounds')
    expect(view('blocks', { pending: true })).toBe('blocks')
    expect(view('all', { pending: true })).toBe(ALL_MARKETS)
  })

  it('shows everything, so the empty message, when no market has rows', () => {
    expect(view(null, { markets: [{ market: 'points', count: 0 }] })).toBe(ALL_MARKETS)
  })
})

describe('mergeMarketCounts', () => {
  it('adds a market served by both lists once, in first-seen order', () => {
    expect(mergeMarketCounts(MARKETS, [{ market: 'double_double', count: 4 }, { market: 'blocks', count: 1 }])).toEqual([
      { market: 'points', count: 0 }, { market: 'rebounds', count: 3 }, { market: 'blocks', count: 3 }, { market: 'double_double', count: 4 },
    ])
  })
})

describe('gameMarketChips', () => {
  it('puts All first with the total', () => {
    expect(gameMarketChips(MARKETS, market => market.toUpperCase())[0]).toEqual({ value: 'all', label: 'All', count: 5 })
    expect(gameMarketChips(MARKETS, market => market.toUpperCase())[1]).toEqual({ value: 'points', label: 'POINTS', count: 0 })
  })

  it('offers no choice for a single market', () => {
    expect(gameMarketChips([{ market: 'points', count: 5 }], market => market)).toEqual([])
  })
})

describe('gamePath', () => {
  it('names the market when there is a valid one', () => {
    expect(gamePath('nba', 7, 'blocks')).toBe('/nba/game/7?market=blocks')
    expect(gamePath('nhl', 7, null)).toBe('/nhl/game/7')
    expect(gamePath('nfl', 7, 'Bad Market!')).toBe('/nfl/game/7')
  })
})
