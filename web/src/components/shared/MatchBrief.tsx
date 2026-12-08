import { Link } from 'react-router-dom'
import type { ForecastStatus, MatchBriefContent } from '~/types/matchBrief'
import './match-brief.css'

const STATUS_LABEL: Record<ForecastStatus, string> = {
  model: 'Model forecast',
  market: 'Market estimate only',
  none: 'No forecast',
}

export default function MatchBrief({ brief }: { brief: MatchBriefContent }) {
  const { matchup, forecast } = brief
  return (
    <section className="match-brief" aria-label="Match brief">
      <div className="match-brief__top">
        <div className="match-brief__matchup">
          <p className="match-brief__sides">{matchup.sides[0]} <span>{matchup.joiner ?? 'vs'}</span> {matchup.sides[1]}</p>
          <p className="match-brief__context">{matchup.context}</p>
          {matchup.result && <p className="match-brief__result">{matchup.result}</p>}
        </div>
        <div className={`match-brief__forecast is-${forecast.status}`}>
          <span className="match-brief__status">{STATUS_LABEL[forecast.status]}</span>
          {forecast.headline && <span className="match-brief__headline">{forecast.headline}</span>}
          {forecast.detail && <span className="match-brief__detail">{forecast.detail}</span>}
        </div>
      </div>
      {brief.facts.length > 0 && (
        <ul className="match-brief__facts" aria-label="Key facts">
          {brief.facts.map(fact => <li key={fact.text}>
            {fact.text}{fact.asOf && <span className="match-brief__asof"> · {fact.asOf}</span>}
          </li>)}
        </ul>
      )}
      <p className="match-brief__caveat"><strong>Caveat</strong> {brief.caveat}</p>
      <p className="match-brief__meta">
        <span>{brief.sources.length > 0 ? `Source: ${brief.sources.join(' · ')}` : 'Source unavailable'}</span>
        {brief.oddsBooks.length > 0 && <span>Books with odds: {brief.oddsBooks.join(', ')}</span>}
        {brief.updated && <span>{brief.updated.label} {brief.updated.value}</span>}
        {brief.trackRecord && <Link to={brief.trackRecord.path}>{brief.trackRecord.label} →</Link>}
      </p>
    </section>
  )
}
