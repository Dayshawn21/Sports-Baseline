import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { PlayerTag } from '~/components/shared/PlayerTag'
import { LastFiveBars, PropRowDivider, PropRowList, PropRowsBlock, StandardLine, type PropColumn, type PropRowModel } from '~/components/props/PropRows'
import { PropRowPager } from '~/components/props/PropRowPager'
import { rememberOpened } from '~/hooks/useRestoreOpenedRow'
import { attachWatch, startMsOf } from '~/components/watchlist/attachWatch'
import type { NflSeasonWeek } from '~/types/nfl'
import type { PropAltValue } from '~/utils/nbaBoardRows'
import { attachNflAlts, nflAltRow, nflLineNote } from '~/utils/nflBoardRows'
import { FLAG_LABELS, marketLabel, segmentLabel } from '~/utils/nflLabels'
import { openedRowKey } from '~/utils/nflOpenedRow'
import { nflPlayerMarketLink } from '~/utils/nflPlayer'
import type { NflBoardCategory, NflBoardLine } from '~/utils/nflPropBoard'
import { nflPropCard, recentBars, type NflPropCardModel } from '~/utils/nflPropCards'
import { isTargetsReference, TARGETS_REFERENCE_NOTE } from '~/utils/nflTargets'
import { VOLUME_NOTE, volumeTableText } from '~/utils/nflVolume'
import { FROM_BOARD } from '~/utils/playerPage'
import { DASH, dash, lastFive } from '~/utils/propRows'
import { ALL_ROWS, shownRowCount } from '~/utils/rowLimit'
import './nfl-prop-table.css'

const OTHER_LINES_NOTE = 'Alternate payouts, partial-game segments, and thin samples. The model does not price these against the market.'

const STAT_COLUMNS: PropColumn[] = [
  { key: 'line', label: 'Standard' },
  { key: 'last5', label: 'Last 5' },
  { key: 'model', label: 'Model', numeric: true },
  { key: 'gap', label: 'Gap', numeric: true },
  { key: 'sample', label: 'Trust' },
]
const TD_COLUMNS: PropColumn[] = [
  { key: 'model', label: 'Model', numeric: true },
  { key: 'books', label: 'Sportsbooks' },
  { key: 'snap', label: 'Snap share' },
  { key: 'sample', label: 'Trust' },
]

function edgeNote(category: NflBoardCategory): string | undefined {
  if (category.referenceLine === null) return undefined
  return `Model minus line, then as a share of a typical ${marketLabel(category.market).toLowerCase()} line (${category.referenceLine.toFixed(1)}). Scoring against one shared line keeps players comparable; a row's own line can be small enough to make any gap look huge.`
}

const SIDE_TEXT = { OVER: 'Over', UNDER: 'Under' } as const

/** The gap in the market's units, as every board leads with. Gray whatever the side: NFL edges stay reference until a ranking check adopts a slice. */
function gapCell(card: NflPropCardModel, note: string | undefined): ReactNode {
  if (card.kind === 'reference') return <span title={card.referenceNote ?? undefined}>{card.edgeText}<small>reference gap</small></span>
  if (card.pickLabel === '--') return DASH
  return <span title={note}>{card.edgeText}<small>{SIDE_TEXT[card.pickLabel]}{card.edgeShareText === '--' ? '' : ` ${card.edgeShareText}`}</small></span>
}

function Sample({ card }: { card: NflPropCardModel }) {
  return <span title={card.flags.length ? card.flags.map(flag => FLAG_LABELS[flag] ?? flag).join(' · ') : 'No quality notes'}>
    {card.trust}<small className={card.thin ? 'is-thin' : undefined}>{card.sampleText}</small>
  </span>
}

function standardOf(row: NflBoardLine): boolean {
  return row.segment === 'full_game' && (row.oddsType ?? 'standard') === 'standard'
}

interface RowInput {
  row: NflBoardLine
  rateable: boolean
  category: NflBoardCategory
  alts: PropAltValue[] | undefined
  inGame: boolean
  now: number
  week: NflSeasonWeek | null
}

