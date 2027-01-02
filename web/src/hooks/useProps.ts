import { useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchPrizePicksProps, fetchPrizePicksPropsAudit, fetchDKProps, fetchTennisPropBoard } from '~/api/tennis'
import { useNow } from '~/hooks/useNow'
import type { PropLine } from '~/types/tennis'
import { withoutStartedPicks } from '~/utils/tennisPropBoard'

/** Drops validated picks from an open page as their matches start. */
function useWithoutStartedPicks() {
  const now = useNow()
  return useCallback(<T extends { props: PropLine[] }>(data: T): T => {
    const props = withoutStartedPicks(data.props, now)
    return props === data.props ? data : { ...data, props }
  }, [now])
}

/** The prop board page's lines and the matches they name, in one request. */
export function useTennisPropBoard() {
  const select = useWithoutStartedPicks()
  return useQuery({
    queryKey: ['props', 'board'],
    queryFn: fetchTennisPropBoard,
    select,
    staleTime: 10 * 60 * 1000,
    retry: 2,
  })
}

export function usePrizePicksProps() {
  const select = useWithoutStartedPicks()
  return useQuery({
    queryKey: ['props', 'prizepicks'],
    queryFn: fetchPrizePicksProps,
    select,
    staleTime: 10 * 60 * 1000,
    retry: 2,
  })
}

export function usePrizePicksPropsAudit() {
  return useQuery({
    queryKey: ['props', 'prizepicks', 'audit'],
    queryFn: fetchPrizePicksPropsAudit,
    staleTime: 10 * 60 * 1000,
    retry: 2,
  })
}

/** `enabled` lets a page fetch a book's props only while it is the chosen source. */
export function useDKProps(enabled = true) {
  return useQuery({
    queryKey: ['props', 'dk'],
    queryFn: fetchDKProps,
    enabled,
    staleTime: 10 * 60 * 1000,
    retry: 2,
  })
}
