import { useSearchParams } from 'react-router-dom'
import { parseRowLimit, withRowLimit } from '~/utils/rowLimit'

/** A board's row limit, kept in the URL so Back from a player page restores the same rows. */
export function useRowLimit(): [number, (limit: number) => void] {
  const [params, setParams] = useSearchParams()
  return [parseRowLimit(params), limit => setParams(withRowLimit(params, limit), { replace: true })]
}
