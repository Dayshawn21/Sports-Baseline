import { describe, expect, it } from 'vitest'
import type { MatchDetail, MatchPrediction } from '~/types/tennis'
import { explainForecast, usageLabel } from '~/utils/tennisForecastExplanation'

const WTA = { market: 1.460511, elo: -0.422608 }
const NEGATIVE = 'ELO has a negative weight in this formula, so a higher ELO estimate lowers the forecast.'

// Match 88494: the market and ELO both favor Joint, and the forecast lands below both.
const joint: MatchPrediction = {
  matchId: 88494, startUtc: null, p1Name: 'Kyoka Okamura', p2Name: 'Maya Joint', tour: 'WTA', tourLabel: 'WTA',
  surface: 'Hard', tournament: 'Osaka', round: 'QF', p1WinProb: 0.309838985565376, p2WinProb: 0.690161014434624,
  p1EloProb: 0.1190432047210872, p1MlProb: 0.4529256264970674, p1MarketProb: 0.24462209668877513,
  ensembleWeights: WTA, qualityFlags: ['ctx_top20_missing'], p1OddsAmerican: 289, p2OddsAmerican: -385,
  h2hP1Wins: 0, h2hP2Wins: 0,
}

function match(prediction: Partial<MatchPrediction> | null = {}, overrides: Partial<MatchDetail> = {}): MatchDetail {
  return {
    matchId: 88494, status: 'completed', startUtc: null, tour: 'WTA', tourLabel: 'WTA', surface: 'Hard',
    indoor: false, tournament: 'Osaka', round: 'QF', bestOf: 3, score: null, winnerSide: null,
    p1: { playerId: 1, name: 'Kyoka Okamura', rank: null, hand: null, country: null, elo: 1500, eloSurface: 1500 },
    p2: { playerId: 2, name: 'Maya Joint', rank: null, hand: null, country: null, elo: 1800, eloSurface: 1800 },
    h2h: { p1Wins: 0, p2Wins: 0, surfaceP1Wins: 0, surfaceP2Wins: 0 }, meetings: [],
    prediction: prediction && { ...joint, ...prediction },
    predictionSource: 'stored', predictionGeneratedAt: '2026-10-17T02:10:42Z', modelVersion: 'ensemble-v3+lgbm-v6',
    mlPick: null,
    ...overrides,
  }
}

function research(eloSource: string): MatchDetail['research'] {
  return { players: [], odds: [], oddsCutoff: '2026-10-17T00:00:00Z', eloSource }
}

const live = (modelVersion: string, eloSource = 'Lineform; computed from match results'): Partial<MatchDetail> => ({
  status: 'scheduled', predictionSource: 'live', predictionGeneratedAt: null, modelVersion, research: research(eloSource),
})

/** Player 1 favored at the market price itself, with ELO left out. */
const followed = (p1EloProb: number | null, qualityFlags: string[]): Partial<MatchPrediction> => ({
  p1WinProb: 0.65, p2WinProb: 0.35, p1MarketProb: 0.65, p1EloProb, ensembleWeights: { market: 1 }, qualityFlags,
})

const unpriced: Partial<MatchPrediction> = {
  p1WinProb: 0.3092406991784654, p2WinProb: 0.6907593008215346, p1EloProb: 0.22815353102826288,
  p1MlProb: 0.3813181819786455, p1MarketProb: null, p1OddsAmerican: null, p2OddsAmerican: null,
  ensembleWeights: { elo: 0.47058823529411764, ml: 0.5294117647058824 }, qualityFlags: ['market_missing'],
}

function explain(prediction: Partial<MatchPrediction> = {}, overrides: Partial<MatchDetail> = {}) {
  const result = explainForecast(match(prediction, overrides))
  if (!result) throw new Error('expected an explanation')
  return result
}

const used = (result: ReturnType<typeof explain>) => Object.fromEntries(result.inputs.map(i => [i.key, i.used]))

