import { describe, expect, it } from 'vitest'
import type { SoccerMatchDetail, SoccerPriceStep } from '~/types/soccer'
import { soccerBriefCaveat, soccerBriefFacts, soccerForecastStatus, soccerMatchBrief } from '~/utils/soccerMatchBrief'

const KICKOFF = '2026-12-06T15:00:00Z'
const PRICES = { homeOdds: -105, drawOdds: 270, awayOdds: 300, homeProbability: 0.493, drawProbability: 0.262, awayProbability: 0.245 }

function step(fetchedAt: string, homeProbability: number, drawProbability: number, awayProbability: number): SoccerPriceStep {
  return { ...PRICES, homeProbability, drawProbability, awayProbability, fetchedAt }
}

function match(overrides: Partial<SoccerMatchDetail> = {}): SoccerMatchDetail {
  return {
    gameId: 812, competition: 'eng.1', season: 2026, week: 15, gameDate: '2026-12-06', startUtc: KICKOFF, status: 'scheduled',
    homeTeam: '359', homeTeamName: 'Arsenal', awayTeam: '363', awayTeamName: 'Chelsea', homeScore: null, awayScore: null,
    homeRecord: { wins: 9, draws: 2, losses: 1 }, awayRecord: { wins: 6, draws: 3, losses: 3 },
    market: { ...PRICES, book: 'pinnacle', fetchedAt: '2026-12-06T13:00:00Z' },
    pricesShown: true,
    priceHistory: [step('2026-12-04T15:00:00Z', 0.452, 0.271, 0.277), step('2026-12-06T13:00:00Z', 0.493, 0.262, 0.245)],
    ...overrides,
  }
}

const HIDDEN = { market: null, pricesShown: false, priceHistory: [] }
const FINAL = { status: 'final', homeScore: 2, awayScore: 1 }
const BEFORE = new Date('2026-12-06T12:00:00Z')
const AFTER = new Date('2026-12-07T09:00:00Z')

describe('soccerForecastStatus', () => {
  it('is a market estimate for a shown price stored before a known kick-off', () => {
    expect(soccerForecastStatus(match())).toBe('market')
  })

  it('is none when prices are hidden, missing, or not provably pre-kick-off', () => {
    expect(soccerForecastStatus(match(HIDDEN))).toBe('none')
    expect(soccerForecastStatus(match({ market: null }))).toBe('none')
    expect(soccerForecastStatus(match({ startUtc: null }))).toBe('none')
    expect(soccerForecastStatus(match({ market: { ...match().market!, fetchedAt: KICKOFF } }))).toBe('none')
  })
})

describe('soccerBriefFacts', () => {
  it('gives league records with points, then the largest pre-kick-off price move', () => {
    expect(soccerBriefFacts(match(FINAL), AFTER)).toEqual([
      { text: 'League records before Dec 6, 2026 (W-D-L): Arsenal 9-2-1 (29 pts), Chelsea 6-3-3 (21 pts)', asOf: null },
      { text: 'Pinnacle moved Arsenal from 45.2% to 49.3% before kick-off', asOf: 'first price Dec 4, 2026, 9:00 AM CT' },
    ])
  })

  it('says so far before kick-off, and before kick-off once it has passed even without a result', () => {
    expect(soccerBriefFacts(match(), BEFORE)[1].text).toBe('Pinnacle moved Arsenal from 45.2% to 49.3% so far')
    expect(soccerBriefFacts(match(), new Date(KICKOFF))[1].text).toBe('Pinnacle moved Arsenal from 45.2% to 49.3% before kick-off')
    expect(soccerBriefFacts(match({ status: 'scheduled' }), AFTER)[1].text).toBe('Pinnacle moved Arsenal from 45.2% to 49.3% before kick-off')
  })

  it('keeps an exact half-point move despite floating-point error', () => {
    const half = match({ priceHistory: [step('2026-12-04T15:00:00Z', 0.5, 0.2, 0.3), step('2026-12-06T13:00:00Z', 0.497, 0.205, 0.298)] })
    expect(soccerBriefFacts(half, AFTER)[1].text).toBe('Pinnacle moved the draw from 20.0% to 20.5% before kick-off')
  })

  it('names the draw when it moved most', () => {
    const drawMove = match({ ...FINAL, priceHistory: [step('2026-12-04T15:00:00Z', 0.45, 0.22, 0.33), step('2026-12-06T13:00:00Z', 0.45, 0.28, 0.27)] })
    expect(soccerBriefFacts(drawMove, AFTER)[1].text).toBe('Pinnacle moved the draw from 22.0% to 28.0% before kick-off')
  })

  it('skips a move under half a point, a single price, and any history while prices are hidden', () => {
    const flat = match({ priceHistory: [step('2026-12-04T15:00:00Z', 0.49, 0.26, 0.25), step('2026-12-06T13:00:00Z', 0.494, 0.258, 0.248)] })
    expect(soccerBriefFacts(flat, AFTER)).toHaveLength(1)
    expect(soccerBriefFacts(match({ priceHistory: [match().priceHistory[0]] }), AFTER)).toHaveLength(1)
    expect(soccerBriefFacts(match({ pricesShown: false, market: null }), AFTER)).toHaveLength(1)
  })

  it('ignores a price step stored at or after kick-off', () => {
    const late = match({ priceHistory: [step('2026-12-04T15:00:00Z', 0.452, 0.271, 0.277), step(KICKOFF, 0.6, 0.2, 0.2)] })
    expect(soccerBriefFacts(late, AFTER)).toHaveLength(1)
  })

  it('skips records before either team has played', () => {
    const opening = match({ ...FINAL, homeRecord: { wins: 0, draws: 0, losses: 0 }, awayRecord: { wins: 0, draws: 0, losses: 0 } })
    expect(soccerBriefFacts(opening, AFTER).map(fact => fact.text)).toEqual(['Pinnacle moved Arsenal from 45.2% to 49.3% before kick-off'])
  })
})

