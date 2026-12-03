import { describe, expect, it } from 'vitest'
import type { SoccerSlateGame } from '~/types/soccer'
import {
  competitionLabel, filterByCompetition, parseCompetition, parseMatchId, seasonLabel, slateCompetitions, soccerGameState, soccerRecordLabel,
  soccerSlateLine, soccerSlateRow, soccerSlateSummary,
} from '~/utils/soccerSlate'

const KICK_OFF = '2026-11-29T15:00:00Z'
const BEFORE = new Date('2026-11-29T12:00:00Z')
const AFTER = new Date('2026-11-29T23:30:00Z')

function game(overrides: Partial<SoccerSlateGame> = {}): SoccerSlateGame {
  return {
    gameId: 1, competition: 'eng.1', season: 2026, week: 13, gameDate: '2026-11-29', startUtc: KICK_OFF,
    status: 'scheduled', homeTeam: '359', homeTeamName: 'Arsenal', awayTeam: '363', awayTeamName: 'Chelsea',
    homeScore: null, awayScore: null,
    homeRecord: { wins: 9, draws: 2, losses: 1 }, awayRecord: { wins: 0, draws: 0, losses: 0 },
    market: null, ...overrides,
  }
}

const MARKET = {
  book: 'pinnacle' as const, fetchedAt: '2026-11-29T09:00:00Z',
  homeOdds: 120, drawOdds: 250, awayOdds: 210, homeProbability: 0.44, drawProbability: 0.27, awayProbability: 0.29,
}

describe('competitions', () => {
  it('names the five leagues and shows an unknown slug as stored', () => {
    expect(competitionLabel('esp.1')).toBe('LaLiga')
    expect(competitionLabel('uefa.champions')).toBe('uefa.champions')
  })

  it('names MLS, accepts it from the URL and lists it after the European leagues', () => {
    expect(competitionLabel('usa.1')).toBe('MLS')
    expect(parseCompetition('usa.1')).toBe('usa.1')
    const games = [game({ gameId: 1, competition: 'usa.1' }), game({ gameId: 2, competition: 'ita.1' })]
    expect(slateCompetitions(games)).toEqual(['ita.1', 'usa.1'])
  })

  it('labels MLS seasons by calendar year and European seasons by both years', () => {
    expect(seasonLabel('usa.1', 2026)).toBe('2026 season')
    expect(seasonLabel('eng.1', 2026)).toBe('2026-27 season')
    expect(seasonLabel('ita.1', 2099)).toBe('2099-00 season')
  })

  it('accepts only a known league from the URL', () => {
    expect(parseCompetition('ger.1')).toBe('ger.1')
    expect(parseCompetition('nhl')).toBeNull()
    expect(parseCompetition(null)).toBeNull()
  })

  it('lists the leagues on the date in filter order and filters to one', () => {
    const games = [game({ gameId: 1, competition: 'fra.1' }), game({ gameId: 2, competition: 'eng.1' }), game({ gameId: 3, competition: 'fra.1' })]
    expect(slateCompetitions(games)).toEqual(['eng.1', 'fra.1'])
    expect(filterByCompetition(games, 'fra.1').map(entry => entry.gameId)).toEqual([1, 3])
    expect(filterByCompetition(games, null)).toHaveLength(3)
    expect(filterByCompetition(games, 'ita.1')).toEqual([])
  })
})

describe('soccerGameState', () => {
  it('reads a stored final as full time, whatever the clock', () => {
    expect(soccerGameState('final', KICK_OFF, BEFORE)).toEqual({ state: 'final', label: 'Full time' })
  })

  it('keeps postponed, canceled and abandoned matches off the clock', () => {
    expect(soccerGameState('postponed', KICK_OFF, AFTER).state).toBe('off')
    expect(soccerGameState('canceled', KICK_OFF, AFTER).state).toBe('off')
    expect(soccerGameState('abandoned', KICK_OFF, AFTER)).toEqual({ state: 'off', label: 'Abandoned' })
  })

  it('follows the shared clock rule for a scheduled match', () => {
    expect(soccerGameState('scheduled', KICK_OFF, BEFORE).state).toBe('upcoming')
    expect(soccerGameState('scheduled', KICK_OFF, new Date('2026-11-29T16:00:00Z'))).toEqual({ state: 'started', label: 'Kicked off' })
    expect(soccerGameState('scheduled', KICK_OFF, AFTER).state).toBe('pending')
  })
})

