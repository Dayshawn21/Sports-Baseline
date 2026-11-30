import type { ReactElement } from 'react'
import type { ShellSectionKey } from '~/utils/sportNav'

const STROKE = { fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round' } as const

function Icon({ children, size = 22 }: { children: ReactElement | ReactElement[], size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false" {...STROKE}>{children}</svg>
}

export const SECTION_ICONS: Record<ShellSectionKey, ReactElement> = {
  today: <Icon><path d="M4 11 12 4l8 7v9H4z" /></Icon>,
  props: <Icon><path d="M5 20V10M12 20V4M19 20v-7" /></Icon>,
  slate: <Icon><rect x="4" y="5" width="16" height="15" rx="3" /><path d="M4 10h16M9 3v4M15 3v4" /></Icon>,
  model: <Icon><path d="M4 20h16" /><path d="M5 15l4-4 4 3 6-7" /></Icon>,
  watchlist: <Icon><path d="M7 4h10v16l-5-4-5 4z" /></Icon>,
}

export const ASK_ICON = <Icon><path d="M5 5h14v10H9l-4 4z" /></Icon>

/** The brand mark: a rising line on a white tile. */
export function BrandMark() {
  return (
    <span className="app-brand__mark" aria-hidden="true">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 18 10 11l4 4 6-9" />
      </svg>
    </span>
  )
}
