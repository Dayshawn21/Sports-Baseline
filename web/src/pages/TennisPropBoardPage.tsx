import { Select } from 'antd'
import { useMemo } from 'react'
import { useSearchParams } from 'react-router-dom'
import { MarketChips } from '~/components/props/MarketChips'
import BoardFilterBar from '~/components/shared/BoardFilterBar'
import BoardLegend from '~/components/shared/BoardLegend'
import BoardRecordStrip from '~/components/shared/BoardRecordStrip'
import ErrorState from '~/components/shared/ErrorState'
import PageHead from '~/components/shared/PageHead'
import TableSkeleton from '~/components/shared/TableSkeleton'
import TennisPropBoardMarket from '~/components/tennis/TennisPropBoardMarket'
import { WatchlistPanel } from '~/components/watchlist/WatchlistPanel'
import { useBoardFilters } from '~/hooks/useBoardFilters'
import { useModelPropTiers } from '~/hooks/useModelTrackRecord'
import { useTennisPropBoard } from '~/hooks/useProps'
import { recordStatus, tennisBoardRecord } from '~/utils/boardRecord'
import { TZ_LABEL } from '~/utils/format'
import { boardPlayerOptions, filterBoardMarkets, isFiltering, visibleMarket } from '~/utils/propFilters'
import { ROW_STEP, withRowLimit } from '~/utils/rowLimit'
import { isContextFiltering, parseTennisContextFilter, TENNIS_BEST_OF_FILTERS, TENNIS_SURFACE_FILTERS, TENNIS_TOUR_FILTERS, withTennisContextFilter, type TennisContextFilter } from '~/utils/tennisPropBoard'
import { tennisBoardGames, tennisBoardMarket, tennisBoardReturnPath, tennisPropRows } from '~/utils/tennisPropRows'
import { boardLines, payoutOf } from '~/utils/watchlist'
import './tennis-prop-board.css'
import './nfl-prop-board.css'

export default function TennisPropBoardPage() {
  const [params, setParams] = useSearchParams()
  const board = useTennisPropBoard()
  const context = useMemo(() => parseTennisContextFilter(params), [params])
  const games = useMemo(() => tennisBoardGames(board.data?.matches ?? []), [board.data])
  const all = useMemo(() => tennisPropRows(board.data?.props ?? [], board.data?.matches ?? []), [board.data])
  const inContext = useMemo(() => tennisPropRows(board.data?.props ?? [], board.data?.matches ?? [], context), [board.data, context])
  // Markets the tour, surface or format filter emptied stay as muted chips.
  const groups = useMemo(() => all.map(group => inContext.find(item => item.market === group.market) ?? { ...group, rows: [], rated: 0 }), [all, inContext])
  // Every posted line, so a saved line is compared with the board and not with what the filters show.
  const watchBoard = useMemo(() => boardLines((board.data?.props ?? []).flatMap(line => {
    const payout = payoutOf(line.oddsType)
    const value = Number(line.line)
    return payout && line.playerId !== null && line.matchId !== null && line.line !== null && Number.isFinite(value)
      ? [{ sport: 'tennis' as const, market: line.statType, playerId: String(line.playerId), payout, source: line.source, eventId: String(line.matchId), line: value }]
      : []
  })), [board.data])
  const { filter, onPlayers, onTeam, onGames } = useBoardFilters(games)
  const filtered = useMemo(() => filterBoardMarkets(groups, filter), [groups, filter])
  const players = useMemo(() => boardPlayerOptions(groups, filter), [groups, filter])
  const filtering = isFiltering(filter) || isContextFiltering(context)
  const shownMarket = visibleMarket(tennisBoardMarket(params.get('market'), all), filtered.map(item => ({ market: item.market, count: item.rows.length })), filtering)
  const group = filtered.find(item => item.market === shownMarket) ?? null
  const propTiers = useModelPropTiers()
  const record = tennisBoardRecord(propTiers.data, recordStatus(propTiers))

  if (board.isLoading) return <div className="page-shell tennis-prop-board"><div className="page-container is-wide">
    <TableSkeleton label="Loading current tennis prop board..." columns={6} rows={5} rowHeight={103} stackedRowHeight={165} variant="board" />
  </div></div>
  if (!board.data) return <ErrorState error={board.error} onRetry={() => void board.refetch()} />

  const selectMarket = (value: string) => {
    const next = new URLSearchParams(params)
    next.set('market', value)
    setParams(withRowLimit(next, ROW_STEP))
  }
  const onContext = (patch: Partial<TennisContextFilter>) => setParams(withTennisContextFilter(params, { ...context, ...patch }), { replace: true })
  return <div className="page-shell tennis-prop-board"><div className="page-container is-wide">
    <PageHead title="Tennis props" meta="Lines fetched in the last 24 hours" />
    <BoardRecordStrip record={record} />
    {all.length > 0 && <>
      <MarketChips chips={filtered.map(item => ({ value: item.market, label: item.label, count: item.rows.length }))} selected={shownMarket} onSelect={selectMarket} />
      <BoardFilterBar versus games={games} playerNames={players} filter={filter} onPlayers={onPlayers} onTeam={onTeam} onGames={onGames}>
        <Select aria-label="Tour" options={TENNIS_TOUR_FILTERS} value={context.tour} onChange={tour => onContext({ tour })} />
        <Select aria-label="Surface" options={TENNIS_SURFACE_FILTERS} value={context.surface} onChange={surface => onContext({ surface })} />
        <Select aria-label="Format" options={TENNIS_BEST_OF_FILTERS} value={context.bestOf} onChange={bestOf => onContext({ bestOf })} />
      </BoardFilterBar>
    </>}
    <BoardLegend lead="Reference only unless tagged Validated.">PrizePicks lines beside the model's projection and its gap to the standard line (projection minus line). "Needs" is the break-even that payout takes. Goblin and demon lines sit under each player with their own model P(over). Validated lines come first, largest margin first; then players with a standard line; rows then follow start time and player name, and are not ranked. Players for review have missing, stale, ungraded or thin data. Start times are {TZ_LABEL}.</BoardLegend>
    <div className="board-watch">
      <div>
        {all.length === 0 ? <div className="tennis-prop-empty-state">No tennis prop lines were fetched in the last 24 hours.</div>
          : !group || group.rows.length === 0 ? <div className="tennis-prop-empty-state">No lines match these filters. Choose another player, match, tour, surface or format.</div>
            : <TennisPropBoardMarket key={group.market} group={group} matches={board.data.matches} from={tennisBoardReturnPath(params)} />}
      </div>
      <WatchlistPanel sport="tennis" board={watchBoard} />
    </div>
  </div></div>
}
