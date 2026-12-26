import { Popconfirm } from 'antd'
import { Link } from 'react-router-dom'
import { useNow } from '~/hooks/useNow'
import { useWatchlist } from '~/hooks/useWatchlist'
import { dayClockLocal } from '~/utils/slatePeriod'
import { currentLines, entryKey, lineStatus, startStatus, type BoardLines, type WatchEntry, type WatchSport } from '~/utils/watchlist'
import './watchlist.css'

export const SPORT_LABELS: Record<WatchSport, string> = { tennis: 'Tennis', nfl: 'NFL', nba: 'NBA', nhl: 'NHL' }
export const TRACKING_NOTE = 'Saved in this browser only. Bets are placed elsewhere; this list is for tracking.'

function entryTitle(entry: WatchEntry): string {
  const payout = entry.payout === 'standard' ? '' : ` ${entry.payout}`
  return `${entry.marketLabel} ${entry.line}${payout}`
}

/** Started wins over a line comparison: once a game is under way, the pregame line is history. */
function statusText(entry: WatchEntry, board: BoardLines | undefined, now: number): string | null {
  return startStatus(entry, now) ?? lineStatus(entry, currentLines(entry, board))?.text ?? null
}

function WatchlistItem({ entry, board, now, onRemove }: { entry: WatchEntry, board?: BoardLines, now: number, onRemove: () => void }) {
  const status = statusText(entry, board, now)
  const meta = [entry.matchup, entry.startMs === null ? null : dayClockLocal(entry.startMs)].filter(Boolean).join(' · ')
  return <li className="watchlist-item">
    <span className="watchlist-item__title">
      {entry.path ? <Link to={entry.path}>{entry.playerName}</Link> : entry.playerName}
      <span className="watchlist-item__line">{entryTitle(entry)}</span>
    </span>
    <span className="watchlist-item__meta">
      {meta}{status && <>{meta ? ' · ' : ''}<span className="watchlist-item__status">{status}</span></>}
    </span>
    <button type="button" className="watchlist-item__remove" aria-label={`Remove ${entry.playerName} ${entryTitle(entry)} from watchlist`}
      title="Remove" onClick={onRemove}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
    </button>
  </li>
}

export function WatchlistItems({ entries, board }: { entries: WatchEntry[], board?: BoardLines }) {
  const { remove } = useWatchlist()
  const now = useNow()
  return <ul className="watchlist-list">
    {entries.map(entry => <WatchlistItem key={entryKey(entry)} entry={entry} board={board} now={now} onRemove={() => remove(entryKey(entry))} />)}
  </ul>
}

export function ClearAll() {
  const { entries, clear } = useWatchlist()
  if (entries.length === 0) return null
  return <Popconfirm title="Clear all saved props?" description="This removes every line saved in this browser."
    okText="Clear all" cancelText="Keep" onConfirm={clear}>
    <button type="button">Clear all</button>
  </Popconfirm>
}

export function emptyText(available: boolean): string {
  return available ? 'No props saved yet. Tap + beside a line on any Props page to follow it here. Saved in this browser only.' : 'Saving is off in this browser.'
}

/** A props board's own card: that sport's saved lines, compared with the lines the board posts now. */
export function WatchlistPanel({ sport, board }: { sport: WatchSport, board?: BoardLines }) {
  const { entries, available } = useWatchlist()
  const own = entries.filter(entry => entry.sport === sport)
  const count = own.length === 1 ? '1 prop' : `${own.length} props`
  return <section className="watchlist-panel" aria-labelledby={`watchlist-${sport}-title`}>
    <div className="watchlist-panel__head">
      <h2 id={`watchlist-${sport}-title`}>Watchlist</h2>
      {own.length > 0 && <span className="watchlist-panel__count">{count}</span>}
    </div>
    {own.length > 0 ? <WatchlistItems entries={own} board={board} />
      : entries.length > 0
        ? <p className="watchlist-panel__empty">Nothing saved for {SPORT_LABELS[sport]}. <Link to="/watchlist">See all saved props</Link></p>
        : <p className="watchlist-panel__empty">{emptyText(available)}</p>}
    {own.length > 0 && <p className="watchlist-panel__note">{TRACKING_NOTE} <Link to="/watchlist">See all</Link></p>}
  </section>
}

