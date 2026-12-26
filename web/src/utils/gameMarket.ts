import { visibleMarket } from '~/utils/propFilters'

export const ALL_MARKETS = 'all'

export interface MarketCount {
  market: string
  count: number
}

interface ViewInput {
  /** The URL's `market`. */
  asked: string | null
  /** Markets in page order, counted after the filters. */
  markets: readonly MarketCount[]
  playerFiltered: boolean
  /** Lines are still loading, so a missing market may yet arrive. */
  pending: boolean
}

/**
 * The market a game page shows: the one asked for, else the first with rows. Chosen players open on
 * every market, since a few players across all of them is short. Null while the answer may still load.
 */
export function gameMarketView({ asked, markets, playerFiltered, pending }: ViewInput): string | null {
  if (asked === ALL_MARKETS || (asked === null && playerFiltered)) return ALL_MARKETS
  const known = markets.some(item => item.market === asked)
  const settled = asked === null && markets.some(item => item.count > 0)
  if (pending && !known && !settled) return null
  return visibleMarket<string>(known && asked !== null ? asked : ALL_MARKETS, markets, true)
}

/** One list from two sources, a market in both counted once. */
export function mergeMarketCounts(...lists: ReadonlyArray<readonly MarketCount[]>): MarketCount[] {
  const counts = new Map<string, number>()
  for (const { market, count } of lists.flat()) counts.set(market, (counts.get(market) ?? 0) + count)
  return [...counts].map(([market, count]) => ({ market, count }))
}

/** "All" and then each market; empty when there is nothing to choose between. */
export function gameMarketChips(markets: readonly MarketCount[], label: (market: string) => string) {
  if (markets.length < 2) return []
  return [
    { value: ALL_MARKETS, label: 'All', count: markets.reduce((sum, item) => sum + item.count, 0) },
    ...markets.map(({ market, count }) => ({ value: market, label: label(market), count })),
  ]
}

export function marketShown(view: string | null, market: string): boolean {
  return view === ALL_MARKETS || view === market
}

/** A market key from a URL, or null when it could not be one. */
export function marketParam(value: string | null): string | null {
  return value !== null && /^[a-z0-9_]{1,64}$/.test(value) ? value : null
}

/** A game page, open on `market` when there is one. */
export function gamePath(sport: 'nfl' | 'nba' | 'nhl', gameId: number, market: string | null): string {
  const key = marketParam(market)
  return `/${sport}/game/${gameId}${key === null ? '' : `?market=${key}`}`
}
