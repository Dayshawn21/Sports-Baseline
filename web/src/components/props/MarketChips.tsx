import './prop-rows.css'

export interface MarketChip {
  value: string
  label: string
  /** Rows in the market; zero mutes the chip. */
  count: number
  /** Replaces the count's text, such as tennis's `12 rated / 3 review`. */
  countText?: string
}

/** The board's market choice as pills: white when selected, scrolling sideways on a phone. */
export function MarketChips({ chips, selected, onSelect, label = 'Prop categories' }: {
  chips: MarketChip[]
  selected: string | null
  onSelect: (value: string) => void
  label?: string
}) {
  return <nav className="market-chips" aria-label={label}>
    {chips.map(chip => <button key={chip.value} type="button"
      className={[chip.value === selected && 'is-selected', chip.count === 0 && 'is-empty'].filter(Boolean).join(' ')}
      aria-pressed={chip.value === selected} onClick={() => onSelect(chip.value)}>
      {chip.label}<span className="market-chips__count">{chip.countText ?? chip.count}</span>
    </button>)}
  </nav>
}
