import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { PropRowList, StandardLine, type PropColumn, type PropRowModel } from '~/components/props/PropRows'
import { PropRowPager } from '~/components/props/PropRowPager'
import { useRowLimit } from '~/hooks/useRowLimit'
import { attachWatch, startMsOf } from '~/components/watchlist/attachWatch'
import { nhlRowValues, sharedModelNotes } from '~/utils/nhlBoardRows'
import { nhlPuckDropLabel } from '~/utils/nhlGame'
import { nhlMarketLabel } from '~/utils/nhlLineOnly'
import { nhlBoardGameStatus, type NhlBoardMarket, type NhlBoardRow } from '~/utils/nhlPropBoard'
import { nhlPlayerPath } from '~/utils/nhlPlayer'
import { FROM_BOARD } from '~/utils/playerPage'
import { nhlProbabilityCaption } from '~/utils/nhlProjection'
import { shownRowCount } from '~/utils/rowLimit'

const BASE_COLUMNS: PropColumn[] = [
  { key: 'line', label: 'Standard' },
  { key: 'model', label: 'Model', numeric: true },
  { key: 'gap', label: 'Gap', numeric: true },
]
const P_OVER_COLUMN: PropColumn = { key: 'pOver', label: 'Model P(over)', numeric: true }

function rowModel({ key, game, row, picks }: NhlBoardRow, date: string, market: NhlBoardMarket['market'], now: Date, sharedNotes: string[]): PropRowModel {
  const values = nhlRowValues(row, picks)
  const ownNotes = row.projection.value === null ? values.modelNotes : values.modelNotes.filter(note => !sharedNotes.includes(note))
  const status = nhlBoardGameStatus(game, now)
  const to = nhlPlayerPath(row.playerId, { date, market })
  const base = { sport: 'nhl' as const, market, marketLabel: nhlMarketLabel(market), playerId: String(row.playerId), playerName: row.playerName,
    eventId: String(game.gameId), matchup: `${game.awayTeam} @ ${game.homeTeam}`, startMs: startMsOf(game.startUtc), path: to }
  return attachWatch({
    key,
    playerName: row.playerName,
    to,
    linkState: FROM_BOARD,
    badge: row.team ?? '--',
    meta: <>{row.position ? `${row.position} · ` : ''}<Link to={`/nhl/game/${game.gameId}`}>{game.awayTeam} @ {game.homeTeam}</Link>
      {` · ${nhlPuckDropLabel(game.startUtc)}`}{status ? ` · ${status}` : ''}</>,
    // The row's own number is the standard line, so only a standard pick may tag the whole row.
    validated: values.standardPick !== null,
    cells: {
      line: values.standardPick === null ? <StandardLine line={values.standardLine} />
        : <><StandardLine line={values.standardLine} /><small><span className="prop-line-pick">{values.standardPick.side} {values.standardPick.detail}</span></small></>,
      model: ownNotes.length > 0 ? <>{values.model}<small>{ownNotes.join(' · ')}</small></> : values.model,
      gap: values.gap,
      pOver: row.standard !== null && row.standardProbabilityNote ? <>{values.pOver}<small>{row.standardProbabilityNote}</small></> : values.pOver,
    },
    alts: values.alts,
  }, base, values.standardLine)
}

/** One market's rows, each opening that player's page on this date and market as a board arrival. Only an adopted line is green and ranked. */
export default function NhlPropBoardMarket({ group, date }: { group: NhlBoardMarket, date: string }) {
  const [limit, setLimit] = useRowLimit()
  const label = nhlMarketLabel(group.market)
  const caption = nhlProbabilityCaption(group.market, group.rows.map(entry => entry.row), group.rows.some(entry => entry.picks.length > 0))
  const columns = caption === null ? BASE_COLUMNS : [...BASE_COLUMNS, P_OVER_COLUMN]
  const template = caption === null ? '88px 112px 72px' : '88px 112px 72px 96px'
  const sharedNotes = useMemo(() => sharedModelNotes(group.rows.map(({ row }) => row.projection)), [group])
  const shown = shownRowCount(limit, group.rows.length)
  const rows = useMemo(() => {
    const now = new Date()
    return group.rows.slice(0, shown).map(item => rowModel(item, date, group.market, now, sharedNotes))
  }, [group, shown, date, sharedNotes])
  if (group.rows.length === 0) return <p className="nfl-empty">No {label.toLowerCase()} lines on this date.</p>
  return <section className="nhl-prop-board__rows" aria-label={`${label} lines`}>
    {sharedNotes.length > 0 && <p className="nhl-prop-board__caption">Every projection here: {sharedNotes.join(' · ')}.</p>}
    {caption !== null && <p className="nhl-prop-board__caption">{caption}</p>}
    <PropRowList label={`${label} props`} columns={columns} template={template} rows={rows}>
      <PropRowPager limit={limit} total={group.rows.length} onLimit={setLimit} />
    </PropRowList>
  </section>
}
