import { useEffect, useMemo, useState } from 'react'
import { WatchlistPanel } from '~/components/watchlist/WatchlistPanel'
import { boardLines, payoutOf } from '~/utils/watchlist'
import { useSearchParams } from 'react-router-dom'
import { MarketPills, PropBoardFilters, PropBoardHead } from '~/components/tennis/TennisPropBoardControls'
import { TennisPropTable } from '~/components/tennis/TennisPropTable'
import BoardLegend from '~/components/shared/BoardLegend'
import BoardRecordStrip from '~/components/shared/BoardRecordStrip'
import ErrorState from '~/components/shared/ErrorState'
import TableSkeleton from '~/components/shared/TableSkeleton'
import { useTennisToday } from '~/hooks/useTennisToday'
import { useBestPicks } from '~/hooks/useBestPicks'
import { useModelPropTiers } from '~/hooks/useModelTrackRecord'
import { useDKProps, usePrizePicksProps } from '~/hooks/useProps'
import { recordStatus, tennisBoardRecord } from '~/utils/boardRecord'
import { TZ_LABEL } from '~/utils/format'
import { parsePlayerFilter, visibleMarket, withPropListFilters } from '~/utils/propFilters'
import { propPlayerPath } from '~/utils/tennisPlayerProps'
import { buildTennisPropBoard, filterTennisBoardCategories, lineTypeApplies, moneylineBoardRows, parseTennisContextFilter, tennisBoardPath, tennisPlayerOptions, winASetBoardRows, withTennisContextFilter, type TennisPropSource } from '~/utils/tennisPropBoard'
import './tennis-prop-board.css'
import './nfl-prop-board.css'