describe('a forecast from the market and ELO', () => {
  it('states the net change and the negative ELO weight', () => {
    const result = explain()
    expect(result.side).toBe('p2')
    expect(result.gap).toEqual({ points: -6.5, text: '-6.5 points vs market' })
    expect(result.sentences).toEqual([
      'Market 75.5%. Lineform 69.0%, 6.5 points lower. The WTA formula used the market price and an ELO estimate of 88.1%.',
      NEGATIVE,
    ])
    expect(used(result)).toEqual({ elo: true, ml: false, market: true })
  })

  it('reads the same with the players listed the other way round', () => {
    const swapped = explain({
      p1Name: 'Maya Joint', p2Name: 'Kyoka Okamura', p1WinProb: joint.p2WinProb, p2WinProb: joint.p1WinProb,
      p1EloProb: 1 - joint.p1EloProb!, p1MlProb: 1 - joint.p1MlProb!, p1MarketProb: 1 - joint.p1MarketProb!,
    })
    expect(swapped.side).toBe('p1')
    expect(swapped.sentences).toEqual(explain().sentences)
    expect(swapped.gap).toEqual(explain().gap)
  })

  it('leaves the negative-weight sentence out for a positive weight, whatever the tour', () => {
    const challenger = explain({ ensembleWeights: { market: 1.110494, elo: 0.083259 } }, { tour: 'CHALLENGER' })
    expect(challenger.sentences).toHaveLength(1)
    expect(challenger.sentences[0]).toContain('The Challenger formula used')
    expect(explain({ ensembleWeights: { market: 1.1, elo: 0.1 } }).sentences).toHaveLength(1)
  })

  it('computes the gap from the displayed values', () => {
    const result = explain({ p1WinProb: 0.6004, p2WinProb: 0.3996, p1MarketProb: 0.5897, p1EloProb: 0.6 })
    expect(result.gap).toEqual({ points: 1, text: '+1.0 points vs market' })
    expect(result.sentences[0]).toContain('Market 59.0%. Lineform 60.0%, 1.0 points higher.')
  })

  it('says so when the displayed values match', () => {
    const result = explain({ p1WinProb: 0.6001, p2WinProb: 0.3999, p1MarketProb: 0.6, p1EloProb: 0.6 })
    expect(result.gap).toEqual({ points: 0, text: 'Same as market' })
    expect(result.sentences[0]).toContain('Lineform 60.0%, the same as the market.')
  })
})

describe('a forecast that followed the market', () => {
  const sentence = (elo: number | null, flags: string[], overrides: Partial<MatchDetail> = {}) =>
    explain(followed(elo, flags), overrides).sentences.join(' ')

  it('names a gap of exactly 15 points as the reason', () => {
    expect(sentence(0.5, ['elo_unreliable'])).toBe(
      'Lineform followed the market at 65.0%. ELO was left out because it differed from the market by 15 points or more.')
  })

  it('blames too few matches when the gap is 14.9 points', () => {
    expect(sentence(0.501, ['elo_unreliable'])).toContain('because a player had too few rated matches.')
  })

  it('covers a missing and a fallback rating, checking the missing one first', () => {
    expect(sentence(null, ['elo_missing', 'elo_unreliable'])).toContain('because no usable ELO rating was available for both players.')
    expect(sentence(0.5, ['elo_fallback_used', 'elo_unreliable'])).toContain('because only a fallback ELO rating was available.')
  })

  it('claims no reason it cannot support', () => {
    expect(sentence(0.6, [])).toContain('because it was not used for this forecast.')
    expect(sentence(0.5, ['elo_unreliable'], { modelVersion: 'ensemble-v2+lgbm-v6' })).toContain('because it was not used for this forecast.')
  })

  it('treats a zero ELO weight as not used and reports no gap from the market', () => {
    const result = explain({ ...followed(0.6, []), ensembleWeights: { market: 1, elo: 0 } })
    expect(used(result)).toEqual({ elo: false, ml: false, market: true })
    expect(result.gap?.text).toBe('Same as market')
  })
})

describe('a forecast without a price', () => {
  it('names the inputs and shows no gap', () => {
    const result = explain(unpriced, live('ensemble-v4+logit-v1'))
    expect(result.gap).toBeNull()
    expect(result.sentences).toEqual([
      'No market price was available. This forecast used ELO (77.2%) and the logistic model (61.9%).',
    ])
    expect(result.details.formula).toBe('ELO 47%, logistic model 53%')
  })

  it('ignores a book price that has no market probability', () => {
    expect(explain({ ...unpriced, p1OddsAmerican: 200, p2OddsAmerican: -240 }).gap).toBeNull()
  })

  it('explains an ELO left out of it', () => {
    const result = explain({ ...unpriced, ensembleWeights: { ml: 1 }, qualityFlags: ['elo_unreliable'] })
    expect(result.sentences).toEqual([
      'No market price was available. This forecast used the LightGBM model (61.9%).',
      'ELO was left out because a player had too few rated matches.',
    ])
  })
})

