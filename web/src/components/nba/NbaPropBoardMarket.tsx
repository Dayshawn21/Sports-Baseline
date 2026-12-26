import { useCallback, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { NbaInjuryTag } from '~/components/nba/NbaInjury'
import { LastFiveBars, PropRowList, PropRowDivider, PropRowsBlock, StandardLine, type PropColumn, type PropRowModel } from '~/components/props/PropRows'
import { PropRowPager } from '~/components/props/PropRowPager'
import { useRowBatches } from '~/hooks/useRowBatches'
import { useRowLimit } from '~/hooks/useRowLimit'
import { attachWatch, startMsOf } from '~/components/watchlist/attachWatch'
import { nbaLineOnlyValues, nbaModelledValues, type NbaRowValues } from '~/utils/nbaBoardRows'
import { nbaInjuryFreshness } from '~/utils/nbaInjuries'
import { nbaMarketLabel } from '~/utils/nbaLineOnly'
import { nbaPlayerPath } from '~/utils/nbaPlayer'
import { P_OVER_NOT_FITTED_NOTE, pOverNotFitted } from '~/utils/nbaProps'
import { nbaBoardGameLabels, type NbaBoardMarket, type NbaBoardRow } from '~/utils/nbaPropBoard'
import { FROM_BOARD } from '~/utils/playerPage'
import { splitRowLimit } from '~/utils/rowBatches'
import { shownRowCount } from '~/utils/rowLimit'
import './nba-prop-table.css'

const COLUMNS: PropColumn[] = [
  { key: 'line', label: 'Standard' },
  { key: 'last5', label: 'Last 5' },
  { key: 'model', label: 'Model', numeric: true },
  { key: 'gap', label: 'Gap', numeric: true },
  { key: 'pOver', label: 'Model P(over)', numeric: true },
]
const TEMPLATE = '88px 96px 64px 64px 96px'

function rowModel(item: NbaBoardRow, values: NbaRowValues, to: string, market: string, now: Date): PropRowModel {
  const { row, game } = item
  const { tip, status } = nbaBoardGameLabels(game, now)
  const freshness = nbaInjuryFreshness(game.injuryReport, game.startUtc, now)
  const flagText = item.kind === 'modelled' ? item.row.flagText : null
  const matchup = `${game.awayTeam} @ ${game.homeTeam}`
  const base = { sport: 'nba' as const, market, marketLabel: nbaMarketLabel(market), playerId: String(row.playerId), playerName: row.playerName,
    eventId: String(game.gameId), matchup, startMs: startMsOf(game.startUtc), path: to }
  return attachWatch({
    key: item.key,
    playerName: row.playerName,
    to,
    linkState: FROM_BOARD,
    badge: row.team ?? '--',
    tags: <NbaInjuryTag injury={row.injury} freshness={freshness} />,
    meta: <>{row.position ? `${row.position} · ` : ''}<Link to={`/nba/game/${game.gameId}`}>{game.awayTeam} @ {game.homeTeam}</Link>
      {` · ${tip}`}{status ? ` · ${status}` : ''}</>,
    cells: {
      line: <StandardLine line={values.standardLine} />,
      last5: <LastFiveBars lastFive={values.lastFive} />,
      model: values.model,
      gap: values.gap,
      pOver: values.pOver,
    },
    alts: values.alts,
    altsDetailLabel: 'model P(over)',
    footer: flagText,
    dim: item.kind === 'line-only',
  }, base, values.standardLine)
}

/** A row opens the player page on this market and date, marked as a board arrival so the page can return here. */
export default function NbaPropBoardMarket({ group, date }: { group: NbaBoardMarket, date: string }) {
  const modelled = group.rows.filter(item => item.kind === 'modelled')
  const lineOnly = group.rows.filter(item => item.kind === 'line-only')
  const [lineOnlyToggled, setLineOnlyOpen] = useState(false)
  // With no modelled rows (a market without a model, or a filter that leaves none) the line-only rows are the board.
  const lineOnlyOpen = modelled.length === 0 || lineOnlyToggled
  // Stable across row batches so memoized rows skip re-rendering; a new group (filters) still refreshes the clock.
  const now = useMemo(() => new Date(), [group])
  const pathFor = useCallback((playerId: number) => nbaPlayerPath(playerId, { date, market: group.market }), [date, group.market])
  const [modelledModels, lineOnlyModels] = useMemo(() => {
    const build = (item: NbaBoardRow) => rowModel(item,
      item.kind === 'modelled' ? nbaModelledValues(item.row) : nbaLineOnlyValues(item.row), pathFor(item.row.playerId), group.market, now)
    return [group.rows.filter(item => item.kind === 'modelled').map(build), group.rows.filter(item => item.kind === 'line-only').map(build)]
  }, [group, now, pathFor])
  const [limit, setLimit] = useRowLimit()
  const modelledCount = shownRowCount(limit, modelled.length)
  // Line-only rows opened under modelled ones show in full; as the whole board they follow the limit.
  const lineOnlyCount = !lineOnlyOpen ? 0 : modelled.length > 0 ? lineOnly.length : shownRowCount(limit, lineOnly.length)
  const [modelledShown, lineOnlyShown] = splitRowLimit(useRowBatches(modelledCount + lineOnlyCount), modelledCount)
  const label = nbaMarketLabel(group.market)
  if (group.rows.length === 0) return <p className="nfl-empty">No {label.toLowerCase()} lines on this date.</p>
  return <section className="nba-prop-board__rows" aria-label={`${label} lines`}>
    {pOverNotFitted(modelled.map(item => item.row)) && <p className="nba-prop-table__note-line">{P_OVER_NOT_FITTED_NOTE}</p>}
    <PropRowList label={`${label} props`} columns={COLUMNS} template={TEMPLATE} rows={modelledModels.slice(0, modelledShown)} watchable>
      {modelled.length > 0 && <PropRowPager limit={limit} total={modelled.length} onLimit={setLimit} />}
      {lineOnly.length > 0 && modelled.length > 0 && <button type="button" className="prop-rows__more" aria-expanded={lineOnlyOpen}
        onClick={() => setLineOnlyOpen(open => !open)}>
        {lineOnly.length} line-only {lineOnly.length === 1 ? 'player' : 'players'} (no projection) {lineOnlyOpen ? '▴' : '▾'}
      </button>}
      {lineOnlyOpen && lineOnly.length > 0 && <>
        {modelled.length > 0 && <PropRowDivider title="Line only" note="No projection for these players: lines and recent games only." />}
        <PropRowsBlock rows={lineOnlyModels.slice(0, lineOnlyShown)} columns={COLUMNS} />
        {modelled.length === 0 && <PropRowPager limit={limit} total={lineOnly.length} onLimit={setLimit} />}
      </>}
    </PropRowList>
  </section>
}
