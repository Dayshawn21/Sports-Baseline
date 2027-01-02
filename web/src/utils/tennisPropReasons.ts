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
export type EvidenceRow = Pick<PropLine, 'statAvg' | 'projectionStatus'>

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
  /** The match had started or the line is from an earlier day, so these may not be its pre-match numbers. */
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

/** The board and the details load separately and either can be older, so a difference is named without an order. */
function changeText(evidence: PropEvidence, row: EvidenceRow): string | null {
  const board = row.projectionStatus === 'ok' ? shown(row.statAvg) : null
  const details = shown(evidence.projection)
  if (board === details) return null
  return `The board shows ${board ?? 'no projection'} and these details show ${details ?? 'no projection'}, because they loaded at different times.`
}

function lengthText(evidence: PropEvidence): Pick<EvidenceView, 'length' | 'lengthSource'> {
  if (evidence.projection === null) return { length: null, lengthSource: null }
  if (evidence.lengthSource === null || evidence.matchLength === null) return { length: 'Not used', lengthSource: 'This stat ignores it' }
  return { length: `${evidence.matchLength.toFixed(1)} games`, lengthSource: LENGTH_SOURCES[evidence.lengthSource] }
}

/** The projection summary's text. Times are dated against `now`, the reader's clock, so a cached answer shows its day. */
export function evidenceView(evidence: PropEvidence, row: EvidenceRow, now: number): EvidenceView {
  const court = evidence.statsSurface ? `${evidence.statsSurface} courts` : 'All courts'
  return {
    source: sourceLabel(evidence.source),
    seen: `Last seen ${fmtLocalStart(evidence.lineSeenAt, now)}`,
    projection: shown(evidence.projection),
    problem: evidence.projection === null ? PROBLEMS[evidence.status] ?? 'No projection available' : null,
    sample: evidence.matches === null ? 'None stored' : countPart(evidence.matches, 'match', 'matches'),
    sampleCourt: evidence.matches === null ? null : `${court}, last 52 weeks`,
    ...lengthText(evidence),
    calculated: `Calculated ${fmtLocalStart(evidence.calculatedAt, now)} using the latest data available then.`,
    past: evidence.matchStarted || localDayKey(Date.parse(evidence.lineSeenAt)) < localDayKey(Date.parse(evidence.calculatedAt)),
    change: changeText(evidence, row),
  }
}

/** The over or under list without the projection, which the summary already shows when there is one. */
export function backgroundReasons(items: PropReason[], evidence: PropEvidence | undefined): PropReason[] {
  return evidence ? items.filter(item => item.key !== 'projection') : items
}
