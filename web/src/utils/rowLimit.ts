/** Rows a board shows at first, and how many each "Show more" adds. */
export const ROW_STEP = 20
export const ALL_ROWS = Number.POSITIVE_INFINITY

const PARAM = 'show'

/** The row limit in the URL, so Back returns to a page as long as the one it left. */
export function parseRowLimit(params: URLSearchParams): number {
  const value = params.get(PARAM)
  if (value === 'all') return ALL_ROWS
  if (value === null || !/^\d{1,5}$/.test(value)) return ROW_STEP
  const limit = Number(value)
  return limit > 0 && limit % ROW_STEP === 0 ? limit : ROW_STEP
}

/** A copy of the params with this limit; the default is left out. */
export function withRowLimit(params: URLSearchParams, limit: number): URLSearchParams {
  const next = new URLSearchParams(params)
  if (limit === ROW_STEP) next.delete(PARAM)
  else next.set(PARAM, limit === ALL_ROWS ? 'all' : String(limit))
  return next
}

export function shownRowCount(limit: number, total: number): number {
  return Math.min(limit, total)
}
