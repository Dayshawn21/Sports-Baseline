/** Display rules for the shared prop row (docs/design/lineform.html): display only, never a rank, sort or pick. */

// The design's empty-cell mark (U+2014), asked for by name in the redesign brief.
export const DASH = String.fromCharCode(0x2014)

/** A missing value as the row prints it; the older tables wrote `--`. */
export function dash(text: string | null | undefined): string {
  return text == null || text === '' || text === '--' ? DASH : text
}

export type AltLineType = 'goblin' | 'demon'

/** PrizePicks' plain payout. An untyped line counts as standard, as the ingest and backtests read it. */
export function isStandardLine(oddsType: string | null): boolean {
  return oddsType === null || oddsType === 'standard'
}

function altType(oddsType: string | null): AltLineType | null {
  return oddsType === 'goblin' || oddsType === 'demon' ? oddsType : null
}

export interface StandardSplit<R> {
  /** The posted standard line; null when only goblins or demons are up, which are never promoted to it. */
  standard: R | null
  /** Goblins, then demons, each by line. */
  alts: Array<R & { oddsType: AltLineType }>
}

export function splitStandardLine<R extends { line: number, oddsType: string | null }>(rungs: readonly R[]): StandardSplit<R> {
  const standard = rungs.find(rung => isStandardLine(rung.oddsType)) ?? null
  const alts = rungs
    .filter((rung): rung is R & { oddsType: AltLineType } => altType(rung.oddsType) !== null)
    .sort((a, b) => (a.oddsType === b.oddsType ? 0 : a.oddsType === 'goblin' ? -1 : 1) || a.line - b.line)
  return { standard, alts }
}

export interface LastFiveBar {
  value: number
  heightPct: number
  over: boolean
}

export interface LastFive {
  bars: LastFiveBar[]
  caption: string
}

/** The newest five games, drawn oldest first, against the standard line; `values` arrive newest first. */
export function lastFive(valuesNewestFirst: readonly number[], standardLine: number | null): LastFive {
  const values = valuesNewestFirst.slice(0, 5).reverse()
  if (!values.length) return { bars: [], caption: 'Not enough games' }
  const scale = Math.max(standardLine ?? 0, ...values)
  const bars = values.map(value => ({
    value,
    heightPct: scale > 0 ? Math.round((Math.max(0, value) / scale) * 100) : 0,
    over: standardLine !== null && value > standardLine,
  }))
  if (standardLine === null) return { bars, caption: 'no standard line' }
  return { bars, caption: `${bars.filter(bar => bar.over).length} of ${bars.length} over` }
}
