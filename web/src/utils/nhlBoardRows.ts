import type { PropAltValue } from '~/utils/nbaBoardRows'
import type { NhlProjection } from '~/types/nhl'
import type { NhlPropListRow } from '~/utils/nhlLineOnly'
import { nhlGapLabel, nhlPercentLabel, nhlProjectionNotes, nhlProjectionValue } from '~/utils/nhlProjection'
import { DASH, splitStandardLine } from '~/utils/propRows'

/** What an NHL board row prints. Alternates carry their gap, never a P(over): the board shows one for the standard line only. */
export interface NhlRowValues {
  standardLine: string | null
  model: string
  modelNotes: string[]
  gap: string
  pOver: string
  alts: PropAltValue[]
}

function shown(text: string): string {
  return text === '-' || text === '--' ? DASH : text
}

/** The notes every shown projection carries, so the board can say them once above the rows. A row with no number keeps its own reason. */
export function sharedModelNotes(projections: readonly NhlProjection[]): string[] {
  const [first, ...rest] = projections.filter(projection => projection.value !== null).map(nhlProjectionNotes)
  return first && rest.length > 0 ? first.filter(note => rest.every(notes => notes.includes(note))) : []
}

export function nhlRowValues(row: NhlPropListRow): NhlRowValues {
  const { alts } = splitStandardLine(row.rungs)
  return {
    standardLine: row.standard,
    model: shown(nhlProjectionValue(row.projection)),
    modelNotes: nhlProjectionNotes(row.projection),
    gap: row.standard === null ? DASH : shown(nhlGapLabel(row.standardGap)),
    pOver: row.standard === null ? DASH : shown(nhlPercentLabel(row.standardPOver)),
    alts: alts.map(rung => ({ line: rung.label, type: rung.oddsType, detail: rung.gap === null ? null : `gap ${nhlGapLabel(rung.gap)}` })),
  }
}
