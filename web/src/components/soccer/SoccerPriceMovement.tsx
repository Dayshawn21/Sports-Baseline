import type { SoccerMatchDetail } from '~/types/soccer'
import { LOCAL_TZ, tzLabelAt } from '~/utils/format'
import { pct, soccerMovementChart, type SoccerOutcome } from '~/utils/soccerMatch'

const DAY_FORMAT = new Intl.DateTimeFormat('en-US', { timeZone: LOCAL_TZ, weekday: 'short', hour: 'numeric' })

/** Why no chart: prices hidden, none stored, or stored without a change (one step after collapsing repeats). */
function emptyNote(match: SoccerMatchDetail): string {
  if (!match.pricesShown) return 'Prices are not shown on the public demo yet.'
  return match.priceHistory.length === 0
    ? 'No pre-kick-off price history is stored for this match.'
    : 'The price has not changed since it was first stored.'
}

function moveCount(moves: number): string {
  return `${moves} ${moves === 1 ? 'change' : 'changes'}`
}

/** The three de-vigged probabilities before kick-off, all in gray; a stroke pattern, not a color, tells them apart. */
export function SoccerPriceMovement({ match, now = new Date() }: { match: SoccerMatchDetail, now?: Date }) {
  const chart = match.pricesShown ? soccerMovementChart(match.priceHistory, match.startUtc, now) : null
  const names: Record<SoccerOutcome, string> = { home: match.homeTeamName, draw: 'Draw', away: match.awayTeamName }
  return <section className="nfl-game-card" aria-label="Price movement">
    <div className="nfl-game-card__head"><h2 className="nfl-game-label">Price movement</h2><span className="nfl-game-caveat">Before kick-off</span></div>
    {chart === null ? <p className="nfl-game-note">{emptyNote(match)}</p> : <figure className="nfl-line-panel soccer-movement">
      <svg className="nfl-line-panel__plot" viewBox="0 0 100 100" preserveAspectRatio="none" role="img"
        aria-label={chart.series.map(series => `${names[series.outcome]} ${pct(series.open)} to ${pct(series.current)}`).join(', ')}>
        {chart.series.map(series => <polyline key={series.outcome} className={`is-${series.outcome}`}
          points={series.points.map(({ x, y }) => `${x * 100},${y * 100}`).join(' ')} fill="none" vectorEffect="non-scaling-stroke" />)}
      </svg>
      <div className="nfl-line-panel__axis">
        <span>{DAY_FORMAT.format(chart.startMs)}</span>
        <span>Pinnacle · {moveCount(chart.moves)} ({tzLabelAt(chart.endMs)})</span>
        <span>{DAY_FORMAT.format(chart.endMs)}</span>
      </div>
      <dl className="soccer-movement__legend">{chart.series.map(series => <div key={series.outcome} className={`is-${series.outcome}`}>
        <dt>{names[series.outcome]}</dt>
        <dd>{pct(series.open)} → {pct(series.current)}</dd>
      </div>)}</dl>
    </figure>}
  </section>
}
