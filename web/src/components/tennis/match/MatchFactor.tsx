import type { ReactNode } from 'react'

interface Props {
  title: string
  hint: string
  children: ReactNode
}

/** One closed row of supporting detail; the hint says what opening it shows. */
export default function MatchFactor({ title, hint, children }: Props) {
  return <details className="tennis-match-factor">
    <summary><span>{title}</span><small>{hint}</small></summary>
    <div className="tennis-match-factor__body">{children}</div>
  </details>
}
