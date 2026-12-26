import { describe, expect, it } from 'vitest'
import { boardViewSearch, gameViewSearch, parseBoardView, parseGameView, type NflBoardView } from '~/utils/nflViewParams'

const DEFAULT_VIEW: NflBoardView = { season: null, week: null, position: 'all', market: null, games: [], showAll: false, players: [], team: 'all', show: 20 }

const parse = (query: string) => parseBoardView(new URLSearchParams(query))

describe('board view params', () => {
  it('round trips a full view', () => {
    const view = { season: 2026, week: 9, position: 'WR' as const, market: 'receptions', games: ['121', '122'], showAll: true, players: ['A.J. Brown', 'Tee Higgins'], team: 'KC', show: 40 }

    expect(parse(boardViewSearch(view).toString())).toEqual(view)
  })

  it('leaves empty lists and all teams out of the URL', () => {
    expect(boardViewSearch({ ...DEFAULT_VIEW, players: [], games: [], team: 'all' }).toString()).toBe('')
  })

  it('omits every default', () => {
    expect(boardViewSearch(DEFAULT_VIEW).toString()).toBe('')
    expect(boardViewSearch({ ...DEFAULT_VIEW, position: 'TE' }).toString()).toBe('position=TE')
  })

  it('reads an empty query as the default view', () => {
    expect(parse('')).toEqual(DEFAULT_VIEW)
  })

  it('falls back per field on bad values', () => {
    expect(parse('week=abc&season=2026').week).toBeNull()
    expect(parse('position=zz').position).toBe('all')
    expect(parse('market=Bad Market!').market).toBeNull()
    expect(parse('game=abc').games).toEqual([])
    expect(parse('all=yes').showAll).toBe(false)
  })

  it('pins the week only when season and week are both valid', () => {
    expect(parse('season=2026').season).toBeNull()
    expect(parse('week=9').week).toBeNull()
    expect(parse('season=2026&week=99')).toMatchObject({ season: null, week: null })
    expect(parse('season=2026&week=9')).toMatchObject({ season: 2026, week: 9 })
  })

  it('distinguishes game=all from a numeric game', () => {
    expect(parse('game=all').games).toEqual([])
    expect(parse('game=121&game=122').games).toEqual(['121', '122'])
  })
})

describe('game view params', () => {
  it('round trips and omits defaults', () => {
    expect(gameViewSearch({ market: null, position: 'all', showAll: false }).toString()).toBe('')
    expect(parseGameView(new URLSearchParams(gameViewSearch({ market: 'receptions', position: 'RB', showAll: true }).toString()))).toEqual({ market: 'receptions', position: 'RB', showAll: true })
  })

  it('ignores an unknown position', () => {
    expect(parseGameView(new URLSearchParams('position=zz'))).toEqual({ market: null, position: 'all', showAll: false })
  })
})
