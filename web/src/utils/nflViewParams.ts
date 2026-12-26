import { NFL_POSITION_OPTIONS, type NflPositionFilter } from '~/utils/nflPositions'
import { marketParam } from '~/utils/gameMarket'
import { parseGameFilters, parsePlayerFilter, parseTeamFilter, withPropListFilters } from '~/utils/propFilters'
import { parseRowLimit, withRowLimit } from '~/utils/rowLimit'

export interface NflBoardView {
  /** Season and week are both null (follow the current week) or both set. */
  season: number | null
  week: number | null
  position: NflPositionFilter
  market: string | null
  /** Game ids; empty means every game. */
  games: string[]
  showAll: boolean
  players: string[]
  team: string
  /** Rows shown of the market (`rowLimit`). */
  show: number
}

export interface NflGameView {
  market: string | null
  position: NflPositionFilter
  showAll: boolean
}

function integerIn(value: string | null, min: number, max: number): number | null {
  if (value === null || !/^\d+$/.test(value)) return null
  const number = Number(value)
  return number >= min && number <= max ? number : null
}

function positionParam(value: string | null): NflPositionFilter {
  return NFL_POSITION_OPTIONS.find(option => option.value === value)?.value ?? 'all'
}

export function parseBoardView(params: URLSearchParams): NflBoardView {
  const season = integerIn(params.get('season'), 2000, 2100)
  const week = integerIn(params.get('week'), 1, 25)
  const pinned = season !== null && week !== null
  return {
    season: pinned ? season : null,
    week: pinned ? week : null,
    position: positionParam(params.get('position')),
    market: marketParam(params.get('market')),
    games: parseGameFilters(params),
    showAll: params.get('all') === '1',
    players: parsePlayerFilter(params),
    team: parseTeamFilter(params.get('team')),
    show: parseRowLimit(params),
  }
}

export function boardViewSearch(view: NflBoardView): URLSearchParams {
  const params = new URLSearchParams()
  if (view.season !== null && view.week !== null) {
    params.set('season', String(view.season))
    params.set('week', String(view.week))
  }
  if (view.position !== 'all') params.set('position', view.position)
  if (view.market !== null) params.set('market', view.market)
  if (view.showAll) params.set('all', '1')
  return withRowLimit(withPropListFilters(params, { game: view.games, player: view.players, team: view.team }), view.show)
}

export function parseGameView(params: URLSearchParams): NflGameView {
  return { market: marketParam(params.get('market')), position: positionParam(params.get('position')), showAll: params.get('all') === '1' }
}

export function gameViewSearch(view: NflGameView): URLSearchParams {
  const params = new URLSearchParams()
  if (view.market !== null) params.set('market', view.market)
  if (view.position !== 'all') params.set('position', view.position)
  if (view.showAll) params.set('all', '1')
  return params
}
