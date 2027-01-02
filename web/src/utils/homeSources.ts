import type { MatchPrediction, PropLine } from '~/types/tennis'
import type { NbaSlateGame } from '~/types/nba'
import type { NflHomeSlate, NflSlateGame } from '~/types/nfl'
import type { NhlSlateGame } from '~/types/nhl'
import { isFinalStatus } from '~/utils/gameState'
import { GAPS_PER_SPORT, startLabel } from '~/utils/home'
import { nbaPlayerPath } from '~/utils/nbaPlayer'
import { nflPlayerMarketLink } from '~/utils/nflPlayer'
import { nbaSlateSummary, type NbaSlateDigestItem } from '~/utils/nbaSlate'
import type { NflSlateDigestItem } from '~/utils/nflSlate'
import { nhlSlateSummary } from '~/utils/nhlSlate'
import { enrichTennisPropLines, isTennisRateable, marketKey, marketTitle, payoutTier } from '~/utils/tennisPropBoard'
import { propPlayerPath } from '~/utils/tennisPlayerProps'
import { signedGapUnits } from '~/utils/gapUnits'
import { tzLabelAt, fmtSigned } from '~/utils/format'
import { fmtPct } from '~/utils/odds'
import { impliedProbFromAmerican } from '~/utils/oddsMath'

/** A gray reference line; the digests' own display strings, never re-ranked across sports. */
export interface HomeGap {
  key: string
  sport: 'nfl' | 'nba' | 'tennis'
  playerName: string
  market: string
  matchup: string
  line: string
  model: string
  /** Model minus line in the stat's units, as the slates show it: "+32.6 yds". */
  gap: string
  /** The share each sport orders its rows by ("104%"), shown beside the gap so the order reads true. */
  share: string | null
  /** The digest's own local start text, such as `Thu 7:15 PM CT`. */
  when: string
  /** The player page this row opens, with the market tab it came from. */
  path: string
}

/** A gray win-probability row: the side the model rates above the market, in the sport's own order. */
export interface HomeMoneyline {
  key: string
  sport: 'nfl' | 'tennis'
  side: string
  matchup: string
  when: string
  market: string
  model: string
  /** The model's probability minus the market's, in percentage points. */
  gap: string
  path: string
}

export interface HomeNextGame {
  key: string
  title: string
  when: string
  startMs: number
  /** The game or match page. */
  path: string
}

/** What one sport contributes to the home, before the lead is chosen. */
export interface HomeSource {
  gameCount: number
  /** Start times in epoch ms of games not yet final; the caller's `now` decides which are still to come. */
  startsMs: number[]
  /** Null where the sport's own slate does not count them (tennis). */
  propLines: number | null
  gaps: HomeGap[]
  moneyline: HomeMoneyline[]
  /** Upcoming games soonest first; the gaps tabs list it for sports with no gap rows. */
  schedule: HomeNextGame[]
  /** True when the sport's gap query failed; the games still count. */
  gapsFailed?: boolean
}

/** A gap that shows as 0.0 says nothing, so the home gaps list leaves it out; the rest keep their order. */
export function isZeroGap(gap: string): boolean {
  return /^[+-]?0\.0(?!\d)/.test(gap.trim())
}
export const SCHEDULE_LIMIT = 10

interface Schedulable {
  key: string
  title: string
  startUtc: string | null
  done: boolean
  path: string
}

function parsedStart(startUtc: string | null): number | null {
  const time = startUtc === null ? NaN : Date.parse(startUtc)
  return Number.isNaN(time) ? null : time
}

function upcoming(games: Schedulable[]) {
  return games.flatMap(game => {
    const start = parsedStart(game.startUtc)
    return game.done || start === null ? [] : [{ key: game.key, title: game.title, path: game.path, start }]
  })
}

function sourceOf(
  games: Schedulable[],
  now: number,
  rest: Omit<HomeSource, 'startsMs' | 'schedule' | 'moneyline'> & { moneyline?: HomeMoneyline[] },
): HomeSource {
  const left = upcoming(games)
  const soonest = left.filter(game => game.start > now).sort((a, b) => a.start - b.start)
  return {
    ...rest,
    moneyline: rest.moneyline ?? [],
    startsMs: left.map(game => game.start),
    schedule: soonest.slice(0, SCHEDULE_LIMIT).map(game => ({ key: game.key, title: game.title, when: startLabel(game.start, now), startMs: game.start, path: game.path })),
  }
}

function teamGames(sport: 'nfl' | 'nba' | 'nhl', games: (NflSlateGame | NbaSlateGame | NhlSlateGame)[]): Schedulable[] {
  return games.map(game => ({
    path: `/${sport}/game/${game.gameId}`,
    key: String(game.gameId),
    title: `${game.awayTeam} @ ${game.homeTeam}`,
    startUtc: game.startUtc,
    done: isFinalStatus(game.status),
  }))
}

