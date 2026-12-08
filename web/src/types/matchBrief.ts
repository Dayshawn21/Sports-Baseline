/** "model" only when a non-market input moved the number; a price passed through is "market". */
export type ForecastStatus = 'model' | 'market' | 'none'

/** Sport-agnostic content for the brief at the top of a match or game page. */
export interface MatchBriefContent {
  matchup: {
    sides: [string, string]
    context: string
    /** Final result line for a completed match, else null. */
    result: string | null
  }
  forecast: {
    status: ForecastStatus
    /** e.g. "Shelton 54.0%"; null when there is no forecast. */
    headline: string | null
    detail: string | null
  }
  /** At most two, each backed by stored data. */
  facts: string[]
  caveat: string
  sources: string[]
  /** Already formatted for display; null when no timestamp is stored. */
  updatedAt: string | null
  trackRecord: { path: string; label: string }
}
