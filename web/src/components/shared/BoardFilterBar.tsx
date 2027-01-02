import { Select } from 'antd'
import type { ReactNode } from 'react'
import GamePicker from '~/components/shared/GamePicker'
import PlayerPicker from '~/components/shared/PlayerPicker'
import { ALL, type BoardFilter } from '~/utils/propFilters'

interface Props {
  games: ReadonlyArray<{ gameId: number, awayTeam: string, homeTeam: string }>
  /** Left out on a board without teams. */
  teams?: string[]
  playerNames: string[]
  filter: BoardFilter
  onPlayers: (players: string[]) => void
  onTeam: (team: string) => void
  onGames: (games: string[]) => void
  /** Tennis: the two names are players, so the picker reads "A vs B". */
  versus?: boolean
  /** A board's own extra filters, after the game picker. */
  children?: ReactNode
}

export default function BoardFilterBar({ games, teams, playerNames, filter, onPlayers, onTeam, onGames, versus = false, children }: Props) {
  return <section className="nfl-prop-filter-bar" aria-label="Board filters">
    <PlayerPicker options={playerNames} value={filter.players} onChange={onPlayers} />
    {teams && <Select aria-label="Team" value={filter.team} onChange={onTeam}
      options={[{ value: ALL, label: 'All teams' }, ...teams.map(team => ({ value: team, label: team }))]} />}
    <GamePicker noun={versus ? 'matches' : 'games'} value={filter.games} onChange={onGames}
      options={games.map(game => ({ value: String(game.gameId), label: `${game.awayTeam} ${versus ? 'vs' : '@'} ${game.homeTeam}` }))} />
    {children}
  </section>
}
