import { useMemo } from 'react'
import { useParams } from 'react-router-dom'
import { SoccerMatchHero } from '~/components/soccer/SoccerMatchHero'
import { SoccerMatchMarket } from '~/components/soccer/SoccerMatchMarket'
import { SoccerPriceMovement } from '~/components/soccer/SoccerPriceMovement'
import { useRegisterDetailTitle } from '~/components/shared/DocumentTitleProvider'
import ErrorState from '~/components/shared/ErrorState'
import { GameNotFound, GamePageShell, GamePageState } from '~/components/shared/GamePageShell'
import LoadingState from '~/components/shared/LoadingState'
import MatchBrief from '~/components/shared/MatchBrief'
import { useRegisterSlateCommand } from '~/components/shared/SlateCommandProvider'
import { useSoccerMatch, useSoccerSlate } from '~/hooks/useSoccer'
import { gameStartLabel } from '~/utils/gameState'
import { isNotFound } from '~/utils/httpError'
import { soccerSlateCommandRows } from '~/utils/slateCommandRows'
import { soccerMatchBrief } from '~/utils/soccerMatchBrief'
import { competitionLabel, parseMatchId, seasonLabel, soccerGameState } from '~/utils/soccerSlate'
import './soccer-match.css'

export default function SoccerMatchPage() {
  const gameId = parseMatchId(useParams().matchId)
  const detail = useSoccerMatch(gameId)
  useRegisterDetailTitle(detail.isSuccess ? `${detail.data.homeTeamName} v ${detail.data.awayTeamName}` : null)
  // The match's own date, so search can jump to any other match that day, as the NHL game page does.
  const slate = useSoccerSlate(detail.data?.gameDate ?? null, detail.isSuccess)
  const commandScope = useMemo(() => slate.data ? { periodKey: slate.data.date, rows: soccerSlateCommandRows(slate.data.games) } : null, [slate.data])
  useRegisterSlateCommand(commandScope)
  if (gameId === null || isNotFound(detail.error)) return <GameNotFound sport="soccer" reason="Check the link or return to the soccer slate." />
  if (detail.isLoading) return <GamePageState sport="soccer"><LoadingState message="Loading match..." /></GamePageState>
  if (detail.isError || !detail.data) return <GamePageState sport="soccer"><ErrorState error={detail.error} onRetry={() => void detail.refetch()} /></GamePageState>
  const match = detail.data
  const now = new Date()
  const { state, label } = soccerGameState(match.status, match.startUtc, now)
  return <GamePageShell sport="soccer" to={`/soccer?date=${match.gameDate}`} title={`${match.homeTeamName} v ${match.awayTeamName}`} tabsKey={match.gameId}
    meta={[competitionLabel(match.competition), seasonLabel(match.competition, match.season), gameStartLabel(match.startUtc), label]}
    hero={<SoccerMatchHero match={match} state={state} label={label} />}
    notice={<MatchBrief brief={soccerMatchBrief(match, now)} />}
    matchup={<div className="nfl-game-main">
      <SoccerMatchMarket match={match} />
      <SoccerPriceMovement match={match} now={now} />
    </div>} />
}
