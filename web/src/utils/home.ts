import { SPORTS, sportViews, type Sport, type SportView } from '~/utils/sportNav'
import type { HomeGap, HomeMoneyline, HomeNextGame, HomeSource } from '~/utils/homeSources'
import { LOCAL_TZ, tzLabelAt, localDayKey } from '~/utils/format'

export type HomeStatus = 'loading' | 'error' | 'ready'

export interface HomeSportData {
  sport: Sport
  status: HomeStatus
  /** Games on the slate (tennis: priced matches), finished ones included. */
  gameCount: number
  /** Start times in epoch ms of the games still to come; the caller drops finished ones. */
  startsMs: number[]
}

const CLOCK = new Intl.DateTimeFormat('en-US', { timeZone: LOCAL_TZ, hour: 'numeric', minute: '2-digit' })
const WEEKDAY = new Intl.DateTimeFormat('en-US', { timeZone: LOCAL_TZ, weekday: 'short' })
const MONTH_DAY = new Intl.DateTimeFormat('en-US', { timeZone: LOCAL_TZ, month: 'short', day: 'numeric' })

/** Soonest start strictly after `now`, or null when nothing is left. */
export function nextStart(data: HomeSportData, now: number): number | null {
  const upcoming = data.startsMs.filter(start => start > now)
  return upcoming.length === 0 ? null : Math.min(...upcoming)
}

/** Local time of day, with the weekday when the start is not today. */
export function startLabel(startMs: number, now: number): string {
  const clock = CLOCK.format(startMs)
  return localDayKey(startMs) === localDayKey(now) ? clock : `${WEEKDAY.format(startMs)} ${clock}`
}

const PLURAL: Record<Sport, string> = { nfl: 'games', nba: 'games', nhl: 'games', tennis: 'matches', soccer: 'matches' }

function emptyText(sport: Sport): string {
  if (sport === 'tennis') return 'No priced matches'
  return sport === 'nhl' ? 'No games today' : 'No games scheduled'
}

export interface TodayStatus { when: string, refreshed: string, pending: boolean }

/**
 * The page head's status line: today's date and time in local time, then when the newest slate loaded.
 * Until one has, `refreshed` holds the current time, hidden by the page: a fresh load refreshes within the
 * same minute, so the line wraps to its final shape on first paint (a fixed widest time wrapped differently
 * at a phone's width on 2026-11-29).
 */
export function todayStatus(now: number, refreshedMs: number | null): TodayStatus {
  const when = `${WEEKDAY.format(now)} ${MONTH_DAY.format(now)} · ${CLOCK.format(now)} ${tzLabelAt(now)}`
  return { when, refreshed: ` · slates refreshed ${CLOCK.format(refreshedMs ?? now)}`, pending: refreshedMs === null }
}

/** The newest load time among the slate queries; react-query reports 0 for one that has not loaded. */
export function newestUpdate(times: number[]): number | null {
  const loaded = times.filter(time => time > 0)
  return loaded.length === 0 ? null : Math.max(...loaded)
}

export type GapTabKey = 'all' | Sport

const SPORT_TAB_ORDER: Sport[] = ['nfl', 'nba', 'nhl', 'tennis']

/** NHL props have no projection, so it never adds gap rows and never holds up the All tab. */
const GAP_SPORTS: Sport[] = ['nfl', 'nba', 'tennis']

export const GAPS_PER_SPORT = 10

/** A sport's data and source, as the gaps tabs read them. */
export interface HomeSportView { data: HomeSportData, source: HomeSource }

export interface HomeGapTab {
  key: GapTabKey
  label: string
  /** The tab text: the label, then that sport's next start when it has one. */
  text: string
}

export interface GapsFooter { label: string, path: string }

export type GapKind = 'props' | 'ml'

export type GapsBody =
  /** `rows` blank rows hold the loaded table's height; 0 shows a one-line Loading. */
  | { kind: 'loading', rows: number }
  | { kind: 'error', text: string }
  | { kind: 'rows', rows: HomeGap[], empty: string, footer: GapsFooter | null }
  | { kind: 'moneyline', rows: HomeMoneyline[], empty: string, note: string, footer: GapsFooter | null }
  | { kind: 'games', intro: string, games: HomeNextGame[], empty: string, footer: GapsFooter }

export function parseGapKind(param: string | null): GapKind {
  return param === 'ml' ? 'ml' : 'props'
}

export function parseGapTab(param: string | null): GapTabKey {
  return SPORT_TAB_ORDER.find(sport => sport === param) ?? 'all'
}

function sportLabel(sport: Sport): string {
  return SPORTS.find(entry => entry.code === sport)!.label
}

export function gapTabs(sports: HomeSportView[], now: number): HomeGapTab[] {
  return [
    { key: 'all', label: 'All', text: 'All' },
    ...SPORT_TAB_ORDER.map(sport => {
      const label = sportLabel(sport)
      const data = sports.find(entry => entry.data.sport === sport)!.data
      const start = data.status === 'ready' ? nextStart(data, now) : null
      return { key: sport, label, text: start === null ? label : `${label} · ${startLabel(start, now)} ${tzLabelAt(start)}` }
    }),
  ]
}

