import type { NhlAdoptedPick, NhlLineOnlyLine, NhlLineOnlyMarket, NhlPropBoardGame } from '~/types/nhl'
import { gameState } from '~/utils/gameState'
import { boardStartTime, compareBoardRows, compareStandardFirst, propBoardPath } from '~/utils/propBoardRows'
import { NHL_LINE_ONLY_MARKETS, nhlPropListGroups, type NhlPropListRow } from '~/utils/nhlLineOnly'

export type NhlBoardGameContext = Omit<NhlPropBoardGame, 'lines' | 'adoptedPicks'>

/** An adopted pick with the rung it is on. */
export type NhlRowPick = NhlAdoptedPick & Pick<NhlLineOnlyLine, 'oddsType' | 'line'>

export interface NhlBoardRow {
  key: string
  game: NhlBoardGameContext
  row: NhlPropListRow
  /** Largest margin first; empty on every row the forward check has not adopted. */
  picks: NhlRowPick[]
}

export interface NhlBoardMarket {
  market: NhlLineOnlyMarket
  rows: NhlBoardRow[]
}

const DEFAULT_MARKET: NhlLineOnlyMarket = 'shots_on_goal'

/** The requested market when it is one NHL stores; otherwise the first market with rows, else Shots on Goal. */
export function nhlBoardMarket(value: string | null, groups: readonly NhlBoardMarket[]): NhlLineOnlyMarket {
  const requested = groups.find(group => group.market === value)
  return requested?.market ?? groups.find(group => group.rows.length > 0)?.market ?? DEFAULT_MARKET
}

export function nhlBoardPath(date: string | null, market: NhlLineOnlyMarket): string | null {
  return propBoardPath('nhl', date, market)
}

/** The latest puck drop at or before `now`, or 0. Passing it as the board's clock rebuilds the rows when a game starts, not every minute. */
export function lastStartMs(games: readonly NhlPropBoardGame[], now: number): number {
  return games.reduce((latest, game) => {
    const start = boardStartTime(game.startUtc)
    return start <= now && start > latest ? start : latest
  }, 0)
}

/** One game's picks by row key, largest margin first; none once the puck has dropped or when the start is unknown. */
export function nhlPicksByRow(game: Pick<NhlPropBoardGame, 'startUtc' | 'lines' | 'adoptedPicks'>, now: number): Map<string, NhlRowPick[]> {
  const picks = new Map<string, NhlRowPick[]>()
  const start = boardStartTime(game.startUtc)
  if (!game.adoptedPicks?.length || start === Infinity || start <= now) return picks
  const lines = new Map(game.lines.map(line => [line.providerPropId, line]))
  for (const pick of [...game.adoptedPicks].sort((left, right) => right.margin - left.margin)) {
    const line = lines.get(pick.providerPropId)
    if (!line) continue
    const key = `${line.market}:${line.playerId}`
    picks.set(key, [...(picks.get(key) ?? []), { ...pick, oddsType: line.oddsType, line: line.line }])
  }
  return picks
}

function compareNhlRows(left: NhlBoardRow, right: NhlBoardRow): number {
  return (right.picks[0]?.margin ?? 0) - (left.picks[0]?.margin ?? 0)
    || compareStandardFirst(left.row.standard !== null, right.row.standard !== null)
    || compareBoardRows(left, right)
}

/**
 * Every NHL market, empty ones included. Rows with an adopted pick lead by margin until puck drop; the rest
 * put standard lines first, then follow puck drop and player. A player's lines never merge across games.
 */
export function nhlPropBoard(games: readonly NhlPropBoardGame[], now: number): NhlBoardMarket[] {
  const rowsByMarket = new Map<NhlLineOnlyMarket, NhlBoardRow[]>(NHL_LINE_ONLY_MARKETS.map(market => [market, []]))
  for (const entry of games) {
    const { lines, adoptedPicks: _adoptedPicks, ...game } = entry
    const picks = nhlPicksByRow(entry, now)
    for (const { market, rows } of nhlPropListGroups(lines)) {
      rowsByMarket.get(market)?.push(...rows.map(row => ({ key: `${game.gameId}:${row.key}`, game, row, picks: picks.get(row.key) ?? [] })))
    }
  }
  return [...rowsByMarket].map(([market, rows]) => ({ market, rows: rows.sort(compareNhlRows) }))
}

/** Which kinds of line are validated, named from the picks shown; null when none is. */
export function nhlPicksLead(picks: readonly Pick<NhlRowPick, 'oddsType' | 'side'>[]): string | null {
  const kinds = [...new Set(picks.map(pick => `${pick.oddsType} ${pick.side}s`))].sort()
  if (kinds.length === 0) return null
  const named = kinds.join(' and ')
  return `${named[0].toUpperCase()}${named.slice(1)} marked Validated passed a forward check; everything else is reference.`
}

/** What the board says before its rows. */
export function nhlBoardLead(rows: readonly NhlBoardRow[]): string {
  return nhlPicksLead(rows.flatMap(({ picks }) => picks)) ?? 'Reference only, no picks.'
}

/** Null while a game is upcoming or its start is unknown. */
export function nhlBoardGameStatus(game: NhlBoardGameContext, now: Date): string | null {
  const { phase, label } = gameState(game.status, game.startUtc, now, 'Started')
  return phase === 'upcoming' ? null : label
}
