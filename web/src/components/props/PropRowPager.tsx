import { useEffect, useRef } from 'react'
import { ALL_ROWS, ROW_STEP, shownRowCount } from '~/utils/rowLimit'
import './prop-rows.css'

interface Props {
  limit: number
  total: number
  onLimit: (limit: number) => void
}

/** "Showing 20 of 79" under a board's main rows. Goes inside `PropRowList`, whose first rows it counts. */
export function PropRowPager({ limit, total, onLimit }: Props) {
  const root = useRef<HTMLDivElement>(null)
  const pending = useRef<{ row: number, total: number } | null>(null)
  // Runs on every render: a long list adds its rows in batches, so the new row may land a few renders later.
  useEffect(() => {
    if (pending.current === null) return
    // A filter changed the list before the row arrived, so that position now means another player.
    if (pending.current.total !== total) {
      pending.current = null
      return
    }
    const row = root.current?.closest('.prop-rows')?.querySelectorAll('.prop-row')[pending.current.row]
    if (!row) return
    pending.current = null
    row.querySelector<HTMLElement>('.prop-row__name a')?.focus({ preventScroll: true })
  })
  if (total <= ROW_STEP) return null
  const shown = shownRowCount(limit, total)
  const left = total - shown
  const show = (next: number) => {
    pending.current = { row: shown, total }
    onLimit(next)
  }
  return <div ref={root} className="prop-rows__pager" role="row"><div role="cell">
    <span role="status">Showing {shown} of {total}</span>
    {left > ROW_STEP && <button type="button" onClick={() => show(shown + ROW_STEP)}>Show {ROW_STEP} more</button>}
    {left > 0 && <button type="button" onClick={() => show(ALL_ROWS)}>Show all {total}</button>}
  </div></div>
}
