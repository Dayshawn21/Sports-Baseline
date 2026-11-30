import { useWatchlist } from '~/hooks/useWatchlist'
import { WATCHLIST_CAP, entryKey, type WatchDraft } from '~/utils/watchlist'
import './watchlist.css'

function lineName(line: WatchDraft): string {
  const payout = line.payout === 'standard' ? '' : ` ${line.payout}`
  return `${line.playerName} ${line.marketLabel} ${line.line}${payout}`
}

/** Saves or removes one exact line. Hidden when this browser cannot save; off with a reason at the cap. */
export function WatchButton({ line, size = 'row' }: { line: WatchDraft, size?: 'row' | 'chip' }) {
  const { available, keys, entries, add, remove } = useWatchlist()
  if (!available) return null
  const key = entryKey(line)
  const saved = keys.has(key)
  const full = !saved && entries.length >= WATCHLIST_CAP
  const name = lineName(line)
  const label = saved ? `Remove ${name} from watchlist`
    : full ? `Watchlist full: ${WATCHLIST_CAP} lines saved. Remove one to add ${name}`
      : `Add ${name} to watchlist`
  return <button type="button" className={`watch-button is-${size}${saved ? ' is-saved' : ''}`}
    aria-pressed={saved} aria-label={label} title={label} disabled={full}
    onClick={event => {
      event.stopPropagation()
      if (saved) remove(key)
      else add(line)
    }}>
    {saved
      ? <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5" /></svg>
      : <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>}
  </button>
}
