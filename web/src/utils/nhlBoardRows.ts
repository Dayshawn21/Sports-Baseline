import type { PropAltValue } from '~/utils/nbaBoardRows'
import type { NhlPropListRow } from '~/utils/nhlLineOnly'
import { nhlGapLabel, nhlPercentLabel, nhlProjectionNote, nhlProjectionValue } from '~/utils/nhlProjection'
import { DASH, splitStandardLine } from '~/utils/propRows'

/** What an NHL board row prints. Alternates carry their gap, never a P(over): the board shows one for the standard line only. */
export interface NhlRowValues {
  standardLine: string | null
  model: string
  modelNote: string | null
  gap: string
  pOver: string
  alts: PropAltValue[]
}

function shown(text: string): string {
  return text === '-' || text === '--' ? DASH : text
}

export function nhlRowValues(row: NhlPropListRow): NhlRowValues {
  const { alts } = splitStandardLine(row.rungs)
  return {
    standardLine: row.standard,
    model: shown(nhlProjectionValue(row.projection)),
    modelNote: nhlProjectionNote(row.projection),
    gap: row.standard === null ? DASH : shown(nhlGapLabel(row.standardGap)),
    pOver: row.standard === null ? DASH : shown(nhlPercentLabel(row.standardPOver)),
    alts: alts.map(rung => ({ line: rung.label, type: rung.oddsType, detail: rung.gap === null ? null : `gap ${nhlGapLabel(rung.gap)}` })),
  }
}
