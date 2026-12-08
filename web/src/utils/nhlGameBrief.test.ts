import { describe, expect, it } from 'vitest'
import type { NhlGameDetail } from '~/types/nhl'
import type { NhlGoalieSide, NhlInjury } from '~/types/nhlContext'
import { nhlBriefCaveat, nhlBriefFacts, nhlForecastStatus, nhlGameBrief } from '~/utils/nhlGameBrief'

const PUCK_DROP = '2026-12-06T20:00:00Z'
const REPORT = '2026-12-06T19:20:00Z'
const NOW = new Date('2026-12-06T19:30:00Z')

let nextAthlete = 0
function injury(team: string, status: string): NhlInjury {
  nextAthlete += 1
  return {
    espnAthleteId: String(nextAthlete), playerId: nextAthlete, playerName: `P${nextAthlete}`, team, status, detail: null,
    sourceUpdatedAt: null, returnDate: null, linkReason: 'matched', teamMismatch: false,
  }
}

function goalie(team: string, playerName: string | null, status: NhlGoalieSide['status']): NhlGoalieSide {
  return { team, espnAthleteId: null, playerId: playerName ? 1 : null, playerName, status, rawStatus: null, linkReason: null }
}

function game(overrides: Partial<NhlGameDetail> = {}): NhlGameDetail {
  return {
    gameId: 57339, season: 2026, week: 9, gameType: 'REG', gameDate: '2026-12-06', startUtc: PUCK_DROP, status: 'scheduled',
    awayTeam: 'SJS', homeTeam: 'PIT', awayTeamName: 'San Jose Sharks', homeTeamName: 'Pittsburgh Penguins',
    awayScore: null, homeScore: null, endPeriod: null,
    awayRecord: { wins: 13, losses: 17, otLosses: 2 }, homeRecord: { wins: 15, losses: 10, otLosses: 5 },
    propLineCount: 0,
    moneyline: { book: 'draftkings', homeOdds: -160, awayOdds: 135, homeWinProbability: 0.596, fetchedAt: '2026-12-06T18:13:00Z' },
    spread: null,
    total: { book: 'fanduel', line: 6.5, overOdds: -110, underOdds: -110, fetchedAt: '2026-12-06T18:13:00Z' },
    lineMovement: [],
    context: {
      injuries: { source: 'ESPN', fetchedAt: REPORT, sourceTimestamp: null, freshness: 'fresh', away: [], home: [] },
      goalies: {
        source: 'ESPN', fetchedAt: REPORT, sourceTimestamp: null, freshness: 'fresh',
        away: goalie('SJS', 'Yaroslav Askarov', 'confirmed'), home: goalie('PIT', 'Sergei Murashov', 'expected'),
      },
    },
    lineHistory: [],
    ...overrides,
  }
}

const NO_GOALIES = (base: NhlGameDetail) => ({
  ...base.context, goalies: { ...base.context.goalies, away: goalie('SJS', null, 'not_reported'), home: goalie('PIT', null, 'not_reported') },
})

describe('nhlForecastStatus', () => {
  it('is a market estimate for a moneyline stored before puck drop', () => {
    expect(nhlForecastStatus(game())).toBe('market')
  })

  it('is none without a moneyline, a known puck drop, or a price stored before it', () => {
    expect(nhlForecastStatus(game({ moneyline: null }))).toBe('none')
    expect(nhlForecastStatus(game({ startUtc: null }))).toBe('none')
    expect(nhlForecastStatus(game({ moneyline: { ...game().moneyline!, fetchedAt: PUCK_DROP } }))).toBe('none')
  })
})

