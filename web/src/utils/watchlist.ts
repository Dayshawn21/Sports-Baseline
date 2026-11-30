/** The Watchlist store (docs/design/watchlist-spec.md): pure list operations, no storage or clock of its own. */

export const WATCHLIST_STORAGE_KEY = 'lineform.watchlist.v1'
export const WATCHLIST_CAP = 50
const EXPIRY_MS = 3 * 24 * 3_600_000

export type WatchSport = 'nba' | 'nfl' | 'nhl' | 'tennis'
export type WatchPayout = 'standard' | 'goblin' | 'demon'

const SPORTS: readonly string[] = ['nba', 'nfl', 'nhl', 'tennis']
const PAYOUTS: readonly string[] = ['standard', 'goblin', 'demon']

/** One exact line, as it was when saved. */
export interface WatchDraft {
  sport: WatchSport
  market: string
  marketLabel: string
  playerId: string
  playerName: string
  line: number
  payout: WatchPayout
  /** Tennis lines come from more than one source. */
  source?: string
  eventId: string | null
  matchup: string | null
  startMs: number | null
  /** The player page to open. */
  path: string | null
}

export interface WatchEntry extends WatchDraft {
  addedMs: number
}

export type AddStatus = 'added' | 'exists' | 'full'

export function entryKey(line: WatchDraft): string {
  return [line.sport, line.market, line.playerId, line.payout, line.line, line.source].filter(part => part !== undefined).join('|')
}

export function addEntry(list: WatchEntry[], line: WatchDraft, now: number): { list: WatchEntry[], status: AddStatus } {
  const key = entryKey(line)
  if (list.some(item => entryKey(item) === key)) return { list, status: 'exists' }
  if (list.length >= WATCHLIST_CAP) return { list, status: 'full' }
  return { list: [...list, { ...line, addedMs: now }], status: 'added' }
}

export function removeEntry(list: WatchEntry[], key: string): WatchEntry[] {
  return list.filter(item => entryKey(item) !== key)
}

/** Old slates fall off three days after they start; a line with no start time stays until removed. */
export function pruneExpired(list: WatchEntry[], now: number): WatchEntry[] {
  return list.filter(item => item.startMs === null || now - item.startMs <= EXPIRY_MS)
}

