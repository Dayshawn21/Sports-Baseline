import MatchCard from '~/components/tennis/match/MatchCard'
import type { MatchDetail } from '~/types/tennis'
import { fmtAmerican, fmtPct } from '~/utils/odds'
import { fmtLocalStart } from '~/utils/format'
import { heroSide, isFinished, sideView } from '~/utils/tennisMatch'
import { explainForecast } from '~/utils/tennisForecastExplanation'
import { tennisForecastStatus } from '~/utils/tennisMatchBrief'

function lastName(name: string): string {
  return name.split(/\s+/).filter(Boolean).pop() ?? name
}

export default function MatchHero({ detail }: { detail: MatchDetail }) {
  if (!detail.prediction) {
    return (
      <div className="tennis-match-empty">
        {isFinished(detail)
          ? 'No pre-match prediction was stored for this match, so there is nothing to grade it against.'
          : 'No prediction for this match yet. A player may be missing the data the model needs.'}
      </div>
    )
  }

  const view = sideView(detail, heroSide(detail))
  const source = tennisForecastStatus(detail) === 'market' ? 'market estimate only' : 'model'
  const modelSub = detail.predictionSource === 'stored'
    ? `pre-match · ${fmtLocalStart(detail.predictionGeneratedAt)}`
    : 'ensemble'
  const gap = explainForecast(detail)?.gap

  return (
    <MatchCard title="Market and model" caveat="Model is context, not a pick">
      <div className="tennis-match-hero">
        <div className="tennis-match-tile">
          <div className="tennis-match-tile__label">{lastName(view.name)} to win · {source}</div>
          <div className="tennis-match-tile__value">{fmtPct(view.modelProb)}</div>
          {gap && <div className="tennis-match-tile__gap">{gap.text}</div>}
          <div className="tennis-match-tile__sub">{modelSub}</div>
        </div>
        <div className="tennis-match-tile">
          <div className="tennis-match-tile__label">Market · de-vigged</div>
          <div className="tennis-match-tile__value is-muted">{fmtPct(view.marketProb)}</div>
          <div className="tennis-match-tile__sub">{view.odds == null ? 'no stored price' : `priced ${fmtAmerican(view.odds)}`}</div>
        </div>
      </div>
    </MatchCard>
  )
}