describe('soccerRecordLabel', () => {
  it('writes wins, draws, losses, or no matches yet', () => {
    expect(soccerRecordLabel({ wins: 9, draws: 2, losses: 1 })).toBe('9-2-1')
    expect(soccerRecordLabel({ wins: 0, draws: 1, losses: 0 })).toBe('0-1-0')
    expect(soccerRecordLabel({ wins: 0, draws: 0, losses: 0 })).toBe('No matches yet')
  })
})

describe('soccerSlateRow', () => {
  it('shows names, records and no prices when none are stored', () => {
    const row = soccerSlateRow(game(), BEFORE)
    expect(row.home).toEqual({ name: 'Arsenal', record: '9-2-1', score: null })
    expect(row.away.record).toBe('No matches yet')
    expect(row.competitionLabel).toBe('Premier League')
    expect(row.prices).toBeNull()
  })

  it('shows each outcome as a probability over its American price', () => {
    const row = soccerSlateRow(game({ market: MARKET }), BEFORE)
    expect(row.prices).toEqual({
      home: { value: '44.0%', detail: '+120' }, draw: { value: '27.0%', detail: '+250' }, away: { value: '29.0%', detail: '+210' },
    })
  })

  it('shows the score only once the match is final', () => {
    expect(soccerSlateRow(game({ status: 'final', homeScore: 2, awayScore: 1 }), AFTER).home.score).toBe(2)
    expect(soccerSlateRow(game({ homeScore: 2, awayScore: 1 }), BEFORE).home.score).toBeNull()
  })
})

describe('soccerSlateSummary', () => {
  it('counts matches, finals and priced matches, with the newest price time', () => {
    const summary = soccerSlateSummary([
      game({ gameId: 1, status: 'final', homeScore: 1, awayScore: 1 }),
      game({ gameId: 2, market: MARKET }),
      game({ gameId: 3, market: { ...MARKET, fetchedAt: '2026-11-29T10:00:00Z' } }),
    ])
    expect(summary).toMatchObject({ games: 3, finals: 1, priced: 2, oddsUpdatedMs: Date.parse('2026-11-29T10:00:00Z') })
  })

  it('has no price time without prices', () => {
    expect(soccerSlateSummary([game()])).toMatchObject({ oddsUpdated: null, oddsUpdatedMs: null, priced: 0 })
  })
})

describe('soccerSlateLine', () => {
  it('names the date, the matches, the finals and the newest price time', () => {
    const games = [game({ gameId: 1, status: 'final', homeScore: 1, awayScore: 0 }), game({ gameId: 2, market: MARKET })]
    expect(soccerSlateLine('Sun, Nov 29', games, [Date.parse(KICK_OFF)], BEFORE.getTime()))
      .toBe('Sun, Nov 29 · 2 matches · 1 final · prices Sun 3:00 AM CT')
  })

  it('leaves prices out when none are stored, and shows the date alone with no matches', () => {
    expect(soccerSlateLine('Sun, Nov 29', [game()], [], BEFORE.getTime())).toBe('Sun, Nov 29 · 1 match')
    expect(soccerSlateLine('Sun, Nov 29', [], [], BEFORE.getTime())).toBe('Sun, Nov 29')
  })
})

describe('parseMatchId', () => {
  it('accepts only a positive whole id', () => {
    expect(parseMatchId('184298')).toBe(184298)
    for (const bad of [undefined, '', '0', '-3', '1.5', 'abc', '99999999999999999999']) expect(parseMatchId(bad)).toBeNull()
  })
})
