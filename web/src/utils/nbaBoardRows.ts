import type { NbaLineOnlyRecent } from '~/types/nba'
import type { NbaLineOnlyRow } from '~/utils/nbaLineOnly'
import { signedGap, type NbaPropCard } from '~/utils/nbaProps'
import { fmtPct } from '~/utils/odds'
import { DASH, dash, lastFive, splitStandardLine, type AltLineType, type LastFive } from '~/utils/propRows'

export interface PropAltValue {
  line: string
  type: AltLineType
  detail: string | null
}

/** What an NBA board row prints. Gap and P(over) belong to the standard line only. */
export interface NbaRowValues {
  standardLine: string | null
  model: string
  gap: string
  pOver: string
  alts: PropAltValue[]
  lastFive: LastFive
}

function recentValues(recent: readonly NbaLineOnlyRecent[]): number[] {
  return recent.flatMap(game => game.value === null ? [] : [game.value])
}

/**
 * A modelled card. The card's own `main` falls back to the lowest rung when no standard line is up,
 * so this reads the standard rung directly: a goblin's gap or P(over) never stands in for it.
 */
export function nbaModelledValues(card: NbaPropCard): NbaRowValues {
  const { standard, alts } = splitStandardLine(card.rungs)
  const projected = card.projectionRow !== null
  return {
    standardLine: standard ? String(standard.line) : null,
    model: dash(card.projectionRow?.projection),
    gap: projected && standard?.gap != null ? signedGap(standard.gap) : DASH,
    pOver: projected && standard?.pOver != null ? fmtPct(standard.pOver, 0) : DASH,
    alts: alts.map(rung => ({ line: String(rung.line), type: rung.oddsType, detail: rung.pOver == null ? null : fmtPct(rung.pOver, 0) })),
    lastFive: lastFive(recentValues(card.recent), standard?.line ?? null),
  }
}

/** A line-only row: lines and recent games, no model. */
export function nbaLineOnlyValues(row: NbaLineOnlyRow): NbaRowValues {
  const { standard, alts } = splitStandardLine(row.rungs)
  return {
    standardLine: standard ? String(standard.line) : null,
    model: DASH,
    gap: DASH,
    pOver: DASH,
    alts: alts.map(rung => ({ line: String(rung.line), type: rung.oddsType, detail: null })),
    lastFive: lastFive(recentValues(row.recent), standard?.line ?? null),
  }
}
