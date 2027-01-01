import type { MatchDetail } from '~/types/tennis'
import MatchCard from '~/components/tennis/match/MatchCard'
import MatchComponents from '~/components/tennis/match/MatchComponents'
import MatchSurfaceContext from '~/components/tennis/match/MatchSurfaceContext'
import MatchWorkloadContext from '~/components/tennis/match/MatchWorkloadContext'
import { explainForecast } from '~/utils/tennisForecastExplanation'

export default function MatchFactors({ detail }: { detail: MatchDetail }) {
  // Forecast warnings stay in view; only the working behind them is folded away.
  const warnings = explainForecast(detail)?.warnings ?? []
  return <MatchCard title="Matchup factors" caveat="Context for the model number">
    {warnings.map(warning => <p key={warning} className="tennis-match-explain is-warning"><strong>Note</strong> {warning}</p>)}
    <MatchComponents detail={detail} />
    <MatchSurfaceContext detail={detail} />
    <MatchWorkloadContext detail={detail} />
  </MatchCard>
}
