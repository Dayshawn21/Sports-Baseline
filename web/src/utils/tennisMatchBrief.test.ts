import { describe, expect, it } from 'vitest'
import type { MatchDetail, MatchPrediction, MatchResearch, MatchResearchStats } from '~/types/tennis'
import { tennisBriefCaveat, tennisBriefFacts, tennisForecastStatus, tennisMatchBrief } from '~/utils/tennisMatchBrief'

const prediction: MatchPrediction = {
  matchId: 5, startUtc: null, p1Name: 'Jakub Mensik', p2Name: 'Ben Shelton', tour: 'ATP', tourLabel: 'ATP',
  surface: 'Hard', tournament: 'Tokyo', round: 'R16', p1WinProb: 0.46, p2WinProb: 0.54,
  p1EloProb: 0.463, p1MlProb: 0.618, p1MarketProb: 0.45, ensembleWeights: { market: 0.9, elo: 0.2 }, qualityFlags: [],
  p1OddsAmerican: 122, p2OddsAmerican: -148, h2hP1Wins: 1, h2hP2Wins: 2,
}

function stats(overrides: Partial<MatchResearchStats> = {}): MatchResearchStats {
  return {
    surface: 'Hard', matchesCount: 30, computedAt: '2026-11-02T10:00:00Z', winRate: 0.62, holdPct: null,
    returnPointsWon: null, breakConversionPct: null, firstInPct: null, firstServeWon: null, secondServeWon: null,
    firstReturnWon: null, secondReturnWon: null, thinSample: false, statPeriod: 'last_52w', source: 'TA', snapshotBasis: 'x',
    ...overrides,
  }
}

function workload(days: number | null) {
  return {
    windowStart: '2026-10-01', windowEndExclusive: '2026-11-01', previousMatchDate: null, calendarDaysSinceMatch: days,
    matchesPlayed: 0, completedSets: 0, matchesWithCompleteScores: 0, minutesPlayed: null, dateBasis: 'x',
    historyLookbackDays: 30, source: 'x',
  }
}

const research: MatchResearch = {
  players: [
    { playerId: 1, eloAsOfDate: '2026-11-01', surfaceStats: stats(), overallStats: null, workload: workload(2) },
    { playerId: 2, eloAsOfDate: '2026-11-01', surfaceStats: stats({ winRate: 0.58, computedAt: '2026-11-03T10:00:00Z' }), overallStats: null, workload: workload(6) },
  ],
  odds: [{ book: 'draftkings', fetchedAt: '2026-11-04T15:00:00Z' }],
  oddsCutoff: '2026-11-05T00:00:00Z',
  eloSource: 'TennisAbstract; latest available ratings',
}

function detail(overrides: Partial<MatchDetail> = {}): MatchDetail {
  return {
    matchId: 5, status: 'finished', startUtc: '2026-11-05T02:00:00Z', tour: 'ATP', tourLabel: 'ATP', surface: 'Hard',
    indoor: true, tournament: 'Tokyo', round: 'R16', bestOf: 3, score: '6-4 7-5', winnerSide: 'p2',
    p1: { playerId: 1, name: 'Jakub Mensik', rank: 19, hand: 'R', country: 'CZE', elo: 1942, eloSurface: 1968.4 },
    p2: { playerId: 2, name: 'Ben Shelton', rank: 7, hand: 'L', country: 'USA', elo: 1980, eloSurface: 1994 },
    h2h: { p1Wins: 1, p2Wins: 2, surfaceP1Wins: 1, surfaceP2Wins: 1 },
    meetings: [], research,
    prediction, predictionSource: 'stored', predictionGeneratedAt: '2026-11-05T01:30:00Z', modelVersion: 'ensemble-v3', mlPick: null,
    ...overrides,
  }
}

const marketOnly: MatchPrediction = { ...prediction, p1WinProb: 0.45, p2WinProb: 0.55, ensembleWeights: { market: 1 }, qualityFlags: ['elo_unreliable'] }