export function sortEntries(list: WatchEntry[]): WatchEntry[] {
  return [...list].sort((a, b) => (a.startMs ?? Infinity) - (b.startMs ?? Infinity) || a.playerName.localeCompare(b.playerName))
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

const optionalString = (value: unknown) => value === null || typeof value === 'string'
const optionalNumber = (value: unknown) => value === null || (typeof value === 'number' && Number.isFinite(value))

function isEntry(value: unknown): value is WatchEntry {
  if (!isRecord(value)) return false
  return typeof value.sport === 'string' && SPORTS.includes(value.sport)
    && typeof value.payout === 'string' && PAYOUTS.includes(value.payout)
    && typeof value.market === 'string' && typeof value.marketLabel === 'string'
    && typeof value.playerId === 'string' && typeof value.playerName === 'string'
    && typeof value.line === 'number' && Number.isFinite(value.line)
    && typeof value.addedMs === 'number'
    && optionalString(value.eventId) && optionalString(value.matchup) && optionalString(value.path)
    && optionalNumber(value.startMs)
    && (value.source === undefined || typeof value.source === 'string')
}

/** Saves made before 2026-11-29 carried a validated flag; a saved line no longer shows one. */
function withoutValidated(entry: WatchEntry): WatchEntry {
  if (!('validated' in entry)) return entry
  const { validated: _dropped, ...rest } = entry as WatchEntry & { validated?: unknown }
  return rest
}

/** Whatever is in storage, a list comes back; a bad entry is skipped rather than breaking the rest. */
export function parseStored(raw: string | null): WatchEntry[] {
  if (raw === null) return []
  try {
    const value: unknown = JSON.parse(raw)
    return Array.isArray(value) ? value.filter(isEntry).map(withoutValidated) : []
  } catch {
    return []
  }
}

export interface LineStatus {
  kind: 'same' | 'moved' | 'gone'
  text: string
}

/**
 * Compares the saved line with the lines the loaded board posts now for the same player, market and payout type.
 * `undefined` means no board is loaded, so nothing is claimed. The entry itself never changes.
 */
export function lineStatus(entry: WatchEntry, currentLines: number[] | undefined): LineStatus | null {
  if (currentLines === undefined) return null
  if (currentLines.length === 0) return { kind: 'gone', text: 'No longer posted' }
  const nearest = currentLines.reduce((best, line) => Math.abs(line - entry.line) < Math.abs(best - entry.line) ? line : best)
  if (nearest === entry.line) return { kind: 'same', text: `still ${entry.line.toFixed(1)}` }
  return { kind: 'moved', text: `added ${entry.line.toFixed(1)}, now ${nearest.toFixed(1)}` }
}

export function startStatus(entry: WatchEntry, now: number): 'Started' | null {
  return entry.startMs !== null && now >= entry.startMs ? 'Started' : null
}

/** The board lookup key: the same player, market, payout and source, any line. */
export function boardLineKey(line: Pick<WatchDraft, 'sport' | 'market' | 'playerId' | 'payout' | 'source'>): string {
  return [line.sport, line.market, line.playerId, line.payout, line.source].filter(part => part !== undefined).join('|')
}

export interface BoardLine extends Pick<WatchDraft, 'sport' | 'market' | 'playerId' | 'payout' | 'source'> {
  eventId: string
  line: number
}

/** The lines a loaded board posts now, and the games it covers. */
export interface BoardLines {
  lines: Map<string, number[]>
  events: Set<string>
}

export function boardLines(items: Iterable<BoardLine>): BoardLines {
  const lines = new Map<string, number[]>()
  const events = new Set<string>()
  for (const item of items) {
    events.add(item.eventId)
    const key = boardLineKey(item)
    lines.set(key, [...(lines.get(key) ?? []), item.line])
  }
  return { lines, events }
}

/** What the board says about a saved line, or undefined when the board does not cover its game. */
export function currentLines(entry: WatchEntry, board: BoardLines | undefined): number[] | undefined {
  if (!board || entry.eventId === null || !board.events.has(entry.eventId)) return undefined
  return board.lines.get(boardLineKey(entry)) ?? []
}

/** What a board row knows about a player's line besides the line itself. */
export type WatchBase = Omit<WatchDraft, 'line' | 'payout'>

function draftAt(base: WatchBase, line: string | null, payout: WatchPayout): WatchDraft | null {
  const value = line === null ? NaN : Number(line)
  return Number.isFinite(value) ? { ...base, line: value, payout } : null
}

/** The row's standard line and each goblin or demon chip as a line that can be saved; null where a line is missing. */
export function rowDrafts(base: WatchBase, standardLine: string | null, alts: ReadonlyArray<{ line: string, type: 'goblin' | 'demon' }>) {
  return { standard: draftAt(base, standardLine, 'standard'), alts: alts.map(alt => draftAt(base, alt.line, alt.type)) }
}

export function payoutOf(oddsType: string | null | undefined): WatchPayout | null {
  const payout = oddsType ?? 'standard'
  return PAYOUTS.includes(payout) ? payout as WatchPayout : null
}

interface RungGroup {
  market: string
  rows: ReadonlyArray<{ game: { gameId: number }, row: { playerId: number, rungs: ReadonlyArray<{ line: number, oddsType: string | null }> } }>
}

/** NBA and NHL boards: every rung of every row, by game. */
export function rungBoardLines(sport: WatchSport, groups: readonly RungGroup[]): BoardLines {
  return boardLines(groups.flatMap(group => group.rows.flatMap(({ game, row }) => row.rungs.flatMap(rung => {
    const payout = payoutOf(rung.oddsType)
    return payout ? [{ sport, market: group.market, playerId: String(row.playerId), payout, eventId: String(game.gameId), line: rung.line }] : []
  }))))
}
