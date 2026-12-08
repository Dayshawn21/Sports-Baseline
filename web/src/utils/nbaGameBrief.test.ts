import { describe, expect, it } from 'vitest'
import type { NbaGameDetail, NbaInjury, NbaTeamSeasonStats, NbaTeamStat } from '~/types/nba'
import { nbaBriefCaveat, nbaBriefFacts, nbaForecastStatus, nbaGameBrief } from '~/utils/nbaGameBrief'

const FETCHED = '2026-11-20T18:00:00Z'
const TIP = '2026-11-21T00:30:00Z'
const NOW = new Date('2026-11-20T20:00:00Z')

function rate(total: number | null, games: number) {
  return { perGame: total == null || games === 0 ? null : Math.round(total / games * 10) / 10, total, rank: 1, games, rankedTeams: 30 }
}

/** `scored` and `allowed` are per-game averages; the rates carry their season totals. */
function team(code: string, scored: number, allowed: number, games = 15): NbaTeamSeasonStats {
  const stats = Object.fromEntries((['points', 'rebounds', 'assists', 'threes_made', 'blocks'] as NbaTeamStat[])
    .map(key => [key, { for: rate(10 * games, games), allowed: rate(10 * games, games) }])) as NbaTeamSeasonStats['stats']
  stats.points = { for: rate(Math.round(scored * games), games), allowed: rate(Math.round(allowed * games), games) }
  return { team: code, completedGames: games, stats }
}

let injuryId = 0

function injury(teamCode: string, status: string): NbaInjury {
  injuryId += 1
  return {
    espnAthleteId: `athlete-${injuryId}`, playerId: null, playerName: 'Player', team: teamCode, athleteTeam: null,
    status, detail: null, sourceUpdatedAt: null, returnDate: null, fetchedAt: FETCHED,
  }
}

function game(overrides: Partial<NbaGameDetail> = {}): NbaGameDetail {
  return {
    gameId: 21320, season: 2026, week: null, gameType: 'REG', gameDate: '2026-11-20', startUtc: TIP,
    status: 'scheduled', awayTeam: 'BOS', homeTeam: 'DET', awayTeamName: 'Boston Celtics', homeTeamName: 'Detroit Pistons',
    awayScore: null, homeScore: null, awayRecord: { wins: 10, losses: 5 }, homeRecord: { wins: 7, losses: 8 }, propLineCount: 61,
    moneyline: { book: 'draftkings', homeOdds: 154, awayOdds: -185, homeWinProbability: 0.38, fetchedAt: FETCHED },
    spread: { book: 'draftkings', homeLine: 5.5, homeOdds: -112, awayOdds: -108, fetchedAt: FETCHED },
    total: { book: 'fanduel', line: 221.5, overOdds: -110, underOdds: -110, fetchedAt: FETCHED },
    lineMovement: [], lineHistory: [],
    injuryReport: { source: 'ESPN', fetchedAt: FETCHED, freshness: 'fresh', injuries: [injury('BOS', 'Out'), injury('DET', 'Out'), injury('DET', 'Out'), injury('DET', 'Day-To-Day')] },
    teamStats: { season: 2026, beforeDate: '2026-11-20', basis: 'stored_player_box_scores', away: team('BOS', 118.2, 110.1), home: team('DET', 112.0, 114.3) },
    ...overrides,
  }
}

describe('nbaForecastStatus', () => {
  it('is a market estimate when a pre-tip moneyline is stored', () => {
    expect(nbaForecastStatus(game())).toBe('market')
  })

  it('is never a model forecast, since NBA has no game model', () => {
    expect(nbaGameBrief(game(), NOW).forecast.status).not.toBe('model')
  })

  it('is none when the tip time is unknown, even on a completed game with a moneyline', () => {
    expect(nbaForecastStatus(game({ startUtc: null, status: 'completed', awayScore: 104, homeScore: 112 }))).toBe('none')
    expect(nbaForecastStatus(game({ startUtc: 'not a time' }))).toBe('none')
  })

  it('is none without a moneyline, or with one stamped at or after tip-off', () => {
    expect(nbaForecastStatus(game({ moneyline: null }))).toBe('none')
    expect(nbaForecastStatus(game({ moneyline: { ...game().moneyline!, fetchedAt: TIP } }))).toBe('none')
  })
})

