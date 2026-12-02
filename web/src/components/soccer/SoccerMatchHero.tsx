import type { SoccerMatchDetail } from '~/types/soccer'
import { gameStartParts } from '~/utils/gameState'
import type { SoccerGameState } from '~/utils/soccerSlate'
import '~/components/shared/game-page.css'

// The shared hero lays out `is-away` on the left and `is-home` on the right, as US sports write a game;
// soccer writes home first, so each side takes the other's layout class.
function Team({ name, side }: { name: string, side: 'home' | 'away' }) {
  return <div className={`game-hero__team is-${side === 'home' ? 'away' : 'home'}`}>
    <div className="game-hero__name"><strong>{name}</strong><small>{side === 'home' ? 'Home' : 'Away'}</small></div>
  </div>
}

function Middle({ match, state, label }: { match: SoccerMatchDetail, state: SoccerGameState, label: string }) {
  const start = gameStartParts(match.startUtc)
  if (state === 'final' && match.homeScore !== null && match.awayScore !== null) {
    return <>
      <span className="game-hero__score" aria-label={`${match.homeTeamName} ${match.homeScore}, ${match.awayTeamName} ${match.awayScore}`}>
        <span className={match.homeScore < match.awayScore ? 'is-loser' : undefined}>{match.homeScore}</span>
        <span className={match.awayScore < match.homeScore ? 'is-loser' : undefined}>{match.awayScore}</span>
      </span>
      <small>{label} · 90 minutes</small>
    </>
  }
  if (state === 'upcoming') {
    return start ? <><span className="game-hero__big">{start.clock}</span><small>{start.day}</small></> : <span className="game-hero__big">Time TBD</span>
  }
  const since = state === 'started' || state === 'pending' ? start && `Kicked off ${start.clock}` : start?.day
  return <><span className="game-hero__big">{label}</span>{since && <small>{since}</small>}</>
}

/** Home on the left, as soccer writes a fixture; names only, since no soccer logos are served. */
export function SoccerMatchHero({ match, state, label }: { match: SoccerMatchDetail, state: SoccerGameState, label: string }) {
  return <div className="game-hero" role="group" aria-label="Teams and match status">
    <Team name={match.homeTeamName} side="home" />
    <div className="game-hero__mid"><Middle match={match} state={state} label={label} /></div>
    <Team name={match.awayTeamName} side="away" />
  </div>
}
