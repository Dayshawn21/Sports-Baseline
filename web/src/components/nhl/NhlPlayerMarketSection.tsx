import { NhlPlayerEvidence } from '~/components/nhl/NhlPlayerEvidence'
import { NhlPlayerFormSection } from '~/components/nhl/NhlPlayerFormSection'
import { ValidatedTag } from '~/components/props/PropRows'
import { PlayerEvidence } from '~/components/shared/PlayerEvidence'
import { PlayerLinesTable, type PlayerLinesRow } from '~/components/shared/PlayerLinesTable'
import { PlayerProjectionHero } from '~/components/shared/PlayerProjectionHero'
import { useNow } from '~/hooks/useNow'
import type { NhlPlayerMarket, NhlPlayerProps } from '~/types/nhl'
import { nhlTimeLabel } from '~/utils/nhlGame'
import { nhlMarketLabel, nhlPropLineLabel } from '~/utils/nhlLineOnly'
import { ODDS_TYPE_LABELS } from '~/utils/nflLabels'
import {
  NHL_MARGIN_NOTE, NHL_PROBABILITY_CAPTION, NHL_PROBABILITY_PICK_CAPTION, NHL_PROJECTION_CAPTION, nhlGapLabel, nhlLineProbabilityNote,
  nhlPercentLabel, nhlProbabilityNote,
} from '~/utils/nhlProjection'
import { nhlProjectionHero, nhlRungPick, type NhlRungPick } from '~/utils/nhlPlayer'
import { nhlPicksLead } from '~/utils/nhlPropBoard'

function PickValue({ pick }: { pick: NhlRungPick }) {
  return <span className="player-lines__pick">{pick.probability}<small>{pick.margin}</small></span>
}

function Rungs({ market, startUtc }: { market: NhlPlayerMarket, startUtc: string | null }) {
  const now = useNow()
  const picks = market.lines.map(rung => nhlRungPick(rung, startUtc, now))
  const lead = nhlPicksLead(picks.filter(pick => pick !== null))
  const covers = market.lines.some(rung => rung.pOver !== null || nhlLineProbabilityNote(rung.flags) !== null)
  const weakNote = nhlProbabilityNote(market.market)
  const rows: PlayerLinesRow[] = market.lines.map((rung, index) => {
    const note = nhlLineProbabilityNote(rung.flags)
    const pick = picks[index]
    return {
      // A feed can store the same tier and line twice, so the position keeps the key unique.
      key: `${rung.oddsType}-${rung.line}-${index}`,
      type: ODDS_TYPE_LABELS[rung.oddsType] ?? rung.oddsType,
      tag: pick && <ValidatedTag />,
      line: nhlPropLineLabel(market.market, rung.line),
      gap: nhlGapLabel(rung.gap),
      pOver: pick?.side === 'over' ? <PickValue pick={pick} /> : <>{nhlPercentLabel(rung.pOver)}{note && <small>{note}</small>}</>,
      pUnder: pick?.side === 'under' ? <PickValue pick={pick} /> : nhlPercentLabel(rung.pUnder),
      trailing: [{ content: <time dateTime={rung.fetchedAt}>{nhlTimeLabel(rung.fetchedAt, true)}</time> }],
    }
  })
  return <PlayerLinesTable columns={covers ? ['gap', 'pOver', 'pUnder'] : ['gap']} trailing={['Updated']} rows={rows}
    intro={<>
      {lead !== null && <p className="player-lines__intro">{lead} {NHL_MARGIN_NOTE}</p>}
      {covers && <p className="player-lines__intro">{lead === null ? NHL_PROBABILITY_CAPTION : NHL_PROBABILITY_PICK_CAPTION}.{weakNote && ` ${weakNote}`}</p>}
    </>} />
}

/** One market's tab on the player page: the lines on offer beside the gray reference projection and, where the fit covers the market, a P(over) per line. Only a line the server adopted is a pick, tagged Validated and green; the projection never is. */
export function NhlPlayerMarketSection({ id, player, market }: { id: string, player: NhlPlayerProps, market: NhlPlayerMarket }) {
  return <section id={id} className="nfl-player-card nfl-player-prop" aria-labelledby={`${id}-title`}>
    <div className="nfl-player-card__head">
      <h3 id={`${id}-title`} className="nfl-player-prop__title">{nhlMarketLabel(market.market)}</h3>
      <span className="nfl-player-muted">{NHL_PROJECTION_CAPTION}.</span>
    </div>
    <div className="nfl-player-prop__body player-market">
      <PlayerProjectionHero hero={nhlProjectionHero(market)} />
      <NhlPlayerFormSection market={market} opponent={player.opponent} />
      <Rungs market={market} startUtc={player.game?.startUtc ?? null} />
      <PlayerEvidence contents="Injury report, starting goalies">
        <NhlPlayerEvidence player={player} now={new Date()} />
      </PlayerEvidence>
    </div>
  </section>
}