describe('soccerBriefCaveat', () => {
  it('says a market estimate is not a Lineform prediction', () => {
    expect(soccerBriefCaveat(match(), 'market')).toBe(
      "Lineform has no soccer match model. This is Pinnacle's 90-minute price with the margin removed, not a Lineform prediction.",
    )
  })

  it('explains hidden prices before anything else', () => {
    const hidden = 'The public demo hides soccer prices, so no market estimate is shown.'
    expect(soccerBriefCaveat(match(HIDDEN), 'none')).toBe(hidden)
    expect(soccerBriefCaveat(match({ ...HIDDEN, status: 'final', homeScore: 1, awayScore: 0 }), 'none')).toBe(hidden)
  })

  it('separates a finished match from an upcoming one when no price was stored', () => {
    expect(soccerBriefCaveat(match({ market: null, status: 'final', homeScore: 1, awayScore: 1 }), 'none')).toContain('pre-kick-off')
    expect(soccerBriefCaveat(match({ market: null }), 'none')).toBe('No price stored for this match yet.')
  })

  it('says when a stored price cannot be shown as pre-kick-off', () => {
    expect(soccerBriefCaveat(match({ startUtc: null }), 'none')).toBe('A price is stored, but without a kick-off time it cannot be confirmed as pre-match.')
  })
})

describe('soccerMatchBrief', () => {
  it('leads with the most likely outcome, lists the other two, and never claims a model', () => {
    const brief = soccerMatchBrief(match(), AFTER)
    expect(brief.forecast).toEqual({
      status: 'market', headline: 'Arsenal 49.3%', detail: 'Draw 26.2% · Chelsea 24.5% · de-vigged Pinnacle 90-minute price, not a model prediction',
    })
    expect(brief.matchup).toEqual({ sides: ['Arsenal', 'Chelsea'], joiner: 'v', context: 'Premier League', result: null })
    expect(brief.sources).toEqual(['Pinnacle via pinnodds', 'Stored league results'])
    expect(brief.oddsBooks).toEqual(['Pinnacle'])
    expect(brief.updated).toEqual({ label: 'Price fetched', value: 'Dec 6, 2026, 7:00 AM CT' })
    expect(brief.trackRecord).toBeNull()
  })

  it('can lead with the draw', () => {
    const drawish = match({ market: { ...match().market!, homeProbability: 0.3, drawProbability: 0.4, awayProbability: 0.3 } })
    expect(soccerMatchBrief(drawish, AFTER).forecast.headline).toBe('Draw 40.0%')
  })

  it('shows no number and no book while prices are hidden, but keeps the records', () => {
    const brief = soccerMatchBrief(match(HIDDEN), AFTER)
    expect(brief.forecast).toEqual({ status: 'none', headline: null, detail: null })
    expect(brief.oddsBooks).toEqual([])
    expect(brief.sources).toEqual(['Stored league results'])
    expect(brief.updated).toBeNull()
    expect(brief.facts).toHaveLength(1)
  })

  it('shows the full-time score, including a draw', () => {
    expect(soccerMatchBrief(match({ status: 'final', homeScore: 2, awayScore: 1 }), AFTER).matchup.result).toBe('Full time Arsenal 2, Chelsea 1 · Arsenal won')
    expect(soccerMatchBrief(match({ status: 'final', homeScore: 1, awayScore: 1 }), AFTER).matchup.result).toBe('Full time Arsenal 1, Chelsea 1 · Draw')
    expect(soccerMatchBrief(match({ status: 'postponed' }), AFTER).matchup.result).toBeNull()
  })
})
