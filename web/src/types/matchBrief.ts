/** "model" only when a non-market input moved the number; a price passed through is "market". */
export type ForecastStatus = 'model' | 'market' | 'none'

/** Sport-agnostic content for the brief at the top of a match or game page. */
export interface MatchBriefContent {
  matchup: {
    sides: [string, string]
    /** Word between the sides: "vs" by default, "@" for away-at-home games. */
    joiner?: string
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
  facts: BriefFact[]
  caveat: string
  /** Where the headline number and the facts come from. */
  sources: string[]
  /** Books that posted any odds for the match; not a claim that they priced the headline. */
  oddsBooks: string[]
  /** When the headline number was made; research facts carry their own dates. */
  updated: { label: string; value: string } | null
  /** Null for a sport with no model to track. */
  trackRecord: { path: string; label: string } | null
}

export interface BriefFact {
  text: string
  /** The date of the snapshot behind the fact, already formatted; null when the fact is a fixed record. */
  asOf: string | null
}