describe('tennisForecastStatus', () => {
  it('is a model forecast when ELO or ML carries weight', () => {
    expect(tennisForecastStatus(detail())).toBe('model')
  })

  it('is market only when the market is the sole weighted input', () => {
    expect(tennisForecastStatus(detail({ prediction: marketOnly }))).toBe('market')
    expect(tennisForecastStatus(detail({ prediction: { ...marketOnly, ensembleWeights: { market: 1, elo: 0 } } }))).toBe('market')
  })

  it('falls back to the inputs present when stored weights are missing', () => {
    expect(tennisForecastStatus(detail({ prediction: { ...prediction, ensembleWeights: {} } }))).toBe('model')
    const priceOnly = { ...prediction, ensembleWeights: {}, p1EloProb: null, p1MlProb: null }
    expect(tennisForecastStatus(detail({ prediction: priceOnly }))).toBe('market')
  })

  it('is none without a prediction or a probability', () => {
    expect(tennisForecastStatus(detail({ prediction: null }))).toBe('none')
    expect(tennisForecastStatus(detail({ prediction: { ...prediction, p1WinProb: null } }))).toBe('none')
  })
})

describe('tennisMatchBrief forecast', () => {
  it('leads with the favorite and the market beside a model forecast', () => {
    const brief = tennisMatchBrief(detail())
    expect(brief.forecast).toEqual({ status: 'model', headline: 'Shelton 54.0%', detail: 'Stored before the start · market 55.0%' })
  })

  it('never labels a market-only number as the model', () => {
    const brief = tennisMatchBrief(detail({ prediction: marketOnly }))
    expect(brief.forecast.status).toBe('market')
    expect(brief.forecast.headline).toBe('Shelton 55.0%')
    expect(brief.forecast.detail).toContain('not a model prediction')
    expect(brief.sources).toEqual(['De-vigged moneyline price', 'TennisAbstract ratings and stats'])
    expect(brief.updated?.label).toBe('Market estimate stored')
  })

  it('keeps the research when there is no forecast', () => {
    const brief = tennisMatchBrief(detail({ prediction: null, predictionGeneratedAt: null }))
    expect(brief.forecast).toEqual({ status: 'none', headline: null, detail: null })
    expect(brief.facts).toHaveLength(2)
    expect(brief.updated).toBeNull()
  })

  it('shows the result of a finished match', () => {
    expect(tennisMatchBrief(detail()).matchup.result).toBe('Final 6-4 7-5 · Ben Shelton won')
    expect(tennisMatchBrief(detail({ status: 'scheduled', winnerSide: null })).matchup.result).toBeNull()
  })

  it('links the Tennis Track Record and labels the forecast time as the forecast time', () => {
    const brief = tennisMatchBrief(detail())
    expect(brief.trackRecord?.path).toBe('/tennis/model')
    expect(brief.updated).toEqual({ label: 'Forecast made', value: 'Nov 4, 2026, 7:30 PM CT' })
    expect(brief.sources).toEqual(['Lineform model', 'TennisAbstract ratings and stats'])
  })

  it('credits Lineform for the ratings when the forecast used ours', () => {
    const own = { ...research, eloSource: 'Lineform; computed from match results' }
    expect(tennisMatchBrief(detail({ research: own })).sources).toEqual(['Lineform model', 'Lineform ELO', 'TennisAbstract stats'])
    const challenger = { ...research, eloSource: 'TennisMyLife; computed daily from match results' }
    expect(tennisMatchBrief(detail({ research: challenger })).sources).toEqual(
      ['Lineform model', 'ELO from TennisMyLife results', 'TennisAbstract stats'])
    const unrated = { ...research, eloSource: 'None; no current rating for both players' }
    expect(tennisMatchBrief(detail({ research: unrated })).sources).toEqual(['Lineform model', 'TennisAbstract stats'])
  })

  it('lists books as books with match odds, not as the source of the forecast', () => {
    const books = [{ book: 'draftkings', fetchedAt: '2026-11-04T15:00:00Z' }, { book: 'fanduel', fetchedAt: '2026-11-05T01:50:00Z' }]
    const brief = tennisMatchBrief(detail({ research: { ...research, odds: books } }))
    expect(brief.oddsBooks).toEqual(['DraftKings', 'FanDuel'])
    expect(brief.sources.some(source => /DraftKings|FanDuel/.test(source))).toBe(false)
  })

  it('dates research facts by their own snapshots, not by an older forecast', () => {
    const later = { ...research, players: research.players.map(item => ({ ...item, eloAsOfDate: '2026-11-20' })) }
    const brief = tennisMatchBrief(detail({ research: later }))
    expect(brief.updated?.value).toBe('Nov 4, 2026, 7:30 PM CT')
    expect(brief.facts[0].asOf).toBe('ELO as of Nov 20, 2026')
  })
})

