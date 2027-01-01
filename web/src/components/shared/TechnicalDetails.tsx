import type { ReactNode } from 'react'
import './technical-details.css'

/** Model version names, plan IDs and row counts: kept for checking a record, out of the way of reading it. */
export default function TechnicalDetails({ children }: { children: ReactNode }) {
  return <details className="technical-details">
    <summary>Technical details</summary>
    <div className="technical-details__body">{children}</div>
  </details>
}