describe('nhlBriefFacts', () => {
  it('leads with the starting goalies from a fresh report, then pre-game records', () => {
    expect(nhlBriefFacts(game(), NOW)).toEqual([
      { text: 'Starting goalies: SJS Yaroslav Askarov (confirmed), PIT Sergei Murashov (expected)', asOf: 'ESPN report Dec 6, 2026, 1:20 PM CT' },
      { text: 'Records before Dec 6, 2026 (W-L-OT): SJS 13-17-2, PIT 15-10-5', asOf: null },
    ])
  })

  it('names a side with no reported goalie, and skips the fact when neither side has one', () => {
    const oneSide = game({ context: { ...game().context, goalies: { ...game().context.goalies, home: goalie('PIT', null, 'not_reported') } } })
    expect(nhlBriefFacts(oneSide, NOW)[0].text).toBe('Starting goalies: SJS Yaroslav Askarov (confirmed), PIT not reported')
    expect(nhlBriefFacts(game({ context: NO_GOALIES(game()) }), NOW)[0].text).toMatch(/^Records/)
  })

  it('skips goalies from a report that is stale or stored after puck drop', () => {
    const stale = game({ context: { ...game().context, goalies: { ...game().context.goalies, fetchedAt: '2026-12-06T12:00:00Z' } } })
    expect(nhlBriefFacts(stale, NOW)[0].text).toMatch(/^Records/)
    const late = game({ context: { ...game().context, goalies: { ...game().context.goalies, fetchedAt: '2026-12-06T20:05:00Z' } } })
    expect(nhlBriefFacts(late, new Date('2026-12-06T23:00:00Z'))[0].text).toMatch(/^Records/)
  })

  it('reads league-wide injuries as out (including IR) and day-to-day, and a team with none as none listed', () => {
    const base = game({ awayRecord: { wins: 0, losses: 0, otLosses: 0 }, homeRecord: { wins: 0, losses: 0, otLosses: 0 } })
    const listed = game({
      ...base,
      context: {
        ...NO_GOALIES(base),
        injuries: {
          ...base.context.injuries,
          away: [injury('SJS', 'Injured Reserve'), injury('SJS', 'Out'), injury('SJS', 'Day-To-Day')],
          home: [],
        },
      },
    })
    expect(nhlBriefFacts(listed, NOW)).toEqual([
      { text: 'ESPN injury list: SJS 2 out, 1 day-to-day; PIT none listed', asOf: 'ESPN report Dec 6, 2026, 1:20 PM CT' },
    ])
  })

  it('counts a suspension as out, and still counts a status it does not know', () => {
    const base = game({ awayRecord: { wins: 0, losses: 0, otLosses: 0 }, homeRecord: { wins: 0, losses: 0, otLosses: 0 } })
    const listed = game({
      ...base,
      context: {
        ...NO_GOALIES(base),
        injuries: { ...base.context.injuries, away: [injury('SJS', 'Suspension')], home: [injury('PIT', 'Questionable'), injury('PIT', 'Out')] },
      },
    })
    expect(nhlBriefFacts(listed, NOW).map(fact => fact.text)).toEqual(['ESPN injury list: SJS 1 out; PIT 1 out, 1 other listed'])
  })

  it('skips records before either team has played', () => {
    const opening = game({ awayRecord: { wins: 0, losses: 0, otLosses: 0 }, homeRecord: { wins: 0, losses: 0, otLosses: 0 } })
    expect(nhlBriefFacts(opening, NOW).map(fact => fact.text)).toEqual([
      'Starting goalies: SJS Yaroslav Askarov (confirmed), PIT Sergei Murashov (expected)',
      'ESPN injury list: SJS none listed; PIT none listed',
    ])
  })
})

describe('nhlBriefCaveat', () => {
  it('says a market estimate is not a Lineform prediction', () => {
    expect(nhlBriefCaveat(game(), 'market')).toContain('not a Lineform prediction')
  })

  it('separates a final game from an upcoming one when there is no forecast', () => {
    expect(nhlBriefCaveat(game({ status: 'completed', awayScore: 2, homeScore: 3 }), 'none')).toContain('pre-puck-drop')
    expect(nhlBriefCaveat(game({ moneyline: null }), 'none')).toBe('No moneyline stored for this game yet.')
  })

  it('never denies a stored moneyline whose pre-game timing cannot be verified', () => {
    expect(nhlBriefCaveat(game({ startUtc: null }), 'none')).toBe('A moneyline is stored, but its pre-game timing could not be verified.')
  })
})

describe('nhlGameBrief', () => {
  it('shows the market favorite as a market estimate, never as the model', () => {
    const brief = nhlGameBrief(game(), NOW)
    expect(brief.forecast).toEqual({
      status: 'market', headline: 'PIT 59.6%', detail: 'De-vigged DraftKings moneyline, includes OT and shootout, not a model prediction',
    })
    expect(brief.sources).toEqual(['DraftKings moneyline', 'ESPN goalie report', 'Stored NHL results'])
    expect(brief.oddsBooks).toEqual(['DraftKings', 'FanDuel'])
    expect(brief.updated).toEqual({ label: 'Price fetched', value: 'Dec 6, 2026, 12:13 PM CT' })
    expect(brief.trackRecord?.path).toBe('/nhl/model')
    expect(brief.matchup).toEqual({
      sides: ['San Jose Sharks', 'Pittsburgh Penguins'], joiner: '@', context: 'Regular season', result: null,
    })
  })

  it('keeps the research when there is no forecast', () => {
    const brief = nhlGameBrief(game({ moneyline: null }), NOW)
    expect(brief.forecast).toEqual({ status: 'none', headline: null, detail: null })
    expect(brief.facts).toHaveLength(2)
    expect(brief.updated).toBeNull()
    expect(brief.caveat).toBe('No moneyline stored for this game yet.')
  })

  it('withholds the estimate without a puck drop, but says the stored price exists', () => {
    const brief = nhlGameBrief(game({ startUtc: null }), NOW)
    expect(brief.forecast).toEqual({ status: 'none', headline: null, detail: null })
    expect(brief.caveat).toBe('A moneyline is stored, but its pre-game timing could not be verified.')
  })

  it('shows the final score with how it ended', () => {
    const later = new Date('2026-12-07T02:00:00Z')
    expect(nhlGameBrief(game({ status: 'completed', awayScore: 2, homeScore: 3, endPeriod: 'OT' }), later).matchup.result)
      .toBe('Final SJS 2, PIT 3 (OT) · Pittsburgh Penguins won')
    expect(nhlGameBrief(game({ status: 'completed', awayScore: 4, homeScore: 1, endPeriod: 'REG' }), later).matchup.result)
      .toBe('Final SJS 4, PIT 1 · San Jose Sharks won')
  })

  it('labels a playoff game while still reading regular-season records', () => {
    const playoff = nhlGameBrief(game({ gameType: 'PST' }), NOW)
    expect(playoff.matchup.context).toBe('Playoffs')
    expect(playoff.facts[1].text).toBe('Regular-season records before Dec 6, 2026 (W-L-OT): SJS 13-17-2, PIT 15-10-5')
  })
})
