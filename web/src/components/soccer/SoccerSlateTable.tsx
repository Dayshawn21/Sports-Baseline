import type { MouseEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import type { SoccerPriceCell, SoccerSlateRowModel, SoccerSlateSide } from '~/utils/soccerSlate'
import '~/components/nfl/nfl-slate-table.css'
import '~/components/shared/team-logo.css'

function Side({ side, scored }: { side: SoccerSlateSide, scored: boolean }) {
  return <span className="slate-matchup__side">
    <span className="slate-matchup__team">{scored ? `${side.name} ${side.score}` : side.name}</span>
    <span className="slate-matchup__record" title={side.record}>{side.record}</span>
  </span>
}

function Match({ row }: { row: SoccerSlateRowModel }) {
  const scored = row.home.score !== null && row.away.score !== null
  return <Link to={`/soccer/match/${row.gameId}`} aria-label={`${row.home.name} v ${row.away.name}, open match page`}>
    <span className="slate-matchup">
      <Side side={row.home} scored={scored} />
      <span className="slate-matchup__at">v</span>
      <Side side={row.away} scored={scored} />
    </span>
  </Link>
}

function Price({ cell }: { cell: SoccerPriceCell | null }) {
  return cell === null ? <>--</> : <>{cell.value}<small>{cell.detail}</small></>
}

const COLUMNS = ['kickoff', 'game', 'competition', 'home', 'draw', 'away']

/** One date's matches, one row each; a row opens its match page. Reference prices only, all gray. */
export function SoccerSlateTable({ rows, label = 'Matches' }: { rows: SoccerSlateRowModel[], label?: string }) {
  const navigate = useNavigate()
  const open = (event: MouseEvent, gameId: number) => {
    if (event.target instanceof Element && event.target.closest('a')) return
    navigate(`/soccer/match/${gameId}`)
  }
  return <table className="nfl-slate-table soccer-slate-table" aria-label={label}>
    <colgroup>{COLUMNS.map(column => <col key={column} className={`is-${column}`} />)}</colgroup>
    <thead><tr>
      <th>Kick-off</th><th>Match <small>home v away</small></th><th>League</th>
      <th>Home <small>market</small></th><th>Draw <small>market</small></th><th>Away <small>market</small></th>
    </tr></thead>
    <tbody>{rows.map(row => <tr key={row.gameId} className={`is-${row.state}`} onClick={event => open(event, row.gameId)}>
      <td className="nfl-slate-table__kickoff">
        <span className="nfl-slate-table__time">{row.kickoff}</span>
        {row.state !== 'upcoming' && <small className="nfl-slate-table__result">{row.stateLabel}</small>}
      </td>
      <td className="nfl-slate-table__game"><Match row={row} /></td>
      <td className="soccer-slate-table__league is-muted">{row.competitionLabel}</td>
      <td className="soccer-slate-table__price is-muted" data-label="H"><Price cell={row.prices?.home ?? null} /></td>
      <td className="soccer-slate-table__price is-muted" data-label="D"><Price cell={row.prices?.draw ?? null} /></td>
      <td className="soccer-slate-table__price is-muted" data-label="A"><Price cell={row.prices?.away ?? null} /></td>
    </tr>)}</tbody>
  </table>
}
