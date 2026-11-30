import { VIEW_SHORTCUT } from '~/utils/shellShortcuts'
import type { ShellNav, ShellSectionKey } from '~/utils/sportNav'

/** `page` when the link is the page itself; `true` when the page only sits under it (a game under Games). */
export function navCurrent(item: { path: string, active: boolean }, pathname: string): 'page' | 'true' | undefined {
  if (!item.active) return undefined
  return item.path === pathname ? 'page' : 'true'
}

/** The view shortcuts only work on a sport page, so only there do the sections advertise them. */
export function sectionShortcut(key: ShellSectionKey, nav: ShellNav): string | undefined {
  if (key === 'today' || key === 'watchlist' || nav.views.length === 0) return undefined
  return VIEW_SHORTCUT[key]
}
