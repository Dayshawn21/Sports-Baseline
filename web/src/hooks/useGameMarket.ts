import { useSearchParams } from 'react-router-dom'
import { gameMarketView, type MarketCount } from '~/utils/gameMarket'

/** A game page's chosen market, kept in the URL so Back from a player page restores it. */
export function useGameMarket(markets: readonly MarketCount[], playerFiltered: boolean, pending = false) {
  const [params, setParams] = useSearchParams()
  return {
    view: gameMarketView({ asked: params.get('market'), markets, playerFiltered, pending }),
    selectMarket: (market: string) => {
      const next = new URLSearchParams(params)
      next.set('market', market)
      setParams(next, { replace: true })
    },
  }
}
