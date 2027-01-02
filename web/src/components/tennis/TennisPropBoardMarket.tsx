import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { PropRowDivider, PropRowList, PropRowsBlock, StandardLine, type PropColumn, type PropRowModel } from '~/components/props/PropRows'
import { PropRowPager } from '~/components/props/PropRowPager'
import { TennisPropReasons } from '~/components/tennis/TennisPropReasons'
import { attachWatch, startMsOf } from '~/components/watchlist/attachWatch'
import { useRowLimit } from '~/hooks/useRowLimit'
import type { TennisBoardMatch } from '~/types/tennis'
import { shownRowCount } from '~/utils/rowLimit'
import { dayClockLocal } from '~/utils/slatePeriod'
import { propMatchPath } from '~/utils/tennisMatchView'
import { propPlayerPath } from '~/utils/tennisPlayerProps'
import type { TennisBoardLine } from '~/utils/tennisPropBoard'
import { playerInitials, propCard } from '~/utils/tennisPropCards'
import { hasReasons } from '~/utils/tennisPropReasons'
import { tennisRowValues, type TennisPropMarket, type TennisPropRow } from '~/utils/tennisPropRows'
import { tourTone } from '~/utils/tennisSlate'
import './tennis-slate.css'
import './tennis-prop-table.css'

const COLUMNS: PropColumn[] = [
  { key: 'line', label: 'Standard' },
  { key: 'model', label: 'Model', numeric: true },
  { key: 'gap', label: 'Gap', numeric: true },
  { key: 'pOver', label: 'Model P(over)', numeric: true },
]
const TEMPLATE = '112px 128px 72px 112px'
const REVIEW_NOTE = 'Not rated: every line here has missing, stale, ungraded, unsupported or thin-sample data.'

function rowMeta(line: TennisBoardLine): ReactNode {
  const startMs = startMsOf(line.startTime)
  const start = startMs === null ? 'Start time unavailable' : dayClockLocal(startMs)
  const matchPath = propMatchPath(line)
  if (matchPath === null || !line.matchup) return `Match unavailable · ${start}`
  // The row already names the player, so the link names only the opponent.
  const ownName = `${line.playerName} vs `
  const match = line.matchup.startsWith(ownName) ? `vs ${line.matchup.slice(ownName.length)}` : line.matchup
  return <><Link to={matchPath}>{match}</Link>{line.tournament && ` · ${line.tournament}`}{` · ${start}`}</>
}

interface RowContext {
  label: string
  matches: TennisBoardMatch[]
  from: string
  open: boolean
  onToggle: () => void
}

function rowModel(item: TennisPropRow, { label, matches, from, open, onToggle }: RowContext): PropRowModel {
  const { main } = item
  const card = propCard(main)
  const values = tennisRowValues(item)
  const tone = tourTone(card.tour, card.tour)
  const to = propPlayerPath(main, matches)
  const panelId = `tennis-board-reasons-${main.id}`
  const notes = card.flags.length
  const model: PropRowModel = {
    key: item.key,
    playerName: item.row.playerName,
    to,
    linkState: { from },
    badge: playerInitials(item.row.playerName),
    meta: rowMeta(main),
    tags: tone && <span className={`tennis-tour-tag is-${tone}`}>{card.tour}</span>,
    // The row's own number is the standard line, so only a standard pick may tag the whole row.
    validated: values.standardPick !== null,
    dim: !item.rated,
    cells: {
      line: <><StandardLine line={values.standardLine} />
        {values.standardPick && <small><span className="prop-line-pick">{values.standardPick.side} {values.standardPick.detail}</span></small>}</>,
      model: <span title={notes > 0 ? card.flags.join(' · ') : undefined}>{values.model}
        <small>{card.sampleText}{notes > 0 && ` · ${notes} ${notes === 1 ? 'note' : 'notes'}`}</small></span>,
      gap: values.gap,
      pOver: values.pOver === null ? null : <>{values.pOver}{values.breakEven && <small>{values.breakEven}</small>}</>,
    },
    alts: values.alts,
    altsDetailLabel: 'model P(over)',
    footer: hasReasons(main) && <>
      <button type="button" className="tennis-prop-text-action" onClick={onToggle} aria-expanded={open} aria-controls={open ? panelId : undefined}
        aria-label={`${open ? 'Hide' : 'Show'} projection details for ${item.row.playerName}'s ${label.toLowerCase()} ${card.valueText}`}>
        {open ? 'Hide projection details' : `Projection details ${card.valueText}`}
      </button>
      {open && <div id={panelId} className="tennis-prop-reasons-panel"><TennisPropReasons row={main} /></div>}
    </>,
  }
  if (main.playerId === null) return model
  return attachWatch(model, {
    sport: 'tennis', market: main.statType, marketLabel: label, playerId: String(main.playerId), playerName: item.row.playerName,
    source: main.source, eventId: main.matchId === null ? null : String(main.matchId), matchup: main.matchup,
    startMs: startMsOf(main.startTime), path: to,
  }, values.standardLine)
}

/** One market's players, each opening that player's page on this market. Only a validated line is green and ranked. */
export default function TennisPropBoardMarket({ group, matches, from }: { group: TennisPropMarket, matches: TennisBoardMatch[], from: string }) {
  const [limit, setLimit] = useRowLimit()
  const [reviewToggled, setReviewOpen] = useState(false)
  const [openKeys, setOpenKeys] = useState<ReadonlySet<string>>(new Set())
  const [rated, review] = useMemo(() => [group.rows.filter(row => row.rated), group.rows.filter(row => !row.rated)], [group])
  // With nothing rated, the rows for review are the board.
  const reviewOpen = rated.length === 0 || reviewToggled
  const model = (item: TennisPropRow) => rowModel(item, {
    label: group.label, matches, from, open: openKeys.has(item.key),
    onToggle: () => setOpenKeys(keys => {
      const next = new Set(keys)
      if (!next.delete(item.key)) next.add(item.key)
      return next
    }),
  })
  const reviewShown = rated.length > 0 ? review.length : shownRowCount(limit, review.length)
  return <section className="tennis-prop-board__rows" aria-label={`${group.label} prop lines`}>
    <PropRowList label={`${group.label} props`} columns={COLUMNS} template={TEMPLATE} rows={rated.slice(0, shownRowCount(limit, rated.length)).map(model)} watchable>
      {rated.length > 0 && <PropRowPager limit={limit} total={rated.length} onLimit={setLimit} />}
      {rated.length > 0 && review.length > 0 && <button type="button" className="prop-rows__more" aria-expanded={reviewOpen} onClick={() => setReviewOpen(open => !open)}>
        {review.length} {review.length === 1 ? 'player' : 'players'} for review (not rated) {reviewOpen ? '▴' : '▾'}
      </button>}
      {reviewOpen && review.length > 0 && <>
        <PropRowDivider title="For review" note={REVIEW_NOTE} />
        <PropRowsBlock columns={COLUMNS} rows={review.slice(0, reviewShown).map(model)} />
        {rated.length === 0 && <PropRowPager limit={limit} total={review.length} onLimit={setLimit} />}
      </>}
    </PropRowList>
  </section>
}