export default function TennisPropBoardPage() {
  const [source, setSource] = useState<TennisPropSource>('all')
  const [market, setMarket] = useState<string | null>(null)
  const [showAll, setShowAll] = useState(false)
  const [params, setParams] = useSearchParams()
  const filter = useMemo(() => parseTennisContextFilter(params), [params])
  const effectiveFilter = useMemo(() => lineTypeApplies(source) ? filter : { ...filter, lineType: 'default' as const }, [filter, source])
  const predictions = useTennisToday()
  const bestPicks = useBestPicks()
  const prizePicks = usePrizePicksProps()
  const draftKings = useDKProps()
  const props = useMemo(() => [
    ...(prizePicks.data?.props ?? []),
    ...(draftKings.data?.props ?? []),
    ...moneylineBoardRows(predictions.data?.matches ?? []),
    ...winASetBoardRows(bestPicks.data?.matches ?? []),
  ], [prizePicks.data, draftKings.data, predictions.data, bestPicks.data])
  const categories = useMemo(() => buildTennisPropBoard(props, predictions.data?.matches ?? [], source, effectiveFilter), [props, predictions.data, source, effectiveFilter])
  // Every loaded line from every source, so a saved line is compared with what is posted, not what the filters show.
  const watchBoard = useMemo(() => boardLines(props.flatMap(line => {
    const payout = payoutOf(line.oddsType)
    const value = Number(line.line)
    return payout && line.playerId !== null && line.matchId !== null && line.line !== null && Number.isFinite(value)
      ? [{ sport: 'tennis' as const, market: line.statType, playerId: String(line.playerId), payout, source: line.source, eventId: String(line.matchId), line: value }]
      : []
  })), [props])
  const players = useMemo(() => parsePlayerFilter(params), [params])
  const filtered = useMemo(() => filterTennisBoardCategories(categories, players), [categories, players])
  const playerNames = useMemo(() => tennisPlayerOptions(categories, players), [categories, players])
  const filtering = players.length > 0
  const chosen = categories.find(item => item.market === market) ?? categories.find(item => item.rateable.length > 0) ?? categories[0] ?? null
  const shownMarket = visibleMarket(chosen?.market ?? null, filtered.map(item => ({ market: item.market, count: item.rateable.length + item.other.length })), filtering)
  const category = filtered.find(item => item.market === shownMarket) ?? null
  const noMatches = filtering && filtered.every(item => item.rateable.length + item.other.length === 0)
  const othersLoading = draftKings.isLoading || predictions.isLoading || bestPicks.isLoading
  // PrizePicks lines show as soon as they land; with none to show, the board waits for the rest.
  const loading = prizePicks.isLoading || (categories.length === 0 && othersLoading)
  const allFailed = prizePicks.isError && draftKings.isError
  const propTiers = useModelPropTiers()
  const record = tennisBoardRecord(propTiers.data, recordStatus(propTiers))

  const filterKey = withTennisContextFilter(new URLSearchParams(), effectiveFilter).toString()
  useEffect(() => { setMarket(null) }, [source, filterKey])
  // Markets that arrive later sort in around the open one; holding it keeps the rows being read in place.
  const openMarket = loading ? null : chosen?.market ?? null
  if (othersLoading && market === null && openMarket !== null) setMarket(openMarket)
  if (loading) return <div className="page-shell tennis-prop-board"><div className="page-container is-wide">
    <TableSkeleton label="Loading current tennis prop board..." columns={7} rows={5} rowHeight={108} stackedRowHeight={250} variant="board" />
  </div></div>
  if (allFailed) return <ErrorState error={prizePicks.error ?? draftKings.error} onRetry={() => { void prizePicks.refetch(); void draftKings.refetch() }} />

  return <div className="page-shell tennis-prop-board"><div className="page-container is-wide">
    <PropBoardHead />
    <BoardRecordStrip record={record} />
    {(prizePicks.isError || draftKings.isError || predictions.isError || bestPicks.isError) && <div className="tennis-prop-notice" role="status">Some data could not be loaded. Available current lines are still shown.</div>}
    {othersLoading && <div className="tennis-prop-notice" role="status">Still loading matchups and other sources. Lines loaded so far are shown.</div>}
    {category && <MarketPills categories={filtered} selected={category.market} onSelect={setMarket} />}
    <PropBoardFilters source={source} filter={filter} players={players} playerNames={playerNames} onSource={setSource}
      onFilter={value => setParams(withTennisContextFilter(params, value), { replace: true })}
      onPlayers={value => setParams(withPropListFilters(params, { player: value }), { replace: true })} />
    <BoardLegend lead="Reference only unless tagged Validated.">Gaps are projection minus line. Model P(over) sits beside the break-even (BE) that line's payout needs. Validated lines come first; the rest follow start time, then player name, and are not ranked, except Win a set, which is listed by probability. Lines for review have missing, stale, ungraded or thin data. Open a row for the player's recent matches, projection inputs and quality notes. Start times are {TZ_LABEL}.</BoardLegend>
    <div className="board-watch">
      <div>
        {noMatches ? <div className="tennis-prop-empty-state">No lines for these players. Try a different source, tour, surface, format or line type.</div> : category ? <section className="tennis-prop-board__rows" aria-label={`${category.label} prop lines`}>
          <div className="tennis-prop-availability">
            <p role="status">Rated lines: {category.rateable.length}. Lines for review: {category.other.length}{category.other.length > 0 ? showAll ? ' (shown).' : ' (hidden).' : '.'}</p>
            {category.other.length > 0 && <button type="button" className="tennis-prop-text-action" aria-expanded={showAll} aria-controls="tennis-prop-lines" onClick={() => setShowAll(!showAll)}>{showAll ? 'Hide lines for review' : 'Show lines for review'} ({category.other.length})</button>}
          </div>
          <TennisPropTable linkMatch category={category} pathFor={row => propPlayerPath(row, predictions.data?.matches ?? [])} from={tennisBoardPath(players, effectiveFilter)}
            rateable={category.rateable.map(row => ({ row, rated: true }))}
            other={showAll ? category.other.map(row => ({ row, rated: false })) : []} />
        </section> : <div className="tennis-prop-empty-state">No tennis prop lines are available for these filters. Try a different source, tour, surface, format or line type.</div>}
      </div>
      <WatchlistPanel sport="tennis" board={watchBoard} />
    </div>
  </div></div>
}
