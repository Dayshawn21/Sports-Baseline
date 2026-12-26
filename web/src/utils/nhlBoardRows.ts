import { fmtSigned } from '~/utils/format'
import type { PropAltValue } from '~/utils/nbaBoardRows'
import type { NhlProjection } from '~/types/nhl'
import type { NhlPropListRow } from '~/utils/nhlLineOnly'
import type { NhlRowPick } from '~/utils/nhlPropBoard'
import { nhlAlternateLabels, nhlGapLabel, nhlPercentLabel, nhlProjectionNotes, nhlProjectionValue } from '~/utils/nhlProjection'
import { DASH, splitStandardLine } from '~/utils/propRows'

/** An adopted pick's side, and its own model probability and margin over the payout's break-even. */
export interface ValidatedLine {
  side: 'OVER' | 'UNDER'
  detail: string
}

export interface NhlAltValue extends PropAltValue {
  validated?: ValidatedLine
}

/** What an NHL board row prints. Alternates carry their gap; only an adopted one also shows its P(over). */
export interface NhlRowValues {
  standardLine: string | null
  model: string
  modelNotes: string[]
  gap: string
  pOver: string
  alts: NhlAltValue[]
  standardPick: ValidatedLine | null
}

function shown(text: string): string {
  return text === '-' || text === '--' ? DASH : text
}

/** The notes every shown projection carries, so the board can say them once above the rows. A row with no number keeps its own reason. */
export function sharedModelNotes(projections: readonly NhlProjection[]): string[] {
  const [first, ...rest] = projections.filter(projection => projection.value !== null).map(nhlProjectionNotes)
  return first && rest.length > 0 ? first.filter(note => rest.every(notes => notes.includes(note))) : []
}

function validatedLine(pick: NhlRowPick | undefined): ValidatedLine | null {
  if (!pick) return null
  return {
    side: pick.side === 'over' ? 'OVER' : 'UNDER',
    // Non-breaking, so a phone wraps the whole margin and never leaves "pts" on its own line.
    detail: `P(${pick.side}) ${(pick.probability * 100).toFixed(1)}% ·\u00a0${fmtSigned(pick.margin * 100, 1, '\u00a0pts')}`,
  }
}

export function nhlRowValues(row: NhlPropListRow, picks: readonly NhlRowPick[] = []): NhlRowValues {
  const { standard, alts } = splitStandardLine(row.rungs)
  return {
    standardLine: row.standard,
    model: shown(nhlProjectionValue(row.projection)),
    modelNotes: nhlProjectionNotes(row.projection),
    gap: row.standard === null ? DASH : shown(nhlGapLabel(row.standardGap)),
    pOver: row.standard === null ? DASH : shown(nhlPercentLabel(row.standardPOver)),
    alts: alts.map(rung => {
      const validated = validatedLine(picks.find(pick => pick.oddsType === rung.oddsType && pick.line === rung.line))
      return {
        line: rung.label, type: rung.oddsType, detail: rung.gap === null ? null : `gap ${nhlGapLabel(rung.gap)}`,
        ...(validated && { validated }),
      }
    }),
    standardPick: validatedLine(picks.find(pick => pick.oddsType === 'standard' && pick.line === standard?.line)),
  }
}

/** The game page's Other lines cell: a chip for each validated alternate, then the rest as gray labels. */
export function nhlOtherLines(row: NhlPropListRow, picks: readonly NhlRowPick[]): { validated: NhlAltValue[], labels: string[] } {
  return {
    validated: nhlRowValues(row, picks).alts.filter(alt => alt.validated),
    labels: nhlAlternateLabels(row.rungs.filter(rung => !picks.some(pick => pick.oddsType === rung.oddsType && pick.line === rung.line))),
  }
}
