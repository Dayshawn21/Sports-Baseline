import type { NflSeasonWeek } from '~/types/nfl'
import { nflPlayerMarketLink } from '~/utils/nflPlayer'
import { LastFiveBars, PropRowList, StandardLine, type PropColumn, type PropRowModel } from '~/components/props/PropRows'
import { useNflLineOnlyProps } from '~/hooks/useNfl'
import { marketLabel } from '~/utils/nflLabels'
import { lineOnlyGroups, type NflLineOnlyGroup, type NflLineOnlyRow } from '~/utils/nflLineOnly'
import type { NflPositionFilter } from '~/utils/nflPositions'
import { gamePropRowMatches, type GamePropFilter } from '~/utils/propFilters'
import { DASH, lastFive, splitStandardLine } from '~/utils/propRows'
import './nfl-prop-table.css'

const COLUMNS: PropColumn[] = [
  { key: 'line', label: 'Standard' },
  { key: 'last5', label: 'Last 5' },
  { key: 'record', label: 'Record', numeric: true },
]

function rowModel(row: NflLineOnlyRow, market: string, week: NflSeasonWeek | null): PropRowModel {
  const { standard, alts } = splitStandardLine(row.rungs)
  const values = row.recent.flatMap(game => game.value === null ? [] : [game.value])
  return {
    key: String(row.playerId),
    playerName: row.playerName,
    to: nflPlayerMarketLink(row.playerId, market, week),
    badge: row.team ?? row.position ?? '--',
    meta: `${row.position ?? '--'} · ${marketLabel(market)}`,
    cells: {
      line: <StandardLine line={standard ? String(standard.line) : null} />,
      last5: <LastFiveBars lastFive={lastFive(values, standard?.line ?? null)} />,
      record: row.count ? `over ${row.overCount} of ${row.count}` : DASH,
    },
    alts: alts.map(rung => ({ line: String(rung.line), type: rung.oddsType, detail: null })),
  }
}

export function NflLineOnlyTable({ group, week = null }: { group: NflLineOnlyGroup, week?: NflSeasonWeek | null }) {
  return <PropRowList label={`${marketLabel(group.market)} lines`} columns={COLUMNS} template="112px 112px 112px"
    rows={group.rows.map(row => rowModel(row, group.market, week))} />
}

/** Item 35: stored line-only markets with recent results. Display only: no projection, edge, rank, drawer or signal color. */
export function NflLineOnlyProps({ game, position, week, filter }: {
  game: { gameId: number, awayTeam: string, homeTeam: string }, position: NflPositionFilter, week: NflSeasonWeek, filter: GamePropFilter,
}) {
  const query = useNflLineOnlyProps(game.gameId)
  const groups = query.data ? lineOnlyGroups(query.data.lines, position) : []
  const shown = groups.map(group => ({ ...group, rows: group.rows.filter(row => gamePropRowMatches(row, game, filter)) })).filter(group => group.rows.length > 0)
  if (query.isSuccess && groups.length === 0) return null
  return <details className="nfl-line-only" aria-label="Other markets">
    <summary><span>Other markets{query.isSuccess ? ` · ${shown.length}` : ''}</span><small>Recent results only · no model comparison</small></summary>
    <div className="nfl-line-only__body">
    {query.isLoading && <p className="nfl-line-only__status">Loading other lines...</p>}
    {query.isError && <p className="nfl-line-only__status">Other lines could not load.</p>}
    {groups.length > 0 && shown.length === 0 && <p className="nfl-line-only__status">No other markets match these filters.</p>}
    {shown.map(group => <div key={group.market} className="nfl-line-only__market">
      <h4>{marketLabel(group.market)}</h4>
      <NflLineOnlyTable group={group} week={week} />
    </div>)}
    </div>
  </details>
}
