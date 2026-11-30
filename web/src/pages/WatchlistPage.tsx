import PageHead from '~/components/shared/PageHead'
import { ClearAll, SPORT_LABELS, TRACKING_NOTE, WatchlistItems, emptyText } from '~/components/watchlist/WatchlistPanel'
import { useWatchlist } from '~/hooks/useWatchlist'
import type { WatchSport } from '~/utils/watchlist'
import '~/components/watchlist/watchlist.css'

const SPORT_ORDER: WatchSport[] = ['tennis', 'nfl', 'nba', 'nhl']

/**
 * Every saved line, grouped by sport. This page loads no board, so it claims no line moves;
 * a sport's props board compares its own saved lines with what it posts now.
 */
export default function WatchlistPage() {
  const { entries, available } = useWatchlist()
  const count = entries.length === 1 ? '1 saved prop' : `${entries.length} saved props`
  return <div className="page-shell watchlist-page"><div className="page-container is-wide">
    <PageHead title="Watchlist" meta={entries.length > 0 ? count : undefined} />
    {entries.length === 0
      ? <section className="watchlist-panel watchlist-page__groups"><p className="watchlist-panel__empty is-page">{emptyText(available)}</p></section>
      : <div className="watchlist-page__groups">
        {SPORT_ORDER.map(sport => {
          const own = entries.filter(entry => entry.sport === sport)
          if (own.length === 0) return null
          return <section key={sport} className="watchlist-panel" aria-labelledby={`watchlist-page-${sport}`}>
            <div className="watchlist-panel__head">
              <h2 id={`watchlist-page-${sport}`}>{SPORT_LABELS[sport]}</h2>
              <span className="watchlist-panel__count">{own.length}</span>
            </div>
            <WatchlistItems entries={own} />
          </section>
        })}
        <div className="watchlist-page__actions">
          <p className="watchlist-page__note">{TRACKING_NOTE} Lines drop off 3 days after their start.</p>
          <span className="watchlist-panel__head"><ClearAll /></span>
        </div>
      </div>}
  </div></div>
}