const GAMES_INTRO: Partial<Record<Sport, string>> = {
  nhl: 'NHL props are line-only with no model projection, so there are no gaps to show. Next games:',
}

function footerFor(sport: Sport, view: SportView): GapsFooter {
  const path = sportViews(sport).find(entry => entry.view === view)!.path
  const label = sportLabel(sport)
  return { label: view === 'props' ? `View all ${label} props` : `Open the ${label} slate`, path }
}

/**
 * NFL rows then NBA rows then tennis, each in its own digest order: a share of a reference line and points never share a sort.
 * The list stops at the first sport still loading, so a late sport's rows only ever land below the rows already shown.
 */
export function allGapRows(sports: HomeSportView[]): HomeGap[] {
  const rows: HomeGap[] = []
  for (const sport of GAP_SPORTS) {
    const { data, source } = sports.find(entry => entry.data.sport === sport)!
    if (data.status === 'loading') break
    rows.push(...source.gaps)
  }
  return rows
}

const NO_WIN_MODEL_INTRO: Partial<Record<Sport, string>> = {
  nba: 'NBA has no win-probability model, so there is no moneyline gap to show. Next games:',
  nhl: 'NHL has no win-probability model, so there is no moneyline gap to show. Next games:',
}

const MONEYLINE_NOTE: Partial<Record<Sport, string>> = {
  nfl: 'NFL win probability did not beat closing lines; reference only.',
  tennis: 'The tennis ensemble is not ahead of the market; reference only.',
}

const MONEYLINE_SPORTS: Sport[] = ['nfl', 'tennis']

/** An empty All tab only means "none yet" once every sport feeding it has answered. */
function anyLoading(sports: HomeSportView[]): boolean {
  return sports.some(entry => entry.data.status === 'loading')
}

function moneylineBody(tab: GapTabKey, sports: HomeSportView[]): GapsBody {
  if (tab === 'all') {
    const feeding = sports.filter(entry => MONEYLINE_SPORTS.includes(entry.data.sport))
    const rows = MONEYLINE_SPORTS.flatMap(sport => feeding.find(entry => entry.data.sport === sport)!.source.moneyline)
    if (rows.length === 0 && anyLoading(feeding)) return { kind: 'loading', rows: 0 }
    return { kind: 'moneyline', rows, empty: 'No moneyline gaps yet.', note: MONEYLINE_SPORTS.map(sport => MONEYLINE_NOTE[sport]).join(' '), footer: null }
  }
  const { data, source } = sports.find(entry => entry.data.sport === tab)!
  const sport = data.sport
  const intro = NO_WIN_MODEL_INTRO[sport]
  if (intro !== undefined) {
    const empty = data.gameCount === 0 ? emptyText(sport) : `No upcoming ${PLURAL[sport]}`
    return { kind: 'games', intro, games: source.schedule, empty, footer: footerFor(sport, 'slate') }
  }
  const empty = data.gameCount === 0 ? emptyText(sport) : 'No moneyline gaps yet.'
  return { kind: 'moneyline', rows: source.moneyline, empty, note: MONEYLINE_NOTE[sport] ?? '', footer: footerFor(sport, 'slate') }
}

export function gapsBody(tab: GapTabKey, sports: HomeSportView[], kind: GapKind = 'props'): GapsBody {
  if (kind === 'ml') {
    if (tab !== 'all') {
      const { status } = sports.find(entry => entry.data.sport === tab)!.data
      if (status === 'loading') return { kind: 'loading', rows: 0 }
      if (status === 'error') return { kind: 'error', text: 'Could not load' }
    }
    return moneylineBody(tab, sports)
  }
  return propsBody(tab, sports)
}

function propsBody(tab: GapTabKey, sports: HomeSportView[]): GapsBody {
  if (tab === 'all') {
    const rows = allGapRows(sports)
    if (rows.length === 0 && anyLoading(sports)) return { kind: 'loading', rows: GAPS_PER_SPORT }
    return { kind: 'rows', rows, empty: 'No gap lines yet.', footer: null }
  }
  const { data, source } = sports.find(entry => entry.data.sport === tab)!
  if (data.status === 'loading') return { kind: 'loading', rows: GAMES_INTRO[data.sport] === undefined ? GAPS_PER_SPORT : 0 }
  if (data.status === 'error') return { kind: 'error', text: 'Could not load' }
  const sport = data.sport
  const intro = GAMES_INTRO[sport]
  if (intro !== undefined) {
    const empty = data.gameCount === 0 ? emptyText(sport) : `No upcoming ${PLURAL[sport]}`
    return { kind: 'games', intro, games: source.schedule, empty, footer: footerFor(sport, 'props') }
  }
  const empty = source.gapsFailed ? 'Gap lines could not load.' : data.gameCount === 0 ? emptyText(sport) : 'No gap lines yet.'
  return { kind: 'rows', rows: source.gaps, empty, footer: footerFor(sport, 'props') }
}
