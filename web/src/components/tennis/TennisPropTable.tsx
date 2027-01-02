import { useState } from 'react'
import { PropRowDivider, PropRowList, PropRowsBlock, type PropColumn, type PropRowModel } from '~/components/props/PropRows'
import { TennisPropReasons } from '~/components/tennis/TennisPropReasons'
import { startMsOf } from '~/components/watchlist/attachWatch'
import type { TennisBoardCategory, TennisBoardLine } from '~/utils/tennisPropBoard'
import { pickClass, playerInitials, propCard } from '~/utils/tennisPropCards'
import { hasReasons } from '~/utils/tennisPropReasons'
import { tourTone } from '~/utils/tennisSlate'
import { dayClockLocal } from '~/utils/slatePeriod'
import { DASH, dash } from '~/utils/propRows'
import type { WatchDraft } from '~/utils/watchlist'
import '~/components/tennis/tennis-slate.css'
import './tennis-prop-table.css'

const OTHER_LINES_NOTE = "Not rated. These are unpriced, ungraded, or have missing, stale, unsupported or thin-sample data. Open the player for each line's context."

/** Tennis lines are gray and unranked unless adopted (48f, 48g): a row is rated or for review, never numbered. */
export interface TennisPropTableRow {
  row: TennisBoardLine
  rated: boolean
}

const COLUMNS: PropColumn[] = [
  { key: 'line', label: 'Line' },
  { key: 'model', label: 'Model', numeric: true },
  { key: 'gap', label: 'Gap', numeric: true },
  { key: 'hit', label: 'Model P(over) / BE' },
  { key: 'ev', label: 'EV', numeric: true },
  { key: 'trust', label: 'Trust' },
]
const TEMPLATE = '160px 56px 56px 176px 64px 100px'

/** A tennis row is one line already, so its draft is that line, with its source; a payout type the store does not know is not saved. */
function watchDraft(row: TennisBoardLine, playerName: string, label: string, path: string | null): WatchDraft | null {
  const payout = row.oddsType ?? 'standard'
  const line = Number(row.line)
  if ((payout !== 'standard' && payout !== 'goblin' && payout !== 'demon') || !Number.isFinite(line) || row.playerId === null) return null
  return {
    sport: 'tennis', market: row.statType, marketLabel: label, playerId: String(row.playerId), playerName, line, payout,
    source: row.source, eventId: row.matchId === null ? null : String(row.matchId), matchup: row.matchup,
    startMs: startMsOf(row.startTime), path,
  }
}

interface RowInput {
  item: TennisPropTableRow
  path: string | null
  from: string
  label: string
  reasons: { open: boolean, panelId: string, onToggle: () => void } | null
}

/**
 * One row per line, in the board's order (48g): adopted lines first, by margin. Only an adopted line shows
 * a side in green with the VALIDATED tag; every other side, EV and trust label stays gray.
 */
function rowModel({ item: { row, rated }, path, from, label, reasons }: RowInput): PropRowModel {
  const card = propCard(row)
  const startMs = startMsOf(row.startTime)
  const tone = tourTone(card.tour, card.tour)
  const market = row.statType.replaceAll('_', ' ')
  const payout = card.payoutTier ? ` · ${card.payoutTier}` : ''
  return {
    key: card.key,
    playerName: card.playerName,
    to: path,
    linkState: { from },
    badge: playerInitials(card.playerName),
    meta: `${card.meta || 'Match unavailable'} · ${startMs === null ? card.startText : dayClockLocal(startMs)}`,
    tags: tone && <span className={`tennis-tour-tag is-${tone}`}>{card.tour}</span>,
    validated: card.adopted,
    dim: !rated,
    watch: watchDraft(row, card.playerName, label, path),
    cells: {
      line: <span className="prop-line">
        <span className={pickClass('tennis-pick', card)}>{card.pickLabel}</span>
        <b>{card.valueText}</b>
        <small>{card.valueLabel} · {card.source}{payout}</small>
      </span>,
      model: dash(card.projectionText),
      gap: dash(card.gapText),
      hit: <>{card.hitPct == null ? dash(null) : `${card.hitPct.toFixed(0)}%`}
        <small>{card.breakEvenLabel ?? `Break-even ${DASH}`}</small>
        {card.marginText && <small className="tennis-margin is-validated">{card.marginText}</small>}
      </>,
      ev: dash(card.evText),
      trust: <span title={card.flags.length ? card.flags.join(' · ') : 'No quality notes'}>
        {card.trust}<small>{card.sampleText}{card.flags.length > 0 && ` · ${card.flags.length} ${card.flags.length === 1 ? 'note' : 'notes'}`}</small>
      </span>,
    },
    footer: reasons && <>
      <button type="button" className="tennis-prop-text-action" onClick={reasons.onToggle}
        aria-expanded={reasons.open} aria-controls={reasons.open ? reasons.panelId : undefined}
        aria-label={`${reasons.open ? 'Hide' : 'Show'} projection details for ${card.playerName}'s ${market} ${card.valueText}`}>
        {reasons.open ? 'Hide projection details' : 'Projection details'}
      </button>
      {reasons.open && <div id={reasons.panelId} className="tennis-prop-reasons-panel"><TennisPropReasons row={row} /></div>}
    </>,
  }
}

interface Props {
  tableId?: string
  category: TennisBoardCategory
  rateable: TennisPropTableRow[]
  other: TennisPropTableRow[]
  /** Where a row opens; null leaves it unlinked. */
  pathFor: (row: TennisBoardLine) => string | null
  /** The page the rows are on, so the player page can link back. */
  from: string
}

/** One market's tennis lines in board order: rated lines, then lines for review. */
export function TennisPropTable({ category, rateable, other, pathFor, from, tableId = 'tennis-prop-lines' }: Props) {
  // Open panels belong to one market, so switching markets closes them.
  const [open, setOpen] = useState<{ market: string, keys: ReadonlySet<string> }>({ market: category.market, keys: new Set() })
  const openKeys = open.market === category.market ? open.keys : new Set<string>()
  const toggle = (key: string) => {
    const keys = new Set(openKeys)
    if (!keys.delete(key)) keys.add(key)
    setOpen({ market: category.market, keys })
  }
  const model = (item: TennisPropTableRow) => {
    const key = `${item.row.source}-${item.row.id}`
    const reasons = hasReasons(item.row)
      ? { open: openKeys.has(key), panelId: `${tableId}-reasons-${item.row.id}`, onToggle: () => toggle(key) }
      : null
    return rowModel({ item, path: pathFor(item.row), from, label: category.label, reasons })
  }
  return <div id={tableId} className="tennis-prop-rows">
    <PropRowList label={`${category.label} lines`} columns={COLUMNS} template={TEMPLATE} rows={rateable.map(model)} watchable>
      {other.length > 0 && <>
        <PropRowDivider title="Lines for review" note={OTHER_LINES_NOTE} />
        <PropRowsBlock columns={COLUMNS} rows={other.map(model)} />
      </>}
    </PropRowList>
  </div>
}
