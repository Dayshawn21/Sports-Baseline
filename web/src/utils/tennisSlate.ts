import type { BestPick, PropLine } from '~/types/tennis'
import type { UnifiedSort, UnifiedTennisMatch } from '~/utils/unifiedTennis'
import { anglePicks, bestBetPicks, unifiedMatchToPrediction } from '~/utils/unifiedTennis'
import { getDisplayFlags } from '~/components/tennis/qualityFlags'
import { fmtSigned, fmtLocalStart, fmtTournament } from '~/utils/format'
import { fmtAmerican } from '~/utils/odds'
import { propMatchPath } from '~/utils/tennisMatchView'
import { countPart, dayClockLocal } from '~/utils/slatePeriod'

type Pair = [number, number]

export function matchAnalysisPath(match: UnifiedTennisMatch): string | null {
  return match.matchId == null ? null : `/tennis/match/${match.matchId}`
}

export interface SlateRow {
  key: string
  match: UnifiedTennisMatch
  startUtc: string | null
  tournament: string | null
  tour: string | null
  /** WTA 125 draws arrive as tour CHALLENGER; this carries the real label. */
  tourLabel: string | null
  /** Prop-only rows may know a single player. */
  players: [string, string | null]
  elo: Pair | null
  ml: Pair | null
  market: Pair | null
  model: Pair | null
  odds: [number | null, number | null]
  primaryPick: BestPick | null
  primaryIsBestBet: boolean
  /** First prop in board order, the fallback the slate shows when a match has no pick. */
  primaryProp: PropLine | null
  propCount: number
  flags: string[]
}

export interface TournamentGroup {
  /** null for the single header-less group of a ranked (ungrouped) table. */
  tournament: string | null
  rows: SlateRow[]
}

export interface FeaturedPick {
  match: UnifiedTennisMatch
  pick: BestPick
}

export const OTHER_TOURNAMENT = 'Other'

function pair(p1: number | null | undefined, p2?: number | null): Pair | null {
  if (p1 == null) return null
  return [p1, p2 ?? 1 - p1]
}

// The card's first line in board order, never the highest-EV one: only adopted props are ranked (48f, 48g).
function firstProp(match: UnifiedTennisMatch): PropLine | null {
  return match.props[0] ?? null
}

function propPlayers(match: UnifiedTennisMatch): [string, string | null] {
  const names = [...new Set(match.props.map((prop) => prop.playerName).filter((name): name is string => !!name))]
  return [names[0] ?? 'Unlinked player props', names[1] ?? null]
}

export function slateRow(match: UnifiedTennisMatch): SlateRow {
  const prediction = unifiedMatchToPrediction(match)
  const bestBet = bestBetPicks(match)[0] ?? null
  return {
    key: match.key,
    match,
    startUtc: prediction?.startUtc ?? match.props[0]?.startTime ?? null,
    tournament: prediction?.tournament ?? null,
    tour: prediction?.tour ?? null,
    tourLabel: prediction?.tourLabel ?? null,
    players: prediction ? [prediction.p1Name, prediction.p2Name] : propPlayers(match),
    elo: pair(prediction?.p1EloProb),
    ml: pair(prediction?.p1MlProb),
    market: pair(prediction?.p1MarketProb),
    model: pair(prediction?.p1WinProb, prediction?.p2WinProb),
    odds: [prediction?.p1OddsAmerican ?? null, prediction?.p2OddsAmerican ?? null],
    primaryPick: bestBet ?? anglePicks(match)[0] ?? null,
    primaryIsBestBet: bestBet != null,
    primaryProp: firstProp(match),
    propCount: match.props.length,
    flags: prediction ? getDisplayFlags(prediction.qualityFlags) : [],
  }
}

export function slateRows(matches: UnifiedTennisMatch[]): SlateRow[] {
  return matches.map(slateRow)
}

/** Groups keep the order of their first row, so the top-ranked match's tournament leads. */
export function groupByTournament(rows: SlateRow[]): TournamentGroup[] {
  const groups = new Map<string, SlateRow[]>()
  for (const row of rows) {
    const name = row.tournament ?? OTHER_TOURNAMENT
    const group = groups.get(name)
    if (group) group.push(row)
    else groups.set(name, [row])
  }
  return [...groups].map(([tournament, groupRows]) => ({ tournament, rows: groupRows }))
}

/** EV as shown across the slate: signed, one decimal, a dash when unpriced. */
export function fmtEv(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return '—'
  return fmtSigned(value, 1, '%')
}

export type TourTab = 'all' | 'ATP' | 'WTA' | 'CHALLENGER' | 'WTA 125'

export const TOUR_TABS: TourTab[] = ['all', 'ATP', 'WTA', 'CHALLENGER', 'WTA 125']

function isWta125(row: SlateRow): boolean {
  return (row.tourLabel ?? '').toUpperCase().includes('WTA 125')
}

/** The slate's tour tabs. WTA 125 is its own tab even though the feed files it under CHALLENGER. */
export function filterByTourTab(rows: SlateRow[], tab: TourTab): SlateRow[] {
  if (tab === 'all') return rows
  if (tab === 'WTA 125') return rows.filter(isWta125)
  return rows.filter((row) => row.tour === tab && !isWta125(row))
}

export type TourTone = 'atp' | 'wta' | 'challenger'

/** Tour color for a match. WTA 125 arrives as tour CHALLENGER, so the label wins. */
export function tourTone(tour: string | null | undefined, tourLabel?: string | null): TourTone | null {
  const label = (tourLabel ?? '').toUpperCase()
  if (label.includes('WTA')) return 'wta'
  const code = (tour ?? '').toUpperCase()
  if (code === 'CHALLENGER' || label.includes('CHALLENGER')) return 'challenger'
  if (code === 'ATP') return 'atp'
  if (code === 'WTA') return 'wta'
  return null
}