describe('tennisBriefFacts', () => {
  it('takes the surface ELO gap and the head-to-head first', () => {
    expect(tennisBriefFacts(detail())).toEqual([
      { text: 'Shelton is 26 points higher on hard ELO (1994 vs 1968) than Mensik', asOf: 'ELO as of Nov 1, 2026' },
      { text: 'Shelton leads the head-to-head 2-1 (1-1 on hard)', asOf: null },
    ])
  })

  it('names both ELO dates when the players were rated on different days', () => {
    const split = { ...research, players: [{ ...research.players[0], eloAsOfDate: '2026-10-20' }, research.players[1]] }
    expect(tennisBriefFacts(detail({ research: split }))[0].asOf).toBe('ELO as of Oct 20, 2026 and Nov 1, 2026')
  })

  it('moves on to surface form and rest when earlier facts are missing', () => {
    const noElo = detail({
      p1: { ...detail().p1, elo: null, eloSurface: null },
      h2h: { p1Wins: 0, p2Wins: 0, surfaceP1Wins: null, surfaceP2Wins: null },
    })
    expect(tennisBriefFacts(noElo)).toEqual([
      { text: 'Last 52 weeks on hard: Mensik won 62% of matches, Shelton 58%', asOf: 'stats refreshed Nov 3, 2026, 4:00 AM CT' },
      { text: 'Days since last match: Mensik 2, Shelton 6', asOf: null },
    ])
  })

  it('returns what exists rather than inventing facts', () => {
    const bare = detail({
      research: null, p1: { ...detail().p1, elo: null, eloSurface: null },
      h2h: { p1Wins: 0, p2Wins: 0, surfaceP1Wins: null, surfaceP2Wins: null },
    })
    expect(tennisBriefFacts(bare)).toEqual([{ text: 'No previous meeting on record', asOf: null }])
  })

  it('does not claim no meeting when a meeting is stored under a 0-0 aggregate', () => {
    const meeting = { matchDate: '2025-03-01', tournament: 'Miami', round: 'R32', surface: 'Hard', score: '6-3 6-4', winnerSide: 'p2' as const }
    const bare = detail({
      research: null, p1: { ...detail().p1, elo: null, eloSurface: null },
      h2h: { p1Wins: 0, p2Wins: 0, surfaceP1Wins: null, surfaceP2Wins: null }, meetings: [meeting],
    })
    expect(tennisBriefFacts(bare)).toEqual([])
  })
})

describe('tennisBriefCaveat', () => {
  it('names why the market stood alone', () => {
    expect(tennisBriefCaveat(detail({ prediction: marketOnly }), 'market'))
      .toBe('The model added nothing to the book price. ELO was left out because a player had too few rated matches.')
    expect(tennisBriefCaveat(detail({ prediction: { ...marketOnly, p1EloProb: 0.7 } }), 'market'))
      .toBe('The model added nothing to the book price. ELO was left out because it differed from the market by 15 points or more.')
  })

  it('reports stale odds on a market-only forecast as well', () => {
    const stale = { ...marketOnly, qualityFlags: ['elo_unreliable', 'stale_odds'] }
    expect(tennisBriefCaveat(detail({ prediction: stale }), 'market')).toBe(
      'The model added nothing to the book price. ELO was left out because a player had too few rated matches. '
      + 'The odds were more than 6 hours old when this forecast was made.')
  })

  it('separates a finished match without a stored forecast from an upcoming one', () => {
    expect(tennisBriefCaveat(detail({ prediction: null }), 'none')).toContain('nothing to grade')
    expect(tennisBriefCaveat(detail({ prediction: null, status: 'scheduled' }), 'none')).toContain('No forecast yet')
  })

  it('flags stale odds, then thin samples, on a model forecast', () => {
    expect(tennisBriefCaveat(detail({ prediction: { ...prediction, qualityFlags: ['stale_odds'] } }), 'model'))
      .toBe('The odds were more than 6 hours old when this forecast was made.')
    const thin = detail({ research: { ...research, players: [{ ...research.players[0], surfaceStats: stats({ thinSample: true }) }, research.players[1]] } })
    expect(tennisBriefCaveat(thin, 'model')).toBe('Jakub Mensik has a thin 52-week hard sample.')
  })
})
