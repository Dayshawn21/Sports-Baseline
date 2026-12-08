import { describe, expect, it } from 'vitest'
import type { NflGameDetail, NflGameNotes, NflNoteInjury, NflQbChange, NflSlateGame, NflTeamStat, NflTeamStats } from '~/types/nfl'
import { NFL_GAME_MODEL_CAVEAT } from '~/utils/nflGameModel'
import { nflBriefCaveat, nflBriefFacts, nflForecastStatus, nflGameBrief } from '~/utils/nflGameBrief'

const KICKOFF = '2026-12-06T18:00:00Z'
const NO_STAT: NflTeamStat = { value: null, rank: null }

const MODEL = {
  modelVersion: 'nfl-elo-v1', homeElo: 1580, awayElo: 1520, homeWinProbability: 0.642, homeSpread: -4.5, total: 44.5,
  marketHomeWinProbability: 0.61,
}

function game(overrides: Partial<NflSlateGame> = {}): NflSlateGame {
  return {
    gameId: 9, gameDate: '2026-12-06', startUtc: KICKOFF, awayTeam: 'BUF', homeTeam: 'KC', status: 'scheduled', lines: [],
    odds: { book: 'draftkings', homeMoneyline: -165, awayMoneyline: 140, homeSpread: -3.5, total: 47.5 },
    awayContext: { games: 12, wins: 9, losses: 3, pointsForPerGame: 27.25, pointsAllowedPerGame: 19.5 },
    homeContext: { games: 12, wins: 8, losses: 4, pointsForPerGame: 24, pointsAllowedPerGame: 21.75 },
    weather: {
      venueType: 'outdoor', forecastFor: KICKOFF, temperatureF: 28, windMph: 17.6, windGustMph: 25, precipitationProbability: 20,
      fetchedAt: '2026-12-06T15:00:00Z',
    },
    model: MODEL,
    ...overrides,
  }
}

const DETAIL: NflGameDetail = {
  gameId: 9, season: 2026, week: 14, gameDate: '2026-12-06', startUtc: KICKOFF, awayTeam: 'BUF', homeTeam: 'KC', status: 'scheduled', lineHistory: [],
}

function stats(team: string): NflTeamStats {
  return {
    team, games: 0, efficiencyGames: 0, points: NO_STAT, passYards: NO_STAT, rushYards: NO_STAT, plays: NO_STAT,
    passAttempts: NO_STAT, rushAttempts: NO_STAT, passAttemptsAllowed: NO_STAT, rushAttemptsAllowed: NO_STAT,
    epaPerPlay: NO_STAT, successRate: NO_STAT, pointsAllowed: NO_STAT, passYardsAllowed: NO_STAT,
    rushYardsAllowed: NO_STAT, playsAllowed: NO_STAT, epaPerPlayAllowed: NO_STAT, successRateAllowed: NO_STAT,
  }
}

function injury(team: string, injuryStatus: string | null, updatedAt: string | null = '2026-12-05T20:00:00Z'): NflNoteInjury {
  return { playerId: 1, playerName: 'P', team, position: 'WR', injuryStatus, practiceStatus: null, injury: null, updatedAt }
}

function notes(overrides: Partial<NflGameNotes> = {}): NflGameNotes {
  return {
    gameId: 9, awayTeam: 'BUF', homeTeam: 'KC', injuries: [], depthChanges: [], lineMovement: [],
    awayForm: { team: 'BUF', restDays: null, shortWeek: false, recent: [] },
    homeForm: { team: 'KC', restDays: null, shortWeek: false, recent: [] },
    awayStats: stats('BUF'), homeStats: stats('KC'), awayScore: null, homeScore: null, awayQbChange: null, homeQbChange: null, bestLine: null,
    ...overrides,
  }
}

const NO_CONTEXT = { awayContext: null, homeContext: null }

describe('nflForecastStatus', () => {
  it('is a model forecast when the pre-game ELO line exists', () => {
    expect(nflForecastStatus(game())).toBe('model')
  })

  it('is a market estimate with a moneyline but no model line', () => {
    expect(nflForecastStatus(game({ model: null }))).toBe('market')
  })

  it('is none when kickoff is unknown, since the stored price may be from after the game', () => {
    expect(nflForecastStatus(game({ model: null, startUtc: null }))).toBe('none')
    expect(nflForecastStatus(game({ model: null, startUtc: 'not a time' }))).toBe('none')
  })

  it('is none with neither, or with a moneyline missing a side', () => {
    expect(nflForecastStatus(game({ model: null, odds: null }))).toBe('none')
    expect(nflForecastStatus(game({ model: null, odds: { ...game().odds!, awayMoneyline: null } }))).toBe('none')
  })
})

