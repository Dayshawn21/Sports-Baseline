import type { PropLine, TennisBoardMatch } from '~/types/tennis'
import { fmtSigned } from '~/utils/format'
import { splitStandardLine, type AltLineType } from '~/utils/propRows'
import { compareStandardFirst } from '~/utils/propBoardRows'
import { compareLines, DEFAULT_TENNIS_CONTEXT_FILTER, enrichTennisPropLines, isAdopted, isTennisRateable, lineNumber, marketKey, marketTitle, tennisContextMatches, type TennisBoardLine, type TennisContextFilter } from '~/utils/tennisPropBoard'
import { decisionOverPct, propCard } from '~/utils/tennisPropCards'

export type TennisAltLine = TennisBoardLine & { oddsType: AltLineType }

export interface TennisBoardGame {
  gameId: number
  awayTeam: string
  homeTeam: string
}

/** One player's PrizePicks lines in one market and match. `game` and `row` are the shape the shared board filters read. */
export interface TennisPropRow {
  key: string
  game: TennisBoardGame
  row: { playerName: string, team: null }
  standard: TennisBoardLine | null
  alts: TennisAltLine[]
  /** The line the row's own numbers come from: the standard one, else the first alternate. */
  main: TennisBoardLine
  rated: boolean
}

export interface TennisPropMarket {
  market: string
  label: string
  /** Rated rows first, then rows for review. */
  rows: TennisPropRow[]
  rated: number
}

// Gameless rows keep id 0, which no match has, so a match filter drops them.
const NO_GAME: TennisBoardGame = { gameId: 0, awayTeam: '', homeTeam: '' }

function boardGame(match: TennisBoardMatch): TennisBoardGame {
  return { gameId: match.matchId, awayTeam: match.p1Name, homeTeam: match.p2Name }
}

export function tennisBoardGames(matches: readonly TennisBoardMatch[]): TennisBoardGame[] {
  return [...matches]
    .sort((left, right) => (left.startUtc ?? '~').localeCompare(right.startUtc ?? '~') || left.matchId - right.matchId)
    .map(boardGame)
}

function rowKey(line: TennisBoardLine): string {
  return [marketKey(line.statType), line.playerId ?? line.playerName, line.matchId ?? line.startTime].join(':')
}

function buildRow(key: string, lines: TennisBoardLine[], games: ReadonlyMap<number, TennisBoardGame>): TennisPropRow | null {
  const numbered = lines.flatMap(prop => {
    const line = lineNumber(prop)
    return line === null ? [] : [{ line, oddsType: prop.oddsType, prop }]
  })
  const split = splitStandardLine(numbered)
  const standard = split.standard?.prop ?? null
  const alts = split.alts.map(({ prop, oddsType }): TennisAltLine => ({ ...prop, oddsType }))
  const main = standard ?? alts[0]
  if (!main) return null
  return {
    key, standard, alts, main,
    game: (main.matchId === null ? undefined : games.get(main.matchId)) ?? NO_GAME,
    row: { playerName: main.playerName ?? 'Unknown player', team: null },
    rated: lines.some(line => isAdopted(line) || isTennisRateable(line)),
  }
}

function bestMargin({ standard, alts }: TennisPropRow): number {
  return Math.max(0, ...[...(standard ? [standard] : []), ...alts].map(line => line.adoptedPick?.margin ?? 0))
}

/** Only validated lines are ranked, by margin; the rest put rated and standard lines first, then read in start order. */
function compareRows(left: TennisPropRow, right: TennisPropRow): number {
  return Number(right.rated) - Number(left.rated)
    || bestMargin(right) - bestMargin(left)
    || compareStandardFirst(left.standard !== null, right.standard !== null)
    || compareLines({ ...left.main, adoptedPick: null }, { ...right.main, adoptedPick: null })
}

export function tennisPropRows(props: PropLine[], matches: TennisBoardMatch[], filter: TennisContextFilter = DEFAULT_TENNIS_CONTEXT_FILTER): TennisPropMarket[] {
  const games = new Map(matches.map(match => [match.matchId, boardGame(match)]))
  const markets = new Map<string, Map<string, TennisBoardLine[]>>()
  for (const line of enrichTennisPropLines(props, matches, 'prizepicks', true)) {
    if (!tennisContextMatches(line, filter)) continue
    const market = marketKey(line.statType)
    const byPlayer = markets.get(market) ?? new Map<string, TennisBoardLine[]>()
    const key = rowKey(line)
    byPlayer.set(key, [...(byPlayer.get(key) ?? []), line])
    markets.set(market, byPlayer)
  }
  return [...markets.entries()].map(([market, byPlayer]) => {
    const rows = [...byPlayer.entries()].flatMap(([key, lines]) => buildRow(key, lines, games) ?? []).sort(compareRows)
    return { market, label: marketTitle(market), rows, rated: rows.filter(row => row.rated).length }
  }).sort((left, right) => left.label.localeCompare(right.label))
}

/** The linked market while the board has it, else the first with a rated row. */
export function tennisBoardMarket(requested: string | null, markets: readonly TennisPropMarket[]): string | null {
  return (markets.find(item => item.market === requested) ?? markets.find(item => item.rated > 0) ?? markets[0])?.market ?? null
}

const RETURN_PARAMS = new Set(['player', 'game', 'market', 'tour', 'surface', 'bo', 'show'])

/** The board's address as it stands, which the player page's back link accepts; other params are dropped. */
export function tennisBoardReturnPath(params: URLSearchParams): string {
  const search = new URLSearchParams([...params].filter(([key, value]) => RETURN_PARAMS.has(key) && value !== '')).toString()
  return `/tennis/props${search && `?${search}`}`
}

interface ValidatedLine {
  side: 'OVER' | 'UNDER'
  detail: string
}

export interface TennisRowValues {
  standardLine: string | null
  model: string
  gap: string | null
  pOver: string | null
  breakEven: string | null
  standardPick: ValidatedLine | null
  alts: Array<{ line: string, type: AltLineType, detail: string | null, validated?: ValidatedLine }>
}

function validatedLine({ adoptedPick: pick }: TennisBoardLine): ValidatedLine | null {
  if (!pick) return null
  return {
    side: pick.side === 'over' ? 'OVER' : 'UNDER',
    // Non-breaking, so a phone never leaves "pts" on its own line.
    detail: `P(${pick.side}) ${(pick.probability * 100).toFixed(1)}% ·\u00a0${fmtSigned(pick.margin * 100, 1, '\u00a0pts')}`,
  }
}

function overText(line: TennisBoardLine): string | null {
  const pct = decisionOverPct(line)
  return pct === null ? null : `${pct.toFixed(0)}%`
}

/** What a row prints. A row with no standard line shows its projection but no gap, as on the NBA and NHL boards. */
export function tennisRowValues({ standard, alts, main }: TennisPropRow): TennisRowValues {
  const card = propCard(main)
  return {
    standardLine: standard && card.valueText,
    model: card.projectionText,
    gap: standard && card.gapText,
    pOver: standard && overText(standard),
    breakEven: standard && card.breakEvenPct !== null ? `Needs ${card.breakEvenPct.toFixed(1)}%` : null,
    standardPick: standard && validatedLine(standard),
    alts: alts.map(alt => {
      const validated = validatedLine(alt)
      return { line: propCard(alt).valueText, type: alt.oddsType, detail: overText(alt), ...(validated && { validated }) }
    }),
  }
}