function gapOf(
  sport: HomeGap['sport'],
  item: { playerName: string, market: string, matchup: string, when: string, line: string, model: string, gap: string, gapShare: string | null },
  key: string,
  path: string,
): HomeGap {
  return { key, sport, playerName: item.playerName, market: item.market, matchup: item.matchup, when: item.when, line: item.line, model: item.model, gap: item.gap, share: item.gapShare, path }
}


interface WinSides {
  key: string
  sport: HomeMoneyline['sport']
  matchup: string
  startMs: number
  path: string
  sides: [{ name: string, model: number, market: number }, { name: string, model: number, market: number }]
}

/** Both sides' gaps mirror each other once the market is de-vigged, so the row names the side the model rates higher. */
function moneylineRows(games: WinSides[], now: number): HomeMoneyline[] {
  return games
    .filter(game => game.startMs > now)
    .map(game => {
      const [first, second] = game.sides
      const side = first.model - first.market >= second.model - second.market ? first : second
      return { game, side, diff: side.model - side.market }
    })
    .sort((a, b) => b.diff - a.diff || a.game.key.localeCompare(b.game.key))
    .slice(0, GAPS_PER_SPORT)
    .map(({ game, side, diff }) => ({
      key: game.key, sport: game.sport, side: side.name, matchup: game.matchup, when: `${startLabel(game.startMs, now)} ${tzLabelAt(game.startMs)}`,
      market: fmtPct(side.market), model: fmtPct(side.model), gap: fmtSigned(diff * 100, 1, ' pp'), path: game.path,
    }))
}

function nflWinSides(games: NflSlateGame[]): WinSides[] {
  return games.flatMap(game => {
    const start = parsedStart(game.startUtc)
    const home = game.model?.homeWinProbability
    const market = game.model?.marketHomeWinProbability
    if (isFinalStatus(game.status) || start === null || home == null || market == null) return []
    return [{
      key: String(game.gameId), sport: 'nfl' as const, matchup: `${game.awayTeam} @ ${game.homeTeam}`, startMs: start,
      path: `/nfl/game/${game.gameId}`,
      sides: [{ name: game.homeTeam, model: home, market }, { name: game.awayTeam, model: 1 - home, market: 1 - market }],
    }]
  })
}

function tennisWinSides(matches: MatchPrediction[]): WinSides[] {
  return matches.flatMap(match => {
    const start = parsedStart(match.startUtc)
    if (start === null || match.p1WinProb == null || match.p2WinProb == null || match.p1OddsAmerican == null || match.p2OddsAmerican == null) return []
    const [p1Market, p2Market] = impliedProbFromAmerican(match.p1OddsAmerican, match.p2OddsAmerican)
    return [{
      key: String(match.matchId), sport: 'tennis' as const, matchup: `${match.p1Name} vs ${match.p2Name}`, startMs: start,
      path: `/tennis/match/${match.matchId}`,
      sides: [{ name: match.p1Name, model: match.p1WinProb, market: p1Market }, { name: match.p2Name, model: match.p2WinProb, market: p2Market }],
    }]
  })
}

export function nflSource(slate: NflHomeSlate, digest: NflSlateDigestItem[], now: number): HomeSource {
  return sourceOf(teamGames('nfl', slate.games), now, {
    gameCount: slate.games.length,
    propLines: slate.propRowCount,
    gaps: digest.filter(item => !isZeroGap(item.gapUnits)).slice(0, GAPS_PER_SPORT).map(item => gapOf(
      'nfl', { ...item, gap: item.gapUnits }, String(item.lineId), nflPlayerMarketLink(item.playerId, item.marketKey, { season: slate.season, week: slate.week }),
    )),
    moneyline: moneylineRows(nflWinSides(slate.games), now),
  })
}

export function nbaSource(games: NbaSlateGame[], digest: NbaSlateDigestItem[], date: string, now: number): HomeSource {
  return sourceOf(teamGames('nba', games), now, {
    gameCount: games.length,
    propLines: nbaSlateSummary(games).propLines,
    gaps: digest.filter(item => !isZeroGap(item.gap)).slice(0, GAPS_PER_SPORT).map(item => gapOf(
      'nba', item, item.key, nbaPlayerPath(item.playerId, { date, market: item.marketKey }),
    )),
  })
}

/** The home list does not carry NHL gaps; they are on the NHL props board. */
export function nhlSource(games: NhlSlateGame[], now: number): HomeSource {
  return sourceOf(teamGames('nhl', games), now, {
    gameCount: games.length,
    propLines: nhlSlateSummary(games).propLines,
    gaps: [],
  })
}