describe('nbaGameBrief', () => {
  it('leads the estimate with the favorite and names the book that priced it', () => {
    const brief = nbaGameBrief(game(), NOW)
    expect(brief.forecast).toEqual({ status: 'market', headline: 'BOS 62.0%', detail: 'De-vigged DraftKings moneyline, not a model prediction' })
    expect(brief.sources).toEqual(['DraftKings moneyline', 'Stored NBA results and box scores'])
    expect(brief.oddsBooks).toEqual(['DraftKings', 'FanDuel'])
    expect(brief.updated).toEqual({ label: 'Price fetched', value: 'Nov 20, 2026, 12:00 PM CT' })
    expect(brief.trackRecord).toEqual({ path: '/nba/model', label: 'NBA Track Record' })
    expect(brief.matchup).toEqual({ sides: ['Boston Celtics', 'Detroit Pistons'], joiner: '@', context: 'Regular season', result: null })
  })

  it('keeps the research and drops the price time when there is no estimate', () => {
    const brief = nbaGameBrief(game({ moneyline: null }), NOW)
    expect(brief.forecast).toEqual({ status: 'none', headline: null, detail: null })
    expect(brief.facts).toHaveLength(2)
    expect(brief.updated).toBeNull()
    expect(brief.sources).toEqual(['Stored NBA results and box scores'])
  })

  it('shows the final score and winner', () => {
    const final = nbaGameBrief(game({ status: 'completed', awayScore: 104, homeScore: 112 }), NOW)
    expect(final.matchup.result).toBe('Final BOS 104, DET 112 · Detroit Pistons won')
  })
})

describe('nbaBriefFacts', () => {
  it('takes pre-game records, then the season point margin dated by its cutoff', () => {
    expect(nbaBriefFacts(game(), NOW)).toEqual([
      { text: 'Regular-season records before this game: BOS 10-5, DET 7-8', asOf: null },
      { text: 'Average point margin this season: BOS +8.1, DET -2.3', asOf: 'games before Nov 20, 2026' },
    ])
  })

  it('falls back to ESPN players listed out, dated by the report', () => {
    const early = game({ awayRecord: { wins: 0, losses: 0 }, homeRecord: { wins: 0, losses: 0 } })
    const facts = nbaBriefFacts(early, NOW)
    expect(facts[1]).toEqual({ text: 'ESPN lists BOS with 1 player out, DET with 2 players out', asOf: 'report Nov 20, 2026, 12:00 PM CT' })
  })

  it('computes the margin from season totals and rounds once', () => {
    const close = team('BOS', 0, 0, 3)
    close.stats.points = { for: rate(331, 3), allowed: rate(329, 3) }
    expect(close.stats.points.for.perGame! - close.stats.points.allowed.perGame!).toBeCloseTo(0.6, 5)
    const facts = nbaBriefFacts(game({ teamStats: { ...game().teamStats!, away: close } }), NOW)
    expect(facts[1].text).toBe('Average point margin this season: BOS +0.7, DET -2.3')
  })

  it('skips the margin when totals are missing', () => {
    const noTotals = team('BOS', 118, 110)
    noTotals.stats.points.for.total = null
    expect(nbaBriefFacts(game({ teamStats: { ...game().teamStats!, away: noTotals } }), NOW)[1].text).toMatch(/^ESPN/)
  })

  it('skips the margin on a small or partial sample', () => {
    const thin = game({ teamStats: { ...game().teamStats!, away: team('BOS', 118, 110, 2) } })
    expect(nbaBriefFacts(thin, NOW)[1].text).toMatch(/^ESPN/)
    const partial = team('BOS', 118, 110)
    partial.stats.points.for.games = 14
    expect(nbaBriefFacts(game({ teamStats: { ...game().teamStats!, away: partial } }), NOW)[1].text).toMatch(/^ESPN/)
  })

  it('skips a stale or post-tip injury report rather than presenting it as current', () => {
    const stale = game({
      awayRecord: { wins: 0, losses: 0 }, homeRecord: { wins: 0, losses: 0 },
      injuryReport: { ...game().injuryReport, freshness: 'stale' },
    })
    expect(nbaBriefFacts(stale, NOW)).toHaveLength(1)
    const afterTip = game({
      awayRecord: { wins: 0, losses: 0 }, homeRecord: { wins: 0, losses: 0 },
      injuryReport: { ...game().injuryReport, fetchedAt: '2026-11-21T01:00:00Z' },
    })
    expect(nbaBriefFacts(afterTip, new Date('2026-11-21T03:00:00Z'))).toHaveLength(1)
  })

  it('returns nothing rather than inventing facts', () => {
    const bare = game({
      awayRecord: { wins: 0, losses: 0 }, homeRecord: { wins: 0, losses: 0 }, teamStats: null,
      injuryReport: { source: 'ESPN', fetchedAt: null, freshness: 'unavailable', injuries: [] },
    })
    expect(nbaBriefFacts(bare, NOW)).toEqual([])
  })
})

describe('nbaBriefCaveat', () => {
  it('says the estimate is the book price, not a Lineform prediction', () => {
    expect(nbaBriefCaveat(game(), 'market')).toContain('not a Lineform prediction')
  })

  it('separates a final game without a price from an upcoming one', () => {
    expect(nbaBriefCaveat(game({ status: 'completed', awayScore: 1, homeScore: 2 }), 'none')).toContain('No pre-tip moneyline')
    expect(nbaBriefCaveat(game(), 'none')).toBe('No moneyline stored for this game yet.')
  })
})
