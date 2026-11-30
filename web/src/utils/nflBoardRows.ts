import type { PropAltValue } from '~/utils/nbaBoardRows'
import type { NflBoardLine } from '~/utils/nflPropBoard'
import { segmentLabel } from '~/utils/nflLabels'
import { splitStandardLine, type AltLineType } from '~/utils/propRows'

type AltSource = Pick<NflBoardLine, 'lineId' | 'playerId' | 'market' | 'segment' | 'oddsType' | 'line'>

/** The same player's full-game goblins and demons in this market. The model does not price them, so they carry no detail. */
function fullGameAlts<L extends AltSource>(row: AltSource, other: readonly L[]): Array<L & { line: number, oddsType: AltLineType }> {
  const candidates = other.filter((line): line is L & { line: number } => line.playerId === row.playerId && line.market === row.market
    && line.segment === 'full_game' && line.line !== null)
  return splitStandardLine(candidates).alts
}

export interface NflAttachedAlts {
  /** The chips under each rateable row, by its line id. */
  byRow: Map<number, PropAltValue[]>
  /** Other lines now shown under a rateable row, so the "Not rateable" list leaves them out. */
  attached: Set<number>
}

/** Attaches each player's goblins and demons to their first rateable (standard, full-game) row. */
export function attachNflAlts(rateable: readonly AltSource[], other: readonly AltSource[]): NflAttachedAlts {
  const byRow = new Map<number, PropAltValue[]>()
  const attached = new Set<number>()
  const seen = new Set<string>()
  for (const row of rateable) {
    const player = `${row.playerId}:${row.market}`
    if (seen.has(player)) continue
    seen.add(player)
    const alts = fullGameAlts(row, other)
    if (!alts.length) continue
    alts.forEach(alt => attached.add(alt.lineId))
    byRow.set(row.lineId, alts.map(alt => ({ line: alt.line.toFixed(1), type: alt.oddsType, detail: null })))
  }
  return { byRow, attached }
}

/** What a row's line is when it is not the standard full-game line: `goblin`, `1st half`, `demon · 1st half`. */
export function nflLineNote(row: Pick<NflBoardLine, 'oddsType' | 'segment'>): string {
  const type = row.oddsType ?? 'standard'
  if (row.segment === 'full_game') return type
  const segment = segmentLabel(row.segment)
  return type === 'standard' ? segment : `${type} · ${segment}`
}

/** A goblin or demon line shown on its own row: never the main line, so it becomes that row's only chip. */
export function nflAltRow(row: Pick<NflBoardLine, 'oddsType' | 'segment' | 'line'>): PropAltValue | null {
  if ((row.oddsType !== 'goblin' && row.oddsType !== 'demon') || row.line === null) return null
  return { line: row.line.toFixed(1), type: row.oddsType, detail: row.segment === 'full_game' ? null : segmentLabel(row.segment) }
}
