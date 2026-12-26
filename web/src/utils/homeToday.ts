import type { NhlLineOnlyMarket, NhlValidatedProps } from '~/types/nhl'
import type { MatchPrediction, PropLine } from '~/types/tennis'
import { startLabel, type HomeSportView, type HomeStatus } from '~/utils/home'
import type { HomeNextGame } from '~/utils/homeSources'
import { tzLabelAt, fmtSigned } from '~/utils/format'
import { nhlMarketLabel, nhlPropLineLabel } from '~/utils/nhlLineOnly'
import { nhlPlayerPath } from '~/utils/nhlPlayer'
import { ROW_STEP, withRowLimit } from '~/utils/rowLimit'
import { SPORTS } from '~/utils/sportNav'
import { compareLines, enrichTennisPropLines, marketTitle, payoutTier } from '~/utils/tennisPropBoard'
import { propPlayerPath } from '~/utils/tennisPlayerProps'

/** A line whose slice passed its pre-registered forward check (48e and 48g for tennis, 56e for NHL): the only pick the home page shows. */
export interface HomePick {
  key: string
  playerName: string
  side: 'OVER' | 'UNDER'
  line: string
  market: string
  payout: 'standard' | 'goblin' | 'demon' | null
  /** The tour on a tennis card, the sport on any other. */
  tag: string | null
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
        tag: line.tour,
        matchup: line.matchup ?? '',
        when: `${startLabel(Date.parse(line.startTime!), now)} ${tzLabelAt(Date.parse(line.startTime!))}`,
        probability: pct(pick.probability),
        breakEven: pct(pick.breakEven),
        margin: fmtSigned(pick.margin * 100, 1, ' pts'),
        path: propPlayerPath(line, matches),
      }
    })
}

export interface HomePickLink {
  label: string
  path: string
}

export interface NhlHomePicks {
  cards: HomePick[]
  /** The board pages holding every pick; empty when the cards already show them all. */
  links: HomePickLink[]
}

/** A full night adopts about 30 lines, which would push the rest of the page far down. */
const NHL_CARD_LIMIT = 6

function nhlBoardLinks(date: string, counts: Map<NhlLineOnlyMarket, number>): HomePickLink[] {
  return [...counts].map(([market, count]) => {
    // The board leads with its picks, one row per player, so this many rows shows every one.
    const limit = Math.ceil(count / ROW_STEP) * ROW_STEP
    return {
      label: counts.size === 1 ? `All ${count} NHL validated picks` : `All NHL ${nhlMarketLabel(market)} picks (${count})`,
      path: `/nhl/props?${withRowLimit(new URLSearchParams({ date, market }), limit)}`,
    }
  })
}

/** Adopted NHL lines still to come, largest margin first: the first few as cards, the rest a link away. */
export function nhlValidatedPicks(response: NhlValidatedProps | undefined, now: number): NhlHomePicks {
  if (!response) return { cards: [], links: [] }
  const open = response.picks.filter(pick => Date.parse(pick.startUtc) > now).sort((a, b) => b.margin - a.margin)
  const counts = new Map<NhlLineOnlyMarket, number>()
  for (const pick of open) counts.set(pick.market, (counts.get(pick.market) ?? 0) + 1)
  return {
    cards: open.slice(0, NHL_CARD_LIMIT).map(pick => ({
      key: `nhl:${pick.providerPropId}`,
      playerName: pick.playerName,
      side: pick.side === 'over' ? 'OVER' : 'UNDER',
      line: nhlPropLineLabel(pick.market, pick.line),
      market: nhlMarketLabel(pick.market),
      payout: pick.oddsType,
      tag: 'NHL',
      matchup: `${pick.awayTeam} @ ${pick.homeTeam}`,
      when: `${startLabel(Date.parse(pick.startUtc), now)} ${tzLabelAt(Date.parse(pick.startUtc))}`,
      probability: pct(pick.probability),
      breakEven: pct(pick.breakEven),
      margin: fmtSigned(pick.margin * 100, 1, ' pts'),
      path: nhlPlayerPath(pick.playerId, { date: response.date, market: pick.market }),
    })),
    links: open.length > NHL_CARD_LIMIT ? nhlBoardLinks(response.date, counts) : [],
  }
}

export interface HomePicksView extends NhlHomePicks {
  /** Whether an empty list is final; `ready` as soon as either sport has a pick. */
  status: HomeStatus
}

/** Tennis then NHL, each in its own margin order: their payouts and models differ, so margins do not compare across them. */
export function homePicks(tennis: { cards: HomePick[], status: HomeStatus }, nhl: NhlHomePicks & { status: HomeStatus }): HomePicksView {
  const cards = [...tennis.cards, ...nhl.cards]
  const statuses = [tennis.status, nhl.status]
  const status = cards.length > 0 ? 'ready' : statuses.includes('loading') ? 'loading' : statuses.includes('error') ? 'error' : 'ready'
  return { cards, links: nhl.links, status }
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