describe('older and incomplete forecasts', () => {
  it.each(['ensemble-v1+lgbm-v5', 'ensemble-v2+lgbm-v6'])('names the inputs of %s without a formula sentence', version => {
    const result = explain({ ensembleWeights: { elo: 0.2, ml: 0.3, market: 0.5 } }, { modelVersion: version })
    expect(result.sentences).toEqual([
      'Market 75.5%. Lineform 69.0%, 6.5 points lower. This forecast used the market price, ELO (88.1%) and the LightGBM model (54.7%).',
    ])
    expect(result.details.formula).toBe('Market 50%, ELO 20%, LightGBM model 30%')
  })

  it('does not guess the inputs when no weights were stored', () => {
    const result = explain({ ensembleWeights: {} })
    expect(result.sentences).toEqual([
      'Market 75.5%. Lineform 69.0%, 6.5 points lower. The inputs used were not recorded.',
    ])
    expect(used(result)).toEqual({ elo: null, ml: null, market: null })
    expect(result.details.formula).toBeNull()
  })

  it('shows no formula when the version is missing', () => {
    const result = explain({}, { modelVersion: null })
    expect(result.sentences).toHaveLength(1)
    expect(result.sentences[0]).toContain('This forecast used the market price and ELO (88.1%).')
    expect(result.details).toMatchObject({ formula: null, modelVersion: null })
  })

  it('returns nothing without a forecast', () => {
    expect(explainForecast(match(null))).toBeNull()
    expect(explainForecast(match({ p1WinProb: null, p2WinProb: null }))).toBeNull()
  })
})

describe('usageLabel', () => {
  it('says whether an input was used', () => {
    expect(['elo', 'ml', 'market'].map(key => usageLabel(explain(), key as 'elo' | 'ml' | 'market'))).toEqual(['Used', 'Not used', 'Used'])
  })

  it('makes no claim when the weights were not stored or there is no forecast', () => {
    expect(usageLabel(explain({ ensembleWeights: {} }), 'elo')).toBeNull()
    expect(usageLabel(null, 'elo')).toBeNull()
  })
})

describe('calculation details', () => {
  it('labels stored coefficients as log odds, not percentages', () => {
    expect(explain().details.formula).toBe('1.461 x market, -0.423 x ELO. These apply to log odds and are not percentages.')
  })

  it('describes a market-only forecast without a coefficient', () => {
    expect(explain(followed(0.5, ['elo_unreliable'])).details.formula).toBe('The market price, unchanged')
  })

  it.each([
    ['ensemble-v3+lgbm-v6', null], ['ensemble-v4+logit-v1', 'Lineform'],
    ['ensemble-v5+lgbm-none', 'TennisMyLife'], ['ensemble-v6+lgbm-none', 'TennisAbstract'],
  ])('takes a stored ELO source from %s', (modelVersion, source) => {
    expect(explain({}, { modelVersion }).details.eloSource).toBe(source)
  })

  it('takes a live ELO source from the response, and none when ELO was not used', () => {
    expect(explain({}, live('ensemble-v5+lgbm-none', 'TennisMyLife; computed daily from match results')).details.eloSource).toBe('TennisMyLife')
    expect(explain(followed(0.5, ['elo_unreliable']), live('ensemble-v4+logit-v1')).details.eloSource).toBeNull()
  })

  it('gives the stored time, and says a live forecast was calculated on load', () => {
    expect(explain().details.time).toMatch(/^Oct 1[67], 2026/)
    expect(explain({}, { predictionGeneratedAt: null }).details.time).toBeNull()
    expect(explain({}, live('ensemble-v4+logit-v1')).details.time).toBe('Calculated when this page loaded')
  })

  it('never changes a stored explanation when the current ratings change', () => {
    const now = match({}, { modelVersion: 'ensemble-v4+logit-v1', research: research('None; no current rating for both players') })
    now.p1.elo = now.p1.eloSurface = 2400
    expect(explainForecast(now)).toEqual(explain({}, { modelVersion: 'ensemble-v4+logit-v1' }))
  })
})

describe('warnings', () => {
  const STALE = 'The odds were more than 6 hours old when this forecast was made.'

  it('reports stale odds on a market-only forecast beside the ELO reason', () => {
    const result = explain(followed(0.5, ['elo_unreliable', 'stale_odds']))
    expect(result.warnings).toEqual([STALE])
    expect(result.sentences.join(' ')).toContain('15 points or more')
  })

  it('reports a high margin', () => {
    expect(explain({ qualityFlags: ['high_overround'] }).warnings).toEqual([
      "The bookmaker's margin was unusually high, so the market estimate is less precise."])
  })

  it('mentions missing model inputs only when the model was used', () => {
    expect(explain({ qualityFlags: ['ml_features_partial'] }).warnings).toEqual([])
    expect(explain({ ...unpriced, qualityFlags: ['ml_features_partial'] }).warnings).toEqual([
      'Some inputs to the statistical model were missing.'])
  })

  it('adds no text for other flags', () => {
    expect(explain({ qualityFlags: ['ctx_top20_missing', 'ctx_last90_missing', 'elo_unreliable', 'new_flag'] }).warnings).toEqual([])
  })
})