describe('nflGameBrief', () => {
  it('leads with the model favorite, says it is not a pick, and shows the market beside it', () => {
    const brief = nflGameBrief(DETAIL, game())
    expect(brief.forecast).toEqual({ status: 'model', headline: 'KC 64.2%', detail: 'Pre-game team-strength ELO, not a pick · market 61.0%' })
    expect(brief.sources[0]).toBe('Lineform team-strength model (ELO)')
    expect(brief.trackRecord).toEqual({ path: '/nfl/model', label: 'NFL Track Record' })
    expect(brief.matchup).toEqual({ sides: ['BUF', 'KC'], joiner: '@', context: 'Week 14', result: null })
    expect(brief.updated).toBeNull()
  })

  it('keeps the ELO forecast but drops the market price when kickoff is unknown', () => {
    const brief = nflGameBrief({ ...DETAIL, startUtc: null }, game({ startUtc: null }))
    expect(brief.forecast).toEqual({ status: 'model', headline: 'KC 64.2%', detail: 'Pre-game team-strength ELO, not a pick · no market price' })
    expect(brief.oddsBooks).toEqual([])
  })

  it('reads the market from the away side when the model favors the away team', () => {
    const away = game({ model: { ...MODEL, homeWinProbability: 0.4 } })
    expect(nflGameBrief(DETAIL, away).forecast.detail).toBe('Pre-game team-strength ELO, not a pick · market 39.0%')
  })

  it('never labels a market-only number as the model', () => {
    const brief = nflGameBrief(DETAIL, game({ model: null }))
    expect(brief.forecast.status).toBe('market')
    expect(brief.forecast.headline).toMatch(/^KC /)
    expect(brief.forecast.detail).toBe('De-vigged DraftKings moneyline, not a model prediction')
    expect(brief.sources).not.toContain('Lineform team-strength model (ELO)')
    expect(brief.sources[0]).toBe('DraftKings moneyline')
  })

  it('keeps the research when there is no forecast', () => {
    const brief = nflGameBrief(DETAIL, game({ model: null, odds: null }))
    expect(brief.forecast).toEqual({ status: 'none', headline: null, detail: null })
    expect(brief.facts).toHaveLength(2)
    expect(brief.oddsBooks).toEqual([])
  })

  it('shows the final score, including a tie', () => {
    const final = { ...DETAIL, status: 'completed' }
    expect(nflGameBrief(final, game(), notes({ awayScore: 20, homeScore: 27 })).matchup.result).toBe('Final BUF 20, KC 27 · KC won')
    expect(nflGameBrief(final, game(), notes({ awayScore: 20, homeScore: 20 })).matchup.result).toBe('Final BUF 20, KC 20 · Tie')
    expect(nflGameBrief(DETAIL, game(), notes({ awayScore: 20, homeScore: 27 })).matchup.result).toBeNull()
  })
})

