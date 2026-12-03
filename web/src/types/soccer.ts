/** Stored Pinnacle three-way prices from pinnodds; probabilities have the margin removed and sum to 1. */
export interface SoccerThreeWay {
  homeOdds: number
  drawOdds: number
  awayOdds: number
  homeProbability: number
  drawProbability: number
  awayProbability: number
}

export interface SoccerMarket extends SoccerThreeWay {
  book: 'pinnacle'
  fetchedAt: string
}

export interface SoccerPriceStep extends SoccerThreeWay {
  fetchedAt: string
}

/** W-D-L in the match's own competition and season, going into its date. */
export interface SoccerRecord {
  wins: number
  draws: number
  losses: number
}

export interface SoccerSlateGame {
  gameId: number
  /** ESPN league slug: eng.1, esp.1, ger.1, ita.1, fra.1, usa.1 (MLS). */
  competition: string
  season: number
  week: number | null
  gameDate: string
  startUtc: string | null
  /** scheduled, final, postponed, canceled or abandoned. */
  status: string
  /** ESPN team id; never shown, the name is. */
  homeTeam: string
  homeTeamName: string
  awayTeam: string
  awayTeamName: string
  /** The 90-minute score. */
  homeScore: number | null
  awayScore: number | null
  homeRecord: SoccerRecord
  awayRecord: SoccerRecord
  market: SoccerMarket | null
}

export interface SoccerSlateResponse {
  date: string
  previousDate: string | null
  nextDate: string | null
  /** False on the public demo until pinnodds agrees to its prices being shown. */
  pricesShown: boolean
  games: SoccerSlateGame[]
}

export interface SoccerMatchDetail extends SoccerSlateGame {
  pricesShown: boolean
  priceHistory: SoccerPriceStep[]
}
