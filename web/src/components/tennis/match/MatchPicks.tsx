import MatchCard from '~/components/tennis/match/MatchCard'
import type { BestPick, MatchDetail } from '~/types/tennis'
import { useMatchPicks } from '~/hooks/useMatchPicks'
import { canLoadMatchPicks, matchPickGroups } from '~/utils/tennisMatchBoard'
import { isFinished } from '~/utils/tennisMatch'
import { fmtAmerican, fmtPct } from '~/utils/odds'
import { fmtEv } from '~/utils/tennisSlate'

function PickRows({ picks, bestBet }: { picks: BestPick[]; bestBet: boolean }) {
  return <ul className="tennis-match-picks">
    {picks.map((pick, index) => <li key={`${pick.pickType}-${pick.pick}-${index}`}>
      <div><small>{bestBet ? 'Priced pick' : 'Angle'} · {pick.label}</small><strong>{pick.pick}</strong><p>{pick.reasoning}</p></div>
      <div className="tennis-match-picks__numbers">
        <span>{fmtAmerican(pick.oddsAmerican)} · Model {fmtPct(pick.modelProb)}</span>
        <span className="tennis-match-picks__ev">{fmtEv(pick.evPct)} EV</span>
        <span className="tennis-tier is-neutral">{pick.confidence}</span>
      </div>
    </li>)}
  </ul>
}

export default function MatchPicks({ detail }: { detail: MatchDetail }) {
  const query = useMatchPicks(detail)
  const { bestBets, angles } = matchPickGroups(detail, query.data?.matches ?? [])
  return <MatchCard title="Match picks" caveat="Model estimates, not validated" className="tennis-match-pick-section">
    {isFinished(detail) ? <p>Current match picks are unavailable after the match ends. Analysis shows the stored pre-match prediction when available.</p>
      : !canLoadMatchPicks(detail) ? <p>Match picks are unavailable until a start time is known.</p>
      : query.isLoading ? <p role="status">Loading match picks...</p>
      : query.isError ? <p role="alert">Match picks could not be loaded. <button className="tennis-prop-text-action" onClick={() => void query.refetch()}>Retry match picks</button></p>
      : bestBets.length + angles.length === 0 ? <p>No match picks meet the current display rules. Available prop lines are listed below.</p>
      : <>{bestBets.length > 0 && <PickRows picks={bestBets} bestBet />}{angles.length > 0 && <PickRows picks={angles} bestBet={false} />}</>}
  </MatchCard>
}
