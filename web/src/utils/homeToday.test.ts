import { describe, expect, it } from 'vitest'
import type { AdoptedPick, MatchPrediction, PropLine } from '~/types/tennis'
import type { NhlValidatedPick, NhlValidatedProps } from '~/types/nhl'
import { homePicks, nhlValidatedPicks, upNext, validatedPicks, type HomePick } from '~/utils/homeToday'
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
      playerName: 'P2', side: 'UNDER', line: '20.5', market: 'Total games', payout: 'demon', tag: 'ATP', matchup: 'P2 vs Q2',
      when: '4:00 PM CT', probability: '62.7%', breakEven: '57.7%', margin: '+5.0 pts',
    })
    expect(picks[0].path).toContain('/tennis/player/14?')
  })

  it('is empty when nothing is adopted', () => {
    expect(validatedPicks([prop(1), prop(2)], matches, NOW)).toEqual([])
  })
})

function nhlPick(id: string, overrides: Partial<NhlValidatedPick> = {}): NhlValidatedPick {
  return {
    providerPropId: id, gameId: 9, awayTeam: 'PIT', homeTeam: 'CAR', startUtc: at(3), playerId: 7, playerName: 'Ben Kindel',
    market: 'shots_on_goal', oddsType: 'goblin', line: 0.5, side: 'over', probability: 0.8857, breakEven: 0.7576, margin: 0.1281, ...overrides,
  }
}

const nhlProps = (picks: NhlValidatedPick[]): NhlValidatedProps =>
  ({ date: '2026-11-30', modelVersion: 'nhl-reference-v1', overProbabilityVersion: 'nhl-pover-v1', picks })

describe('nhlValidatedPicks', () => {
  it('writes each pick as a card that opens the player on that date and market', () => {
    expect(nhlValidatedPicks(nhlProps([nhlPick('a')]), NOW).cards).toEqual([{
      key: 'nhl:a', playerName: 'Ben Kindel', side: 'OVER', line: '0.5', market: 'Shots on goal', payout: 'goblin', tag: 'NHL',
      matchup: 'PIT @ CAR', when: '2:00 PM CT', probability: '88.6%', breakEven: '75.8%', margin: '+12.8 pts',
      path: '/nhl/player/7?date=2026-11-30&market=shots_on_goal',
    }])
  })

  it('drops a pick at puck drop and orders the rest by margin', () => {
    const { cards } = nhlValidatedPicks(nhlProps([
      nhlPick('a', { margin: 0.04 }), nhlPick('b', { margin: 0.09 }), nhlPick('started', { startUtc: at(0) }), nhlPick('next', { startUtc: at(0.01), margin: 0.05 }),
    ]), NOW)
    expect(cards.map(card => card.key)).toEqual(['nhl:b', 'nhl:next', 'nhl:a'])
  })

  it('shows six and links to the board with every pick on the page', () => {
    const { cards, links } = nhlValidatedPicks(nhlProps(Array.from({ length: 33 }, (_, index) => nhlPick(String(index)))), NOW)
    expect(cards).toHaveLength(6)
    expect(links).toEqual([{ label: 'All 33 NHL validated picks', path: '/nhl/props?date=2026-11-30&market=shots_on_goal&show=40' }])
  })

  it('leaves the row limit out when the board shows them all anyway', () => {
    const { links } = nhlValidatedPicks(nhlProps(Array.from({ length: 20 }, (_, index) => nhlPick(String(index)))), NOW)
    expect(links[0].path).toBe('/nhl/props?date=2026-11-30&market=shots_on_goal')
  })

  it('has no link when every pick is already a card, counting only games still to come', () => {
    const picks = [...Array.from({ length: 6 }, (_, index) => nhlPick(String(index))), nhlPick('started', { startUtc: at(-1) })]
    expect(nhlValidatedPicks(nhlProps(picks), NOW).links).toEqual([])
  })

  it('links each market on its own, since the board shows one at a time', () => {
    const { links } = nhlValidatedPicks(nhlProps([
      ...Array.from({ length: 6 }, (_, index) => nhlPick(String(index))), nhlPick('t', { market: 'time_on_ice', line: 17.5, margin: 0.03 }),
    ]), NOW)
    expect(links.map(link => link.label)).toEqual(['All NHL Shots on goal picks (6)', 'All NHL Time on ice picks (1)'])
  })

  it('is empty before the response lands and when nothing is adopted', () => {
    expect(nhlValidatedPicks(undefined, NOW)).toEqual({ cards: [], links: [] })
    expect(nhlValidatedPicks(nhlProps([]), NOW)).toEqual({ cards: [], links: [] })
  })
})

describe('homePicks', () => {
  const card = (key: string) => ({ key }) as HomePick
  const picks = (cards: HomePick[]) => ({ cards, links: [] })

  it('puts tennis first and shows whatever has loaded, even if the other sport failed', () => {
    expect(homePicks({ cards: [card('t')], status: 'ready' }, { ...picks([card('n')]), status: 'ready' }).cards.map(item => item.key)).toEqual(['t', 'n'])
    expect(homePicks({ cards: [], status: 'error' }, { ...picks([card('n')]), status: 'ready' }).status).toBe('ready')
    expect(homePicks({ cards: [card('t')], status: 'ready' }, { ...picks([]), status: 'loading' }).status).toBe('ready')
  })

  it.each([
    ['ready', 'ready', 'ready'], ['loading', 'ready', 'loading'], ['ready', 'loading', 'loading'],
    ['error', 'loading', 'loading'], ['error', 'ready', 'error'], ['ready', 'error', 'error'], ['error', 'error', 'error'],
  ] as const)('with no picks, tennis %s and NHL %s read as %s', (tennis, nhl, expected) => {
    expect(homePicks({ cards: [], status: tennis }, { ...picks([]), status: nhl }).status).toBe(expected)
  })
})

function sport(code: HomeSportView['data']['sport'], schedule: HomeNextGame[]): HomeSportView {
  const source: HomeSource = { gameCount: schedule.length, startsMs: [], propLines: null, gaps: [], moneyline: [], schedule }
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
