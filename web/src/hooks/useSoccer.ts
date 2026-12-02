import { queryOptions, skipToken, useQuery } from '@tanstack/react-query'
import { fetchSoccerMatch, fetchSoccerSlate } from '~/api/soccer'
import { SLATE_STALE_MS } from '~/hooks/queryTimes'
import { retryUnlessNotFound } from '~/utils/httpError'
import { parseSlateDate } from '~/utils/slateDates'

export function soccerSlateQuery(date: string | null, enabled = true) {
  const requested = parseSlateDate(date)
  return queryOptions({
    queryKey: ['soccer', 'slate', requested],
    queryFn: enabled ? () => fetchSoccerSlate(requested) : skipToken,
    staleTime: SLATE_STALE_MS,
  })
}

const validMatchId = (id: number | null): id is number => id !== null && Number.isSafeInteger(id) && id > 0

export function soccerMatchQuery(gameId: number | null) {
  const id = validMatchId(gameId) ? gameId : null
  return queryOptions({
    queryKey: ['soccer', 'match', id],
    queryFn: id === null ? skipToken : () => fetchSoccerMatch(id),
    staleTime: SLATE_STALE_MS,
    retry: retryUnlessNotFound,
  })
}

export function useSoccerSlate(date: string | null, enabled = true) {
  return useQuery(soccerSlateQuery(date, enabled))
}

export function useSoccerMatch(gameId: number | null) {
  return useQuery(soccerMatchQuery(gameId))
}
