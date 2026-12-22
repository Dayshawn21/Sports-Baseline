import { Select } from 'antd'
import { MarketChips } from '~/components/props/MarketChips'
import PageHead from '~/components/shared/PageHead'
import PlayerPicker from '~/components/shared/PlayerPicker'
import type { TennisBoardCategory, TennisContextFilter, TennisPropSource } from '~/utils/tennisPropBoard'
import { TENNIS_BEST_OF_FILTERS, TENNIS_LINE_TYPE_FILTERS, TENNIS_PROP_SOURCES, TENNIS_SURFACE_FILTERS, TENNIS_TOUR_FILTERS, lineTypeApplies, marketTitle } from '~/utils/tennisPropBoard'

export function PropBoardHead() {
  return <PageHead title="Tennis props" meta="Next 24 hours" />
}

export function MarketPills({ categories, selected, onSelect }: { categories: TennisBoardCategory[], selected: string, onSelect: (market: string) => void }) {
  return <MarketChips label="Tennis prop categories" selected={selected} onSelect={onSelect}
    chips={categories.map(category => ({
      value: category.market, label: marketTitle(category.market), count: category.rateable.length,
    }))} />
}

interface FilterProps {
  source: TennisPropSource
  filter: TennisContextFilter
  players: string[]
  playerNames: string[]
  onSource: (source: TennisPropSource) => void
  onFilter: (filter: TennisContextFilter) => void
  onPlayers: (players: string[]) => void
}

export function PropBoardFilters({ source, filter, players, playerNames, onSource, onFilter, onPlayers }: FilterProps) {
  const lineType = lineTypeApplies(source)
  return <section className="nfl-prop-filter-bar" aria-label="Tennis prop board filters">
    <PlayerPicker options={playerNames} value={players} onChange={onPlayers} />
    <Select aria-label="Source" options={TENNIS_PROP_SOURCES} value={source} onChange={onSource} />
    <Select aria-label="Tour" options={TENNIS_TOUR_FILTERS} value={filter.tour} onChange={tour => onFilter({ ...filter, tour })} />
    <Select aria-label="Surface" options={TENNIS_SURFACE_FILTERS} value={filter.surface} onChange={surface => onFilter({ ...filter, surface })} />
    <Select aria-label="Format" options={TENNIS_BEST_OF_FILTERS} value={filter.bestOf} onChange={bestOf => onFilter({ ...filter, bestOf })} />
    <Select aria-label="PrizePicks line type" options={TENNIS_LINE_TYPE_FILTERS} value={lineType ? filter.lineType : 'default'} disabled={!lineType}
      title={lineType ? undefined : 'Line types are PrizePicks payout tiers; choose All sources or PrizePicks to use them'}
      onChange={value => onFilter({ ...filter, lineType: value })} />
  </section>
}
