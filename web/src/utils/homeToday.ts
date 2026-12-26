import type { MatchPrediction, PropLine } from '~/types/tennis'
import { startLabel, type HomeSportView } from '~/utils/home'
import type { HomeNextGame } from '~/utils/homeSources'
import { tzLabelAt, fmtSigned } from '~/utils/format'
import { SPORTS } from '~/utils/sportNav'
import { compareLines, enrichTennisPropLines, marketTitle, payoutTier } from '~/utils/tennisPropBoard'
import { propPlayerPath } from '~/utils/tennisPlayerProps'

/** A line whose slice passed its pre-registered forward check (48e, 48g): the only pick the home page shows. */
export interface HomePick {
  key: string
  playerName: string
  side: 'OVER' | 'UNDER'
  line: string
  market: string
  payout: 'standard' | 'goblin' | 'demon' | null
  tour: string | null
  matchup: string
  when: string
  /** Push-excluded model P(side), against the payout's break-even. */
  probability: string
  breakEven: string
  margin: string
  path: string | null
}

const pct = (value: number) => `${(value * 100).toFixed(1)}%`

/** Adopted tennis lines still to come, in the tennis board's own order: largest margin first. */
export function validatedPicks(props: PropLine[], matches: MatchPrediction[], now: number): HomePick[] {
  return enrichTennisPropLines(props, matches, 'prizepicks', true)
    .filter(line => {
      const start = line.startTime ? Date.parse(line.startTime) : Number.NaN
      return line.adoptedPick != null && Number.isFinite(start) && start > now
    })
    .sort(compareLines)
    .map(line => {
      const pick = line.adoptedPick!
      return {
        key: String(line.id),
        playerName: line.playerName ?? 'Unknown player',
        side: pick.side === 'over' ? 'OVER' : 'UNDER',
        line: Number(line.line).toFixed(1),
        market: marketTitle(line.statType),
        payout: payoutTier(line),
        tour: line.tour,
        matchup: line.matchup ?? '',
        when: `${startLabel(Date.parse(line.startTime!), now)} ${tzLabelAt(Date.parse(line.startTime!))}`,
        probability: pct(pick.probability),
        breakEven: pct(pick.breakEven),
        margin: fmtSigned(pick.margin * 100, 1, ' pts'),
        path: propPlayerPath(line, matches),
      }
    })
}

export interface UpNextGame extends HomeNextGame {
  sport: string
}

/** Every sport's next games in one list, soonest first; `perSport` keeps one busy sport from filling it. */
export function upNext(sports: HomeSportView[], limit: number, perSport = limit): UpNextGame[] {
  return sports
    .flatMap(({ data, source }) => source.schedule.slice(0, perSport).map(game => ({
      ...game, sport: SPORTS.find(entry => entry.code === data.sport)?.label ?? data.sport,
    })))
    .sort((a, b) => a.startMs - b.startMs || a.key.localeCompare(b.key))
    .slice(0, limit)
}
