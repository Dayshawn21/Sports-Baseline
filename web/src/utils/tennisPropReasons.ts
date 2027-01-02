import type { NflHistorySample } from '~/types/nfl'
import type { PropEvidence, PropLine, PropReason, PropReasonRecentValue } from '~/types/tennis'
import { fmtLocalStart, localDayKey } from '~/utils/format'
import { countPart } from '~/utils/slatePeriod'
import { tennisFormSample } from '~/utils/tennisPlayerProps'
import { lineNumber, sourceLabel } from '~/utils/tennisPropBoard'
import type { RecentStatBar } from '~/utils/tennisPropCards'

/**
 * Whether a board row can open the projection details panel: a stored
 * PrizePicks line with a number. Rows the browser builds (moneyline, win a set)
 * carry negative ids and another source, and DraftKings is a later item.
 */
export function hasReasons(row: Pick<PropLine, 'id' | 'source' | 'line'>): boolean {
  return row.source === 'prizepicks' && row.id > 0 && lineNumber(row) != null
}

/** The response's oldest-first values as the sample the shared form chart draws. */
export function reasonsChartSample(recent: PropReasonRecentValue[], line: number): NflHistorySample {
  const bars: RecentStatBar[] = recent.map(item => ({
    matchDate: item.matchDate,
    opponentName: item.opponentName,
    value: item.value,
    vsLine: item.value > line ? 'above' : item.value < line ? 'below' : 'push',
  }))
  return tennisFormSample(bars)
}

/** What the drawer needs from the row it opened under. */
export type EvidenceRow = Pick<PropLine, 'statAvg' | 'projectionStatus' | 'startTime'>

export interface EvidenceView {
  source: string
  seen: string
  projection: string | null
  /** Why there is no projection, or null when there is one. */
  problem: string | null
  sample: string
  sampleCourt: string | null
  length: string | null
  lengthSource: string | null
  calculated: string
  /** The match has started or the line is from an earlier day, so these may not be its pre-match numbers. */
  past: boolean
  change: string | null
}

const PROBLEMS: Record<string, string> = {
  missing_player: 'Player not linked',
  missing_match: 'Match not linked',
  missing_stats: 'No rolling stats',
  unsupported_stat: 'This market has no projection',
}

const LENGTH_SOURCES = { book: 'From a book total', model: 'Model estimate' }

function shown(value: number | null | undefined): string | null {
  return value == null ? null : value.toFixed(1)
}

/** The board loads separately and can be older, so a visible difference is named rather than left to confuse. */
function changeText(evidence: PropEvidence, row: EvidenceRow): string | null {
  const then = row.projectionStatus === 'ok' ? shown(row.statAvg) : null
  const now = shown(evidence.projection)
  if (then === now) return null
  return `Updated since this board loaded: ${then ?? 'no projection'} then, ${now ?? 'no projection'} now.`
}

function lengthText(evidence: PropEvidence): Pick<EvidenceView, 'length' | 'lengthSource'> {
  if (evidence.projection === null) return { length: null, lengthSource: null }
  if (evidence.lengthSource === null || evidence.matchLength === null) return { length: 'Not used', lengthSource: 'This stat ignores it' }
  return { length: `${evidence.matchLength.toFixed(1)} games`, lengthSource: LENGTH_SOURCES[evidence.lengthSource] }
}

/** The projection summary's text. "Now" is when the API did the calculation, so a cached answer never ages silently. */
export function evidenceView(evidence: PropEvidence, row: EvidenceRow): EvidenceView {
  const now = Date.parse(evidence.calculatedAt)
  const start = row.startTime ? Date.parse(row.startTime) : Number.NaN
  const court = evidence.statsSurface ? `${evidence.statsSurface} courts` : 'All courts'
  return {
    source: sourceLabel(evidence.source),
    seen: `Last seen ${fmtLocalStart(evidence.lineSeenAt, now)}`,
    projection: shown(evidence.projection),
    problem: evidence.projection === null ? PROBLEMS[evidence.status] ?? 'No projection available' : null,
    sample: evidence.matches === null ? 'None stored' : countPart(evidence.matches, 'match', 'matches'),
    sampleCourt: evidence.matches === null ? null : `${court}, last 52 weeks`,
    ...lengthText(evidence),
    calculated: `Calculated ${fmtLocalStart(evidence.calculatedAt, now)} using the latest available data.`,
    past: start <= now || localDayKey(Date.parse(evidence.lineSeenAt)) < localDayKey(now),
    change: changeText(evidence, row),
  }
}

/** The over or under list without the projection, which the summary already shows when there is one. */
export function backgroundReasons(items: PropReason[], evidence: PropEvidence | undefined): PropReason[] {
  return evidence ? items.filter(item => item.key !== 'projection') : items
}
