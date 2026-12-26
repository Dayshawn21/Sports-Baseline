import { NbaLineOnlyProps } from '~/components/nba/NbaLineOnlyProps'
import { NbaProps } from '~/components/nba/NbaProps'
import { NbaSlateDigest } from '~/components/nba/NbaSlateDigest'
import { GameMarketChips } from '~/components/props/MarketChips'
import GamePropFilters from '~/components/shared/GamePropFilters'
import { useGameMarket } from '~/hooks/useGameMarket'
import { useGamePropFilters } from '~/hooks/useGamePropFilters'
import { useNbaLineOnlyProps, useNbaProps } from '~/hooks/useNba'
import type { NbaGameDetail } from '~/types/nba'
import { mergeMarketCounts } from '~/utils/gameMarket'
import { nbaLineOnlyGroups, nbaMarketLabel } from '~/utils/nbaLineOnly'
import { nbaPlayerPath } from '~/utils/nbaPlayer'
import { nbaPropGroups } from '~/utils/nbaProps'
import { nbaGameGaps, nbaSlateDigest } from '~/utils/nbaSlate'
import { gamePlayerOptions, gamePropRowMatches } from '~/utils/propFilters'

/** The game page's Props tab: one set of filters and market chips over the modelled and other-line tables. */
export function NbaGameProps({ game }: { game: NbaGameDetail }) {
  const { filter, onPlayers, onTeam } = useGamePropFilters(game)
  const props = useNbaProps(game.gameId)
  const other = useNbaLineOnlyProps(game.gameId)
  const playerNames = gamePlayerOptions([...(props.data?.lines ?? []), ...(other.data?.lines ?? [])], game, filter)
  const matches = (row: { playerName: string, team: string | null }) => gamePropRowMatches(row, game, filter)
  const markets = mergeMarketCounts(
    nbaPropGroups(props.data?.lines ?? []).map(group => ({ market: group.market, count: group.cards.filter(matches).length })),
    // Held back until the modelled markets settle, so the page never opens on one of these first.
    nbaLineOnlyGroups(props.isLoading ? [] : other.data?.lines ?? []).map(group => ({ market: group.market, count: group.rows.filter(matches).length })),
  )
  const { view, selectMarket } = useGameMarket(markets, filter.players.length > 0, props.isLoading || other.isLoading)
  const digest = props.data ? nbaSlateDigest(nbaGameGaps(game, props.data.lines, new Date())) : []
  return <div className="nfl-game-main">
    <NbaSlateDigest items={digest} scope="this game" playerPath={item => nbaPlayerPath(item.playerId, { date: game.gameDate, market: item.marketKey })} />
    <GamePropFilters game={game} playerNames={playerNames} filter={filter} onPlayers={onPlayers} onTeam={onTeam} />
    <GameMarketChips markets={markets} label={nbaMarketLabel} selected={view} onSelect={selectMarket} />
    <NbaProps key={`props:${game.gameId}`} game={game} gameDate={game.gameDate} filter={filter} view={view} />
    <NbaLineOnlyProps key={`other:${game.gameId}`} game={game} gameId={game.gameId} startUtc={game.startUtc} gameDate={game.gameDate} filter={filter} view={view} />
  </div>
}
