import type { SoccerMatchDetail } from '~/types/soccer'
import { nhlTimeLabel } from '~/utils/nhlGame'
import { priceCells } from '~/utils/soccerSlate'
import '~/pages/nhl-game.css'

function emptyNote(match: SoccerMatchDetail): string | null {
  if (!match.pricesShown) return 'Prices are not shown on the public demo yet.'
  return match.market === null ? 'No prices stored for this match yet.' : null
}

/** Pinnacle's last pre-kick-off home/draw/away price, with the margin removed. Reference only, gray. */
export function SoccerMatchMarket({ match }: { match: SoccerMatchDetail }) {
  const note = emptyNote(match)
  const cells = match.market === null ? null : priceCells(match.market)
  const labels = [['home', match.homeTeamName], ['draw', 'Draw'], ['away', match.awayTeamName]] as const
  return <section className="nfl-game-card" aria-label="Market">
    <div className="nfl-game-card__head"><h2 className="nfl-game-label">Market</h2><span className="nfl-game-caveat">90 minutes / before kick-off</span></div>
    {note && <p className="nfl-game-note">{note}</p>}
    {cells && match.market && <>
      <dl className="nhl-market-grid soccer-market-grid">{labels.map(([key, label]) => <div key={key}>
        <dt>{label}</dt>
        <dd><strong>{cells[key].value}</strong><span>{cells[key].detail}</span></dd>
      </div>)}</dl>
      <p className="nfl-game-note">
        Pinnacle via pinnodds / <time dateTime={match.market.fetchedAt}>{nhlTimeLabel(match.market.fetchedAt, true)}</time>.
        {' '}Win probability removes the bookmaker&apos;s margin (de-vig).
      </p>
    </>}
  </section>
}
