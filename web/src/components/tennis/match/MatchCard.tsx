import { useId, type ReactNode } from 'react'
import '~/pages/nfl-game.css'

interface Props {
  title: string
  caveat?: string
  /** A control that switches what the card shows, in place of a caveat. */
  action?: ReactNode
  className?: string
  children: ReactNode
}

/** The NFL game page's card, so a tennis match reads the same way. */
export default function MatchCard({ title, caveat, action, className, children }: Props) {
  const id = useId()
  return <section className={className ? `nfl-game-card ${className}` : 'nfl-game-card'} aria-labelledby={id}>
    <div className="nfl-game-card__head">
      <h2 id={id} className="nfl-game-label">{title}</h2>
      {caveat && <span className="nfl-game-caveat">{caveat}</span>}
      {action}
    </div>
    <div className="tennis-match-body">{children}</div>
  </section>
}
