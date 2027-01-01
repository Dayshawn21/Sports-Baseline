import type { Sport } from '~/utils/sportNav'

export interface SlateLegendContent {
  parts: { label: string, text: string }[]
  /** The "What's a pick?" sentences. They condense the old legends and `SPORT_STATUS`; never a stronger claim. */
  pick: string[]
}

const FORWARD_CHECK_GAPS = 'Gaps are reference only and stay gray until a forward check on later games passes for that kind of prop.'

// No clock times here: the period line owns the odds time and its stale marker (57a).
export const SLATE_LEGENDS: Record<Sport, SlateLegendContent> = {
  tennis: tennisLegend('PrizePicks'),
  nfl: {
    parts: [
      { label: 'Market', text: 'DraftKings, else the latest book' },
      { label: 'Model', text: 'Elo spread and total, context only' },
    ],
    pick: [
      'No NFL picks.',
      "A prop gap is the model's projection minus the prop line, in the stat's units; the percentage beside it sizes that gap against a typical line for the stat this week.",
      'Top gaps lists one line per player: lines with 8 or more games of history first, then the largest percentage.',
      FORWARD_CHECK_GAPS,
      'The Model column is nfl-elo-v1\'s spread and total, for context only: the closing line beat it on 2022-25 games held out of its fitting.',
      'In Notes, Q and D count questionable and doubtful players on the injury report.',
    ],
  },
  nba: {
    parts: [
      { label: 'Market', text: 'DraftKings, else the latest book, de-vigged' },
      { label: 'Scores', text: 'the morning after' },
    ],
    pick: [
      'No NBA picks.',
      "A prop gap is the reference projection minus the prop line, in the stat's units; the percentage beside it is that gap as a share of the line.",
      'Largest gaps lists one line per player, by that percentage.',
      FORWARD_CHECK_GAPS,
    ],
  },
  nhl: {
    parts: [
      { label: 'Prices', text: 'full-game, incl. OT and shootouts' },
      { label: 'Goalies, injuries', text: 'ESPN' },
      { label: 'Scores', text: 'after games' },
    ],
    pick: [
      'No picks on this slate; validated prop lines are on the NHL props board.',
      'Prices are stored book prices: DraftKings, else the latest of FanDuel and bet365.',
      'Win probability removes each book\'s margin (de-vig).',
      FORWARD_CHECK_GAPS,
      'Goalies and injuries are ESPN reports, which may miss late changes.',
    ],
  },
  soccer: {
    parts: [
      { label: 'Prices', text: 'Pinnacle, home/draw/away' },
      { label: 'Records', text: 'W-D-L in the league' },
      { label: 'Scores', text: '90 minutes' },
    ],
    pick: [
      'No soccer picks.',
      'Each outcome shows its win probability with the bookmaker\'s margin removed (de-vig), above the stored American price.',
      'A record counts the team\'s league matches this season before the match date.',
      'Scores are the 90-minute result, which is what the three-way price settles on.',
    ],
  },
}

/** Tennis names the active prop source, which an admin can switch. */
export function tennisLegend(sourceLabel: string): SlateLegendContent {
  return {
    parts: [
      { label: 'Props', text: sourceLabel },
      { label: 'Odds', text: 'stored book prices' },
    ],
    pick: [
      'Model lean is the side the model favors in each match, shown gray because it is not a pick.',
      "Gap is the model's win probability minus the market's for the first player listed, in percentage points. It is reference only.",
      'Model = Market means the model gives the same probability as the market price, so it adds no view of its own.',
      'A Total Games or Game Spread pick shows its expected value only when a book price is stored. It is a model estimate, not validated, so it stays gray.',
      'Moneyline picks are off: the model\'s moneyline disagreements lost money against the closing line.',
      'PrizePicks lines stay gray and unranked until a forward check on later matches passes for that kind of line.',
    ],
  }
}