describe('nflBriefFacts', () => {
  it('takes pre-week records, then the season point margin', () => {
    expect(nflBriefFacts(game(), 14)).toEqual([
      { text: 'Records before week 14: BUF 9-3, KC 8-4', asOf: null },
      { text: 'Average point margin this season: BUF +7.8, KC +2.3', asOf: 'games before week 14' },
    ])
  })

  it('falls back to an outdoor kickoff forecast dated by when it was stored', () => {
    expect(nflBriefFacts(game(NO_CONTEXT), 14)[0]).toEqual({
      text: 'Kickoff forecast: 28°F, wind 18 mph, 20% chance of rain', asOf: 'forecast Sun, Dec 6 9:00 AM CT',
    })
  })

  it('skips weather for a dome or a forecast stored after kickoff', () => {
    expect(nflBriefFacts(game({ ...NO_CONTEXT, weather: { ...game().weather, venueType: 'dome' } }), 14)).toEqual([])
    const late = { ...game().weather, fetchedAt: '2026-12-06T19:00:00Z' }
    expect(nflBriefFacts(game({ ...NO_CONTEXT, weather: late }), 14)).toEqual([])
  })

  it('counts players listed out, but never reads an empty report as none out', () => {
    const bare = game({ ...NO_CONTEXT, weather: { ...game().weather, venueType: 'dome' } })
    const listed = notes({ injuries: [injury('BUF', 'Out'), injury('KC', 'Questionable'), injury('KC', 'Out'), injury('KC', 'Out')] })
    expect(nflBriefFacts(bare, 14, listed)).toEqual([{
      text: 'Injury reports list BUF with 1 player out, KC with 2 players out', asOf: 'report stored Sat, Dec 5 2:00 PM CT',
    }])
    expect(nflBriefFacts(bare, 14, notes())).toEqual([])
  })

  it('dates the report by its latest entry and drops one stored at or after kickoff', () => {
    const bare = game({ ...NO_CONTEXT, weather: { ...game().weather, venueType: 'dome' } })
    const mixed = notes({ injuries: [injury('BUF', 'Out'), injury('KC', 'Out', '2026-12-06T16:30:00Z')] })
    expect(nflBriefFacts(bare, 14, mixed)[0].asOf).toBe('report stored Sun, Dec 6 10:30 AM CT')
    const restated = notes({ injuries: [injury('BUF', 'Out'), injury('KC', 'Out', KICKOFF)] })
    expect(nflBriefFacts(bare, 14, restated)).toEqual([])
    const undated = notes({ injuries: [injury('BUF', 'Out'), injury('KC', 'Out', null)] })
    expect(nflBriefFacts(bare, 14, undated)).toEqual([])
    expect(nflBriefFacts(game({ ...NO_CONTEXT, startUtc: null, weather: bare.weather }), 14, notes({ injuries: [injury('BUF', 'Out')] }))).toEqual([])
  })

  it('adds ties to a record when a team has any', () => {
    const tied = game({ ...NO_CONTEXT, homeContext: { ...game().homeContext!, games: 12, wins: 8, losses: 3 } })
    const withAway = { ...tied, awayContext: game().awayContext }
    expect(nflBriefFacts(withAway, 14)[0].text).toBe('Records before week 14: BUF 9-3, KC 8-3-1')
  })

  it('counts only teams that appear in the report, never a silent opponent as none out', () => {
    const bare = game({ ...NO_CONTEXT, weather: { ...game().weather, venueType: 'dome' } })
    expect(nflBriefFacts(bare, 14, notes({ injuries: [injury('BUF', 'Out')] }))).toEqual([{
      text: 'Injury report lists BUF with 1 player out', asOf: 'report stored Sat, Dec 5 2:00 PM CT',
    }])
  })

  it('skips the margin before three games', () => {
    const early = game({ homeContext: { ...game().homeContext!, games: 2 } })
    expect(nflBriefFacts(early, 3)[1].text).toMatch(/^Kickoff forecast/)
  })
})

describe('nflBriefCaveat', () => {
  const qb = (overrides: Partial<NflQbChange>): NflQbChange => ({
    team: 'KC', usualStarter: 'A', reasons: [], injuryStatus: null, injuryWeek: null,
    lastGameQb: null, lastGameWeek: null, previousQb1: null, ...overrides,
  })
  const noAdjust = ' The model does not adjust for QB availability.'

  it('states the QB evidence with its week rather than calling it a change for this game', () => {
    expect(nflBriefCaveat(DETAIL, 'model', notes({ homeQbChange: qb({ reasons: ['injured'], injuryStatus: 'Doubtful', injuryWeek: 13 }) })))
      .toBe(`KC's usual starter, A, was listed doubtful in week 13.${noAdjust}`)
    expect(nflBriefCaveat(DETAIL, 'model', notes({ awayQbChange: qb({ team: 'BUF', reasons: ['backup_started'], lastGameQb: 'B', lastGameWeek: 13 }) })))
      .toBe(`B led BUF in pass attempts in week 13.${noAdjust}`)
    expect(nflBriefCaveat(DETAIL, 'model', notes({ homeQbChange: qb({ reasons: ['depth_chart'], previousQb1: 'C' }) })))
      .toBe(`A replaced C as KC's QB1 on the latest depth chart.${noAdjust}`)
  })

  it('falls back to the standing model caveat without QB evidence', () => {
    expect(nflBriefCaveat(DETAIL, 'model', notes({ homeQbChange: qb({ reasons: ['injured'] }) }))).toBe(NFL_GAME_MODEL_CAVEAT)
    expect(nflBriefCaveat(DETAIL, 'model')).toBe(NFL_GAME_MODEL_CAVEAT)
  })

  it('says a market estimate is not a Lineform prediction', () => {
    expect(nflBriefCaveat(DETAIL, 'market')).toContain('not a Lineform prediction')
  })

  it('separates a final game from an upcoming one when there is no forecast', () => {
    expect(nflBriefCaveat({ ...DETAIL, status: 'completed' }, 'none', notes({ awayScore: 1, homeScore: 2 }))).toContain('pre-kickoff')
    expect(nflBriefCaveat(DETAIL, 'none')).toBe('No model line or moneyline stored for this game yet.')
  })
})
