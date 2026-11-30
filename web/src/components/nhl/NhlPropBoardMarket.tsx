import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { PropRowList, StandardLine, type PropColumn, type PropRowModel } from '~/components/props/PropRows'
import { attachWatch, startMsOf } from '~/components/watchlist/attachWatch'
import { nhlRowValues } from '~/utils/nhlBoardRows'
import { nhlPuckDropLabel } from '~/utils/nhlGame'
import { nhlMarketLabel } from '~/utils/nhlLineOnly'
import { nhlBoardGameStatus, type NhlBoardMarket, type NhlBoardRow } from '~/utils/nhlPropBoard'
import { nhlPlayerPath } from '~/utils/nhlPlayer'
import { FROM_BOARD } from '~/utils/playerPage'
import { nhlProbabilityCaption } from '~/utils/nhlProjection'

const BASE_COLUMNS: PropColumn[] = [
  { key: 'line', label: 'Standard' },
  { key: 'model', label: 'Model', numeric: true },
  { key: 'gap', label: 'Gap', numeric: true },
]
const P_OVER_COLUMN: PropColumn = { key: 'pOver', label: 'Model P(over)', numeric: true }

function rowModel({ key, game, row }: NhlBoardRow, date: string, market: NhlBoardMarket['market'], now: Date): PropRowModel {
  const values = nhlRowValues(row)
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
    cells: {
      line: <StandardLine line={values.standardLine} />,
      model: <>{values.model}{values.modelNote && <small>{values.modelNote}</small>}</>,
      gap: values.gap,
      pOver: <>{values.pOver}{row.standard !== null && row.standardProbabilityNote && <small>{row.standardProbabilityNote}</small>}</>,
    },
    alts: values.alts,
  }, base, values.standardLine)
}

/** One market's rows, each opening that player's page on this date and market as a board arrival; values stay gray and unranked. */
export default function NhlPropBoardMarket({ group, date }: { group: NhlBoardMarket, date: string }) {
  const label = nhlMarketLabel(group.market)
  const caption = nhlProbabilityCaption(group.market, group.rows.map(entry => entry.row))
  const columns = caption === null ? BASE_COLUMNS : [...BASE_COLUMNS, P_OVER_COLUMN]
  const template = caption === null ? '112px 96px 72px' : '112px 96px 72px 80px'
  const rows = useMemo(() => {
    const now = new Date()
    return group.rows.map(item => rowModel(item, date, group.market, now))
  }, [group, date])
  if (group.rows.length === 0) return <p className="nfl-empty">No {label.toLowerCase()} lines on this date.</p>
  return <section className="nhl-prop-board__rows" aria-label={`${label} lines`}>
    {caption !== null && <p className="nhl-prop-board__caption">{caption}</p>}
    <PropRowList label={`${label} props`} columns={columns} template={template} rows={rows} />
  </section>
}