/**
 * Tournament headers only make sense in time order. Under a ranking sort they
 * would pull a tournament's weaker matches above the next tournament's best one.
 */
export function isGroupedSort(sort: UnifiedSort): boolean {
  return sort === 'start' || sort === 'start_desc'
}

export function tableGroups(rows: SlateRow[], grouped: boolean): TournamentGroup[] {
  if (!grouped) return rows.length ? [{ tournament: null, rows }] : []
  return groupByTournament(rows)
}

/** One box of the tennis digest; display strings only. The EV is a priced best bet's, shown gray. */
export interface TennisDigestItem {
  matchKey: string
  analysisPath: string
  pick: string
  what: string
  when: string
  odds: string
  ev: string
  tier: string
  tourLabel: string | null
  tone: TourTone | null
}

/** A pick whose match has no analysis page gets no box: the digest only links (F-43). */
export function tennisDigest(featured: FeaturedPick[], now: number = Date.now()): TennisDigestItem[] {
  return featured.flatMap(({ match, pick }) => {
    const analysisPath = matchAnalysisPath(match)
    if (analysisPath == null) return []
    const prediction = unifiedMatchToPrediction(match)
    // fmtLocalStart answers '' rather than null for a missing or unreadable time.
    const start = fmtLocalStart(prediction?.startUtc, now) || 'Time TBA'
    return [{
      matchKey: match.key,
      analysisPath,
      pick: pick.pick,
      what: prediction ? `${pick.label} · ${prediction.p1Name} vs ${prediction.p2Name}` : pick.label,
      when: `${fmtTournament(prediction?.tournament ?? null)} · ${start}`,
      odds: fmtAmerican(pick.oddsAmerican),
      ev: fmtEv(pick.evPct),
      tier: pick.confidence,
      tourLabel: prediction?.tourLabel ?? prediction?.tour ?? null,
      tone: tourTone(prediction?.tour, prediction?.tourLabel),
    }]
  })
}

export function featuredPicks(matches: UnifiedTennisMatch[], limit: number): FeaturedPick[] {
  const featured: FeaturedPick[] = []
  for (const match of matches) {
    const pick = bestBetPicks(match)[0]
    if (pick) featured.push({ match, pick })
    if (featured.length === limit) break
  }
  return featured
}

export interface SlateDayTime { day: string, time: string }

/** Every row names its day: fmtLocalStart omits it for today, so the slate says "Today". */
export function slateDayTime(startUtc: string | null, now: number): SlateDayTime {
  const label = fmtLocalStart(startUtc, now)
  if (!label) return { day: '', time: 'TBA' }
  const [day, time] = label.split(' · ')
  return time === undefined ? { day: 'Today', time: day } : { day, time }
}

export interface ModelLeanCell { text: string, ev: string | null, link: string | null }

const NO_LEAN = fmtEv(null)

/** The gray lean; EV only for a priced best bet. */
export function modelLeanCell(row: SlateRow): ModelLeanCell {
  if (row.primaryPick) {
    return { text: row.primaryPick.pick, ev: row.primaryIsBestBet ? fmtEv(row.primaryPick.evPct) : null, link: null }
  }
  if (row.primaryProp) {
    const prop = row.primaryProp
    return { text: `${prop.playerName ?? 'Player'} · ${prop.statType}`, ev: null, link: propMatchPath(prop) }
  }
  return { text: NO_LEAN, ev: null, link: null }
}

const shownPct = (probability: number) => Number((probability * 100).toFixed(1))

/** Model minus market for the top-listed player, in points, from the percentages the row prints; null when either is missing. */
export function modelGap(row: SlateRow): number | null {
  if (!row.model || !row.market) return null
  return Number((shownPct(row.model[0]) - shownPct(row.market[0])).toFixed(1))
}

export interface GapCell { text: string, hasGap: boolean, matchesMarket: boolean }

// A market-only forecast is the market price itself, so anything wider is the model's own view.
const SAME_PROBABILITY = 1e-9

/** Always gray: no check has shown a tennis gap is worth a bet. */
export function gapCell(row: SlateRow): GapCell {
  const gap = modelGap(row)
  if (gap === null || !row.model || !row.market) return { text: NO_LEAN, hasGap: false, matchesMarket: false }
  const matchesMarket = Math.abs(row.model[0] - row.market[0]) < SAME_PROBABILITY
  const text = gap === 0 && !matchesMarket ? '<0.1 pts' : fmtSigned(gap, 1, ' pts')
  return { text, hasGap: !matchesMarket, matchesMarket }
}

export function gapRows(rows: SlateRow[]): SlateRow[] {
  return rows.filter(row => gapCell(row).hasGap)
}

/** "2 model-market gaps"; empty when no match has both numbers to compare. */
export function gapCountPart(rows: SlateRow[]): string {
  if (rows.every(row => modelGap(row) === null)) return ''
  const count = gapRows(rows).length
  return count === 0 ? 'no model-market gaps' : countPart(count, 'model-market gap')
}

/**
 * On the no-picks banner: "12 matches to start · next Tue 9:00 AM CT". Slate rows carry no live or final
 * state, so a match counts only until its start; "left" would claim matches still in play were done.
 */
export function tennisRemainingLine(rows: readonly SlateRow[], now: number): string {
  if (rows.length === 0) return ''
  const starts = rows.map(row => Date.parse(row.startUtc ?? '')).filter(start => Number.isFinite(start) && start > now)
  if (starts.length === 0) return 'Every match has started'
  const next = dayClockLocal(Math.min(...starts))
  return starts.length === 1 ? `1 match to start · ${next}` : `${countPart(starts.length, 'match', 'matches')} to start · next ${next}`
}
