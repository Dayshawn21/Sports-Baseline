import type { ReactNode } from 'react'
import type { PlayerTagTone } from '~/utils/playerPage'
import './player-tag.css'

/** An availability or roster tag. Injury tones are amber, the one color reserved for injury status; it is context, not a signal. */
export function PlayerTag({ tone = 'default', className, children }: { tone?: PlayerTagTone, className?: string, children: ReactNode }) {
  const classes = ['player-tag', tone === 'default' ? null : `is-${tone}`, className].filter(Boolean).join(' ')
  return <span className={classes}>{children}</span>
}
