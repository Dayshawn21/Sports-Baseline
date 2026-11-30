import { describe, expect, it } from 'vitest'
import type { AdoptedPick, MatchPrediction, PropLine } from '~/types/tennis'
import { upNext, validatedPicks } from '~/utils/homeToday'
import type { HomeSportView } from '~/utils/home'
import type { HomeNextGame, HomeSource } from '~/utils/homeSources'

const NOW = Date.UTC(2026, 10, 30, 17, 0)
const at = (hours: number) => new Date(NOW + hours * 3_600_000).toISOString()

function match(matchId: number, hours: number): MatchPrediction {
  return {
    matchId, startUtc: at(hours), p1Name: `P${matchId}`, p2Name: `Q${matchId}`, tour: 'ATP', surface: null,
    tournament: null, round: null, p1WinProb: null, p2WinProb: null, p1EloProb: null, p1MlProb: null, p1MarketProb: null,
    ensembleWeights: {}, qualityFlags: [], p1OddsAmerican: -110, p2OddsAmerican: 100, h2hP1Wins: 0, h2hP2Wins: 0,
    p1Id: 10 + matchId * 2, p2Id: 11 + matchId * 2,
  }
}

const adopted = (margin: number, side: AdoptedPick['side'] = 'over'): AdoptedPick =>
  ({ side, probability: 0.577 + margin, breakEven: 0.577, margin, rule: 'r', projectionVersion: 'props-v3' })

function prop(id: number, overrides: Partial<PropLine> = {}): PropLine {
  return {
    id, playerId: 12, playerName: 'P1', matchId: 1, source: 'prizepicks', statType: 'Total Games', line: '20.5', oddsType: 'standard',
    fetchedAt: at(-1), startTime: at(3), pOver: 0.6, pUnder: 0.4, confidence: null, recommendation: 'OVER', statAvg: 22, edgePct: 7,
    projectionStatus: 'ok', dataQualityFlags: [], ...overrides,
  }
}

describe('validatedPicks', () => {
  const matches = [match(1, 3), match(2, 5)]

  it('lists only adopted lines still to come, in the board order (largest margin first)', () => {
    const picks = validatedPicks([
      prop(1, { adoptedPick: adopted(0.02) }),
      prop(2),
      prop(3, { adoptedPick: adopted(0.05, 'under'), oddsType: 'demon', playerId: 14, playerName: 'P2', matchId: 2, startTime: at(5) }),
      prop(4, { adoptedPick: adopted(0.09), startTime: at(-1) }),
    ], matches, NOW)
    expect(picks.map(pick => pick.key)).toEqual(['3', '1'])
    expect(picks[0]).toMatchObject({
      playerName: 'P2', side: 'UNDER', line: '20.5', market: 'Total games', payout: 'demon', matchup: 'P2 vs Q2',
      when: '4:00 PM CT', probability: '62.7%', breakEven: '57.7%', margin: '+5.0 pts',
    })
    expect(picks[0].path).toContain('/tennis/player/14?')
  })

  it('is empty when nothing is adopted', () => {
    expect(validatedPicks([prop(1), prop(2)], matches, NOW)).toEqual([])
  })
})

function sport(code: HomeSportView['data']['sport'], schedule: HomeNextGame[]): HomeSportView {
  const source: HomeSource = { gameCount: schedule.length, startsMs: [], propLines: null, gaps: [], moneyline: [], nextGames: [], schedule, period: null, days: [] }
  return { data: { sport: code, status: 'ready', gameCount: schedule.length, startsMs: [] }, source }
}

const game = (key: string, hours: number): HomeNextGame => ({ key, title: key, when: `${hours}h`, path: `/x/${key}`, startMs: NOW + hours * 3_600_000 })

describe('upNext', () => {
  it('merges every sport soonest first, tags each with its sport and stops at the limit', () => {
    const rows = upNext([
      sport('nfl', [game('KC @ SEA', 5)]),
      sport('nba', [game('CHI @ MIL', 2), game('BOS @ NY', 6)]),
      sport('tennis', [game('Fils vs Michelsen', 1)]),
    ], 3)
    expect(rows.map(row => [row.sport, row.title])).toEqual([['Tennis', 'Fils vs Michelsen'], ['NBA', 'CHI @ MIL'], ['NFL', 'KC @ SEA']])
  })

  it('takes at most perSport games from each sport', () => {
    const rows = upNext([
      sport('tennis', [game('T1', 1), game('T2', 1.5), game('T3', 2)]),
      sport('nfl', [game('KC @ SEA', 9)]),
    ], 8, 2)
    expect(rows.map(row => row.title)).toEqual(['T1', 'T2', 'KC @ SEA'])
  })

  it('is empty when no sport has a game to come', () => {
    expect(upNext([sport('nhl', [])], 8)).toEqual([])
  })
})