function rowModel({ row, rateable, category, alts, inGame, now, week }: RowInput): PropRowModel {
  const card = nflPropCard(row, category.referenceLine, now)
  const volumeText = volumeTableText(row)
  const bars = recentBars(row)
  const team = card.badge === (row.position ?? '--') ? null : card.badge
  const to = nflPlayerMarketLink(row.playerId, row.market, week)
  const base = {
    key: String(row.lineId),
    playerName: card.playerName,
    to,
    linkState: inGame ? undefined : FROM_BOARD,
    onOpen: () => rememberOpened('table', row.lineId),
    openKey: openedRowKey('table', row.lineId),
    title: card.why,
    badge: team ?? row.position ?? '--',
    meta: inGame ? card.gameMeta
      : <>{row.position ?? '--'} · <Link to={`/nfl/game/${row.gameId}`}>{card.matchup}</Link>
        {card.kickoffText && ` · ${card.kickoffText}`}{row.segment !== 'full_game' && ` · ${segmentLabel(row.segment)}`}</>,
    tags: <>
      {card.injury && <PlayerTag tone={card.injury.label === 'OUT' ? 'out' : 'caution'}>{card.injury.label}</PlayerTag>}
      {card.depthText && <PlayerTag>Depth: {card.depthText}</PlayerTag>}
    </>,
    dim: !rateable && card.kind !== 'reference',
  }
  if (card.kind === 'td') return { ...base, cells: {
    model: card.modelText,
    books: dash(card.bookText),
    snap: dash(card.snapText),
    sample: <Sample card={card} />,
  } }
  const standard = standardOf(row)
  // A goblin or demon on its own row never stands in for the standard line, its gap or its side.
  const ownAlt = nflAltRow(row)
  const values = bars.bars.map(bar => bar.value).reverse()
  const watchBase = { sport: 'nfl' as const, market: row.market, marketLabel: marketLabel(row.market), playerId: String(row.playerId),
    playerName: row.playerName, eventId: String(row.gameId), matchup: `${row.awayTeam} @ ${row.homeTeam}`, startMs: startMsOf(row.startUtc), path: to }
  // Only full-game lines are saved: a first-half line is a different market under the same name.
  const savedLine = standard && row.line !== null ? String(row.line) : null
  return attachWatch({ ...base, cells: {
    line: ownAlt ? <StandardLine line={null} />
      : <StandardLine line={row.line === null ? null : card.lineText} note={standard ? undefined : nflLineNote(row)} />,
    last5: <LastFiveBars lastFive={lastFive(values, ownAlt || bars.linePct === null ? null : row.line)} />,
    model: <>{dash(card.modelText)}{volumeText && <small title={VOLUME_NOTE}>{volumeText}</small>}</>,
    gap: ownAlt ? DASH : gapCell(card, edgeNote(category)),
    sample: <Sample card={card} />,
  }, alts: ownAlt ? [ownAlt] : alts }, watchBase, savedLine, alt => alt.detail === null)
}

interface Props {
  category: NflBoardCategory
  rateable: NflBoardLine[]
  /** Every other line in the market: goblins and demons go under their player's row, the rest show when `showOther` is on. */
  other: NflBoardLine[]
  showOther: boolean
  now: number
  /** On a game page the rows drop the matchup and kickoff the page already shows. */
  inGame?: boolean
  /** The week these rows belong to, so a row opens the player page on that week. */
  week?: NflSeasonWeek | null
  /** How many rateable rows show; every one without it. */
  limit?: number
  onLimit?: (limit: number) => void
}

/** One market's lines, one row each in board order; a row opens the player page. Gray and unranked until 27h. */
export function NflPropTable({ category, rateable, other, showOther, now, inGame = false, week = null, limit = ALL_ROWS, onLimit }: Props) {
  const td = category.market === 'anytime_touchdown'
  const reference = isTargetsReference(category.market)
  const columns = td ? TD_COLUMNS : STAT_COLUMNS.map(column => reference && column.key === 'model' ? { ...column, label: 'Reference' } : column)
  const { byRow, attached } = td ? { byRow: new Map<number, PropAltValue[]>(), attached: new Set<number>() } : attachNflAlts(rateable, other)
  const model = (row: NflBoardLine, isRateable: boolean) =>
    rowModel({ row, rateable: isRateable, category, alts: byRow.get(row.lineId), inGame, now, week })
  const shownOther = showOther ? other.filter(row => !attached.has(row.lineId)) : []
  const template = td ? '80px 140px 96px 120px' : '88px 96px 72px 96px 88px'
  if (rateable.length === 0 && shownOther.length === 0) return null
  return <>
    {reference && <p className="nfl-prop-table__reference-note">{TARGETS_REFERENCE_NOTE} Rows are unranked.</p>}
    <PropRowList label={`${marketLabel(category.market)} lines`} columns={columns} template={template} rows={rateable.slice(0, shownRowCount(limit, rateable.length)).map(row => model(row, true))} watchable={!td}>
      {onLimit && <PropRowPager limit={limit} total={rateable.length} onLimit={onLimit} />}
      {shownOther.length > 0 && <>
        <PropRowDivider title="Not rateable" note={OTHER_LINES_NOTE} />
        <PropRowsBlock columns={columns} rows={shownOther.map(row => model(row, false))} />
      </>}
    </PropRowList>
  </>
}
