import type { PropAltChip, PropRowModel } from '~/components/props/PropRows'
import { rowDrafts, type WatchBase } from '~/utils/watchlist'

/**
 * Gives a board row its save controls: the standard line on the row, each goblin or demon on its chip.
 * `altSaveable` leaves out chips that are a different market in disguise, such as an NFL first-half line.
 */
export function attachWatch(row: PropRowModel, base: WatchBase, standardLine: string | null,
  altSaveable: (alt: PropAltChip) => boolean = () => true): PropRowModel {
  const alts = row.alts ?? []
  const drafts = rowDrafts(base, standardLine, alts)
  return {
    ...row,
    watch: drafts.standard,
    alts: alts.map((alt, index) => ({ ...alt, watch: altSaveable(alt) ? drafts.alts[index] : null })),
  }
}

export function startMsOf(startUtc: string | null | undefined): number | null {
  const ms = startUtc ? Date.parse(startUtc) : NaN
  return Number.isFinite(ms) ? ms : null
}
