import { useEffect, useRef } from 'react'
import { gameMarketChips, type MarketCount } from '~/utils/gameMarket'
import './prop-rows.css'

export interface MarketChip {
  value: string
  label: string
  /** Rows in the market; zero mutes the chip. */
  count: number
}

/** The board's market choice as pills: white when selected, in one row that scrolls sideways. */
export function MarketChips({ chips, selected, onSelect, label = 'Prop categories' }: {
  chips: MarketChip[]
  selected: string | null
  onSelect: (value: string) => void
  label?: string
}) {
  const nav = useRef<HTMLElement>(null)
  // A linked market can sit past the edge of the row.
  useEffect(() => {
    const row = nav.current
    const chip = row?.querySelector<HTMLElement>('[aria-pressed="true"]')
    if (!row || !chip) return
    const box = row.getBoundingClientRect()
    const at = chip.getBoundingClientRect()
    if (at.left < box.left || at.right > box.right - 32) row.scrollLeft += at.left - box.left - (box.width - at.width) / 2
  }, [selected, chips.length])
  return <nav ref={nav} className="market-chips" aria-label={label}>
    {chips.map(chip => <button key={chip.value} type="button"
      className={[chip.value === selected && 'is-selected', chip.count === 0 && 'is-empty'].filter(Boolean).join(' ')}
      aria-pressed={chip.value === selected} onClick={() => onSelect(chip.value)}>
      {chip.label}<span className="market-chips__count">{chip.count}</span>
    </button>)}
  </nav>
}

/** A game page's market choice: All, then each market; hidden when there is only one. */
export function GameMarketChips({ markets, label, selected, onSelect }: {
  markets: readonly MarketCount[]
  label: (market: string) => string
  selected: string | null
  onSelect: (market: string) => void
}) {
  const chips = gameMarketChips(markets, label)
  return chips.length === 0 ? null : <MarketChips chips={chips} selected={selected} onSelect={onSelect} />
}