/** A tennis match counts only with a price on both players, the slate's own bar for a priced match. */
export function isPricedMatch(match: MatchPrediction): boolean {
  return match.p1OddsAmerican != null && match.p2OddsAmerican != null
}

/** Mirrors `TOTALS_DEPENDENT_STATS` in `api/app/core/prop_projection.py`. */
const LENGTH_DEPENDENT_STATS = new Set([
  'total_games', 'total_games_won', 'games_won', 'aces', 'double_faults', 'break_points_won', 'break_points_converted', 'fantasy_score',
])

/** True when the model set the match length: no book total, or one too low for the projection to use. */
function ranOnModelTotal(line: PropLine): boolean {
  if ((line.dataQualityFlags ?? []).includes('no_market_total')) return true
  return line.marketTotalGames != null && line.projectionSource === 'model_total' && LENGTH_DEPENDENT_STATS.has(marketKey(line.statType))
}

/**
 * The tennis board's standard PrizePicks lines as gray gap rows: the projection against the line as a share of
 * the line, the NFL rows' unit. Lines whose projection ran on the model total are left out (48a: it ran low).
 */
export function tennisGapRows(props: PropLine[], matches: MatchPrediction[], now: number): HomeGap[] {
  const seen = new Set<string>()
  const ranked = enrichTennisPropLines(props, matches, 'prizepicks')
    .filter(line => payoutTier(line) === 'standard' && isTennisRateable(line) && !ranOnModelTotal(line))
    .flatMap(line => {
      const start = parsedStart(line.startTime ?? null)
      return start === null || start <= now || line.edgePct == null ? [] : [{ line, start, edge: line.edgePct }]
    })
    .sort((a, b) => Math.abs(b.edge) - Math.abs(a.edge) || (a.line.playerName ?? '').localeCompare(b.line.playerName ?? '') || a.line.id - b.line.id)
  const rows: HomeGap[] = []
  for (const { line, start, edge } of ranked) {
    const path = propPlayerPath(line, matches)
    const player = String(line.playerId ?? line.playerName)
    const gap = signedGapUnits((line.statAvg as number) - Number(line.line))
    if (path === null || seen.has(player) || isZeroGap(gap)) continue
    seen.add(player)
    rows.push({
      key: String(line.id), sport: 'tennis', playerName: line.playerName ?? 'Unknown player', market: marketTitle(line.statType),
      matchup: line.matchup ?? '', when: `${startLabel(start, now)} ${tzLabelAt(start)}`, line: Number(line.line).toFixed(1),
      model: (line.statAvg as number).toFixed(1), gap,
      share: `${Math.round(Math.abs(edge))}%`, path,
    })
    if (rows.length === GAPS_PER_SPORT) break
  }
  return rows
}

const HOUR_MS = 60 * 60 * 1000

/**
 * Paris starts arrive from the match feed exactly an hour before PrizePicks' time (a stale offset on the feed's side),
 * while ordinary drift is minutes. Only a whole-hour disagreement is taken as an offset error; the PrizePicks time wins.
 */
export function reconciledStart(feedStart: string | null, prizePicksStart: number | undefined): string | null {
  const feed = parsedStart(feedStart)
  if (feed === null || prizePicksStart === undefined) return feedStart
  const gap = prizePicksStart - feed
  return Math.abs(gap) >= HOUR_MS && gap % HOUR_MS === 0 ? new Date(prizePicksStart).toISOString() : feedStart
}

function prizePicksStarts(props: PropLine[]): Map<number, number> {
  const starts = new Map<number, number>()
  for (const line of props) {
    const start = parsedStart(line.startTime ?? null)
    if (line.matchId == null || start === null || line.source !== 'prizepicks') continue
    starts.set(line.matchId, Math.min(start, starts.get(line.matchId) ?? start))
  }
  return starts
}

export function tennisSource(feedMatches: MatchPrediction[], now: number, props: PropLine[] = []): HomeSource {
  const starts = prizePicksStarts(props)
  const matches = feedMatches.map(match => ({ ...match, startUtc: reconciledStart(match.startUtc, starts.get(match.matchId)) }))
  // The feed spans two UTC dates, so a late match can arrive in both responses.
  const priced = [...new Map(matches.filter(isPricedMatch).map(match => [match.matchId, match])).values()]
  const games = priced.map(match => ({
    key: String(match.matchId),
    title: `${match.p1Name} vs ${match.p2Name}`,
    startUtc: match.startUtc,
    done: false,
    path: `/tennis/match/${match.matchId}`,
  }))
  return sourceOf(games, now, {
    gameCount: priced.length, propLines: null, gaps: tennisGapRows(props, matches, now), moneyline: moneylineRows(tennisWinSides(priced), now),
  })
}
