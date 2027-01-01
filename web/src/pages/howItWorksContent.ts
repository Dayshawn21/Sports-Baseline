import type { SPORTS } from '~/utils/sportNav'

export type SportCode = (typeof SPORTS)[number]['code']

export interface SportStatus {
  model: string
  picks: string
  reference: string
  status: string
}

// The one place the page states what each sport serves. An item that changes a
// sport's picks (25c, 27h, an NBA adoption, tennis moneylines back on) updates it.
export const SPORT_STATUS: Record<SportCode, SportStatus> = {
  tennis: {
    model: 'With odds: the latest stored market price, adjusted by an ELO term when both players have a usable rating, with weights fitted on 2022 closing prices and checked once on 2023-2025. Without odds: ELO blended with a logistic regression, or whichever of the two is available.',
    picks: 'Total Games and Game Spread picks with a book price and expected value, plus set-score, total-sets, win-a-set and serve picks from the model alone, with no price or expected value. None has passed a pre-registered check.',
    reference: 'Moneyline picks are off: the model\'s moneyline disagreements lost money against the closing line.',
    status: 'PrizePicks props carry no confidence tier: each line shows its projection and P(over) against the payout\'s break-even, gray and unranked unless a forward check of lines frozen before each match adopts its slice; only adopted lines are ranked and shown green.',
  },
  nfl: {
    model: 'Player-history prop projections; ELO-based game lines.',
    picks: 'None.',
    reference: 'Prop edges, the game-line model, and the best available price beside a fair price.',
    status: 'The prop model graded below the 57.7% break-even, so its edges stay gray. Forward checks of the prop ranking and of game-line movement are still accruing.',
  },
  nba: {
    model: 'A player\'s average over their last 20 games, with an over probability for assists.',
    picks: 'None.',
    reference: 'Projections, gaps to the line, and the assists over probability.',
    status: 'The forward ranking check is accruing from the 2026-27 season.',
  },
  nhl: {
    model: 'A reference prop projection from each player\'s recent games, with an over probability for shots on goal, time on ice, goals allowed and faceoffs won.',
    picks: 'Goblin overs that beat the payout\'s break-even by at least 3 points, while that kind of line holds an adopted forward check.',
    reference: 'Projections, gaps to the line and those over probabilities, beside stored full-game book prices, per-book market win probability and line movement. A goalie line shows a projection only for an Expected or Confirmed starter.',
    status: 'Lines are frozen before puck drop and graded by a forward check. On 2026-27 lines, goblin overs passed, standard unders and demon overs failed, and standard overs are still accruing, so everything but goblin overs stays gray. The break-even assumes a goblin leg pays 1.32x, because PrizePicks does not publish leg payouts. Goalie and injury reports are ESPN snapshots that may miss late changes, and an empty injury report does not establish availability.',
  },
  soccer: {
    model: 'None. A team-strength model was backtested against closing prices and did not pass, so nothing from it is shown.',
    picks: 'None.',
    reference: 'Premier League, LaLiga, Bundesliga, Serie A, Ligue 1 and MLS regular-season matches with each team\'s win-draw-loss record in its league, and, for the five European leagues, Pinnacle\'s home, draw and away price with the margin removed, beside that match\'s own price movement.',
    status: 'Scores are the 90-minute result, which is what the three-way price settles on. Prices are hidden on the public demo until the data provider agrees to their display.',
  },
}
