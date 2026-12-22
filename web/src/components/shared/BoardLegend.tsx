import type { ReactNode } from 'react'
import './board-legend.css'

/** How to read a board, one tap away; what counts as a pick always shows. */
export default function BoardLegend({ lead = 'Reference only, no picks.', children }: { lead?: string, children: ReactNode }) {
  return <details className="board-legend">
    <summary><b>{lead}</b> <span>How to read this board</span></summary>
    <p>{children}</p>
  </details>
}
