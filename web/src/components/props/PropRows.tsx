import { createContext, memo, useContext, type CSSProperties, type MouseEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { WatchButton } from '~/components/watchlist/WatchButton'
import { DASH, type AltLineType, type LastFive } from '~/utils/propRows'
import type { WatchDraft } from '~/utils/watchlist'
import './prop-rows.css'

export interface PropColumn {
  key: string
  label: string
  numeric?: boolean
}

export interface PropAltChip {
  line: string
  type: AltLineType
  /** Model P(over) for NBA, a gap for NHL; null when the line has none. */
  detail: string | null
  /** The line to save; absent leaves the chip without a `+`. */
  watch?: WatchDraft | null
  /** An adopted line: tagged and green, with its side and margin in place of `detail`. */
  validated?: { side: 'OVER' | 'UNDER', detail: string }
}

export interface PropRowModel {
  key: string
  playerName: string
  /** The player page; null leaves the row unlinked. */
  to: string | null
  linkState?: unknown
  /** Runs before the row or name opens the player page, such as recording the row to return focus to. */
  onOpen?: () => void
  /** Marks the name link so a returning page can find it (`useRestoreOpenedRow`). */
  openKey?: string
  /** A hover note for the whole row. */
  title?: string
  /** Team or initials in the round badge. */
  badge: string
  meta: ReactNode
  /** Injury, depth and tour tags beside the name. */
  tags?: ReactNode
  validated?: boolean
  cells: Record<string, ReactNode>
  alts?: PropAltChip[]
  /** Names what an alternate's detail is, such as "model P(over)". */
  altsDetailLabel?: string
  /** A note, actions or an expanded panel under the row. */
  footer?: ReactNode
  dim?: boolean
  /** The standard line to save. A list where any row sets this, even to null, gets the save column. */
  watch?: WatchDraft | null
}

/** Passed a pre-registered check: the one case a row turns green. */
export function ValidatedTag() {
  return <span className="prop-tag is-validated" title="Passed a pre-registered check">
    Validated<span className="visually-hidden">: passed a pre-registered check</span>
  </span>
}

/** The main line is always the standard one, as its column says; `note` names a line that is not. */
export function StandardLine({ line, note }: { line: string | null, note?: string }) {
  if (line === null) return <span className="prop-line is-none" title="No standard line posted">None<span className="visually-hidden"> posted</span></span>
  return <span className="prop-line"><b>{line}</b>{note && <small>{note}</small>}</span>
}

export function LastFiveBars({ lastFive, title }: { lastFive: LastFive, title?: string }) {
  if (!lastFive.bars.length) return <span className="prop-last5"><small>{lastFive.caption}</small></span>
  const label = `Last ${lastFive.bars.length} games, oldest first: ${lastFive.bars.map(bar => bar.value).join(', ')}. ${lastFive.caption}`
  return <span className="prop-last5" title={title}>
    <span className="prop-last5__bars" role="img" aria-label={label}>
      {lastFive.bars.map((bar, index) => <span key={index} className={bar.over ? 'is-over' : undefined}
        style={{ '--h': `${bar.heightPct}%` } as CSSProperties} />)}
    </span>
    <small aria-hidden="true">{lastFive.caption}</small>
  </span>
}

/** One goblin or demon line; only an adopted one is tagged and green. */
export function AltChip({ alt }: { alt: PropAltChip }) {
  return <span className={`prop-alt${alt.validated ? ' is-validated' : ''}`}>
    {alt.validated && <><ValidatedTag /> <b>{alt.validated.side}</b> </>}
    {alt.line} <span className={`prop-alt__type is-${alt.type}`}>{alt.type}</span>
    {alt.validated ? <b> {alt.validated.detail}</b> : alt.detail !== null && <span className="prop-alt__detail"> {alt.detail}</span>}
    {alt.watch && <WatchButton line={alt.watch} size="chip" />}
  </span>
}

function AltsRow({ alts, detailLabel }: { alts: PropAltChip[], detailLabel?: string }) {
  // Each chip names its own type; only what its extra number means needs saying on screen.
  const shownDetail = detailLabel && alts.some(alt => alt.detail !== null) ? detailLabel : null
  return <div className="prop-row__alts" role="cell">
    <span className="visually-hidden">Goblin / demon</span>
    {shownDetail && <span className="prop-row__alts-label">With {shownDetail}</span>}
    {alts.map((alt, index) => <AltChip key={index} alt={alt} />)}
  </div>
}

function opensRow(event: MouseEvent): boolean {
  if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return false
  return !(event.target instanceof Element && event.target.closest('a, button, summary, [role="button"]'))
}

// Rows after a divider render outside PropRowList's own map, so the save column travels by context.
const WatchableContext = createContext(false)

function PropRowView({ row, columns }: { row: PropRowModel, columns: PropColumn[] }) {
  const navigate = useNavigate()
  const watchable = useContext(WatchableContext)
  const open = (event: MouseEvent) => {
    if (!row.to || !opensRow(event)) return
    row.onOpen?.()
    navigate(row.to, { state: row.linkState })
  }
  const classes = ['prop-row', row.to && 'is-linked', row.dim && 'is-dim', row.validated && 'is-validated'].filter(Boolean).join(' ')
  return <div className={classes} role="row" title={row.title} onClick={open}>
    <div className="prop-row__who" role="cell">
      <span className="prop-row__badge" aria-hidden="true">{row.badge}</span>
      <span className="prop-row__id">
        <span className="prop-row__name">
          {row.to ? <Link to={row.to} state={row.linkState} data-open-key={row.openKey} onClick={row.onOpen}>{row.playerName}</Link> : row.playerName}
          {row.validated && <ValidatedTag />}
          {row.tags}
        </span>
        <small className="prop-row__meta">{row.meta}</small>
      </span>
    </div>
    {columns.map(column => <div key={column.key} role="cell" data-label={column.label}
      className={`prop-row__cell is-${column.key}${column.numeric ? ' is-num' : ''}${(row.cells[column.key] ?? DASH) === DASH ? ' is-missing' : ''}`}>
      {row.cells[column.key] ?? DASH}
    </div>)}
    {watchable && <div className="prop-row__watch" role="cell">{row.watch && <WatchButton line={row.watch} />}</div>}
    {row.alts && row.alts.length > 0 && <AltsRow alts={row.alts} detailLabel={row.altsDetailLabel} />}
    {row.footer && <div className="prop-row__footer" role="cell">{row.footer}</div>}
  </div>
}

// A board adds rows in batches; memoized rows keep each batch from re-rendering the ones before it.
const PropRow = memo(PropRowView)

interface ListProps {
  label: string
  columns: PropColumn[]
  rows: PropRowModel[]
  /** Widest each column after the player gets on desktop, such as `96px 120px 64px`. */
  template: string
  /** A divider and its rows after the main rows, such as lines for review. */
  children?: ReactNode
  /** Forces the save column when the main rows may be empty but rows after a divider can be saved. */
  watchable?: boolean
}

/** The shared prop board: one row per player (or line, on tennis) and the columns the board has, in design order. */
export function PropRowList({ label, columns, rows, template, children, watchable: forceWatchable }: ListProps) {
  // Each width is a ceiling: on a narrow screen the columns shrink and wrap rather than clip or scroll.
  const watchable = forceWatchable ?? rows.some(row => row.watch !== undefined)
  const widths = template.trim().split(/\s+/).map(width => `minmax(0, ${width})`)
  if (watchable) widths.push('40px')
  const style = { '--prop-cols': widths.join(' ') } as CSSProperties
  return <WatchableContext.Provider value={watchable}>
    <div className={`prop-rows${watchable ? ' is-watchable' : ''}`} role="table" aria-label={label} style={style}>
      <div className="prop-rows__head" role="row">
        <span role="columnheader">Player</span>
        {columns.map(column => <span key={column.key} role="columnheader" className={column.numeric ? 'is-num' : undefined}>{column.label}</span>)}
        {watchable && <span role="columnheader"><span className="visually-hidden">Watchlist</span></span>}
      </div>
      {rows.map(row => <PropRow key={row.key} row={row} columns={columns} />)}
      {children}
    </div>
  </WatchableContext.Provider>
}

/** A labelled break inside a list, such as "Lines for review", followed by its own rows. */
export function PropRowDivider({ title, note }: { title: string, note?: string }) {
  return <div className="prop-rows__divider" role="row"><span role="cell"><strong>{title}</strong>{note && <small>{note}</small>}</span></div>
}

export function PropRowsBlock({ rows, columns }: { rows: PropRowModel[], columns: PropColumn[] }) {
  return <>{rows.map(row => <PropRow key={row.key} row={row} columns={columns} />)}</>
}
