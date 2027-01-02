import type { ReactNode } from 'react'
import { Tabs } from 'antd'
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom'
import ErrorState from '~/components/shared/ErrorState'
import LoadingState from '~/components/shared/LoadingState'
import { PlayerPageShell } from '~/components/shared/PlayerPageShell'
import PlayerEloCard from '~/components/tennis/player/PlayerEloCard'
import { playerHead } from '~/components/tennis/player/PlayerHeader'
import PlayerPropTabs from '~/components/tennis/player/PlayerPropTabs'
import PlayerMatchLog from '~/components/tennis/player/PlayerMatchLog'
import PlayerProjectionHistory from '~/components/tennis/player/PlayerProjectionHistory'
import PlayerServeReturn from '~/components/tennis/player/PlayerServeReturn'
import PlayerModelRecord, { PlayerIdentityFooter } from '~/components/tennis/player/PlayerSidebar'
import { usePlayerDetail, usePlayerMatches } from '~/hooks/useTennisPlayer'
import { useRegisterDetailTitle } from '~/components/shared/DocumentTitleProvider'
import type { PlayerDetail } from '~/types/tennis'
import { isNotFound } from '~/utils/httpError'
import { parsePlayerId } from '~/utils/tennisPlayer'
import { playerPageOrigin } from '~/utils/tennisPlayerProps'
import { playerTabSearch, readPlayerTab, type PlayerTab } from '~/utils/tennisPlayerView'
import './tennis-match.css'
import './tennis-player.css'

function BackLink() {
  const origin = playerPageOrigin(useLocation().state)
  return <Link className="tennis-match-crumb" to={origin?.path ?? '/tennis'}>← {origin?.label ?? 'Tennis slate'}</Link>
}

function PlayerPageState({ children }: { children: ReactNode }) {
  return <PlayerPageShell sportClass="tennis-player" crumb={<BackLink />} title="Tennis player">{children}</PlayerPageShell>
}

function NotFound() {
  return <PlayerPageState><div className="tennis-match-empty is-page">
    That player is not in the database. The link may be wrong, or the player was merged into another on re-ingest.
  </div></PlayerPageState>
}

function FormTab({ player }: { player: PlayerDetail }) {
  const matches = usePlayerMatches(player.playerId)
  return <>
    <h2 className="nfl-player-section-title">Season form <small>ELO, serve and return</small></h2>
    <PlayerEloCard player={player} />
    <PlayerServeReturn playerId={player.playerId} nextSurface={player.nextMatch?.surface} />
    <PlayerMatchLog query={matches} />
  </>
}

function RecordTab({ player }: { player: PlayerDetail }) {
  const matches = usePlayerMatches(player.playerId)
  return <>
    <PlayerProjectionHistory playerId={player.playerId} playerName={player.name} />
    <h2 className="nfl-player-section-title">Model record <small>52-week record and settled props</small></h2>
    <PlayerModelRecord player={player} matches={matches} />
    <PlayerIdentityFooter player={player} />
  </>
}

/** Hidden tabs are not mounted, so each one loads its data only when opened. */
function PlayerSections({ player }: { player: PlayerDetail }) {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  return <Tabs className="lf-pill-tabs" activeKey={readPlayerTab(params)} destroyOnHidden animated={false} aria-label="Player sections"
    onChange={tab => setParams(previous => playerTabSearch(previous, tab as PlayerTab), { replace: true, state })} items={[
      { key: 'props', label: 'Props', children: <PlayerPropTabs playerId={player.playerId} playerName={player.name} /> },
      { key: 'form', label: 'Form & stats', children: <FormTab player={player} /> },
      { key: 'record', label: 'Model record', children: <RecordTab player={player} /> },
    ]} />
}

export default function TennisPlayerPage() {
  const playerId = parsePlayerId(useParams().playerId)
  const detail = usePlayerDetail(playerId)
  useRegisterDetailTitle(detail.isSuccess && playerId !== null ? detail.data.name : null)

  if (playerId == null || isNotFound(detail.error)) return <NotFound />
  if (detail.isLoading) return <PlayerPageState><LoadingState message="Loading player..." /></PlayerPageState>
  if (detail.isError || !detail.data) return <PlayerPageState><ErrorState error={detail.error} onRetry={() => void detail.refetch()} /></PlayerPageState>

  const head = playerHead(detail.data, new Date())
  return (
    <PlayerPageShell sportClass="tennis-player" crumb={<BackLink />} title={head.title} meta={head.meta} actions={head.actions}>
      <PlayerSections key={detail.data.playerId} player={detail.data} />
    </PlayerPageShell>
  )
}
