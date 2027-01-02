import { HISTORY_OPPONENT_PARAM, HISTORY_STAT_PARAM, HISTORY_SURFACE_PARAM } from '~/utils/projectionHistory'
import { FORM_PARAM, MARKET_PARAM, MATCH_PARAM, PROP_PARAM } from '~/utils/tennisPlayerProps'

export type PlayerTab = 'props' | 'form' | 'record'

const TAB_PARAM = 'tab'
const RECORD_PARAMS = [HISTORY_STAT_PARAM, HISTORY_SURFACE_PARAM, HISTORY_OPPONENT_PARAM]
const PROP_PARAMS = [PROP_PARAM, MATCH_PARAM, MARKET_PARAM, FORM_PARAM]

/** Links saved before the tabs existed carry no tab, so their other params say which section they were for. */
export function readPlayerTab(params: URLSearchParams): PlayerTab {
  const tab = params.get(TAB_PARAM)
  if (tab === 'props' || tab === 'form' || tab === 'record') return tab
  if (RECORD_PARAMS.some(key => params.has(key))) return 'record'
  return PROP_PARAMS.some(key => params.has(key)) ? 'props' : 'form'
}

/** Always names the tab: a control that clears its own param must not move the reader to another one. */
export function playerTabSearch(params: URLSearchParams, tab: PlayerTab): URLSearchParams {
  const next = new URLSearchParams(params)
  next.set(TAB_PARAM, tab)
  return next
}

interface PropSource {
  isLoading: boolean
  isError: boolean
  data: unknown
}

/** A source that failed could hold this player's lines, even when an older answer is still cached, so no tabs then means incomplete, not empty. */
export function playerPropsState(tabCount: number, books: readonly PropSource[], others: readonly PropSource[]): 'loading' | 'incomplete' | 'empty' | 'ready' {
  const sources = [...books, ...others]
  const missing = (source: PropSource) => source.data === undefined
  if (sources.some(source => source.isLoading)) return 'loading'
  if (books.every(missing)) return 'incomplete'
  if (tabCount > 0) return 'ready'
  return sources.some(source => source.isError || missing(source)) ? 'incomplete' : 'empty'
}
