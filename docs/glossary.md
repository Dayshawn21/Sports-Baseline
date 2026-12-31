# Lineform glossary

Short definitions of the betting terms Lineform uses, and how the app applies
each one. Lineform shows these numbers for reference; it does not tell anyone
what to bet.

## Edge

Edge is how far the model disagrees with the market. For a win probability it
is the model's probability minus the market's de-vigged probability for the
same side: a model at 58% against a market at 52% is a 6-point edge. For a prop
projection it is the projection minus the line: a projection of 24.5 points on
a 22.5 line is an edge of +2.0.

An edge is a disagreement, not proof of value. Lineform treats a model's edge
as real only after a check that was written down before any results were
scored says the model beats the market. Until then the edge is shown in gray
as reference, never colored, ranked or picked. Tennis validation found that the
market was not beaten, so tennis moneyline picks are off and the served tennis
model is anchored to the market.

## CLV

CLV (closing line value) asks whether the market moved toward the model between
the time of the prediction and the start of the game. If the model said a side
was more likely than the market did, and the closing price then moved toward
the model, that is positive CLV. Closing prices hold the most information a
market will have, so beating them often is a sign of a real edge even before
enough results come in.

Lineform measures CLV in two places: the tennis grading report counts how often
the market moved toward the model, and the NFL game-line check compares the
model's spread and total with the entry and closing lines. Both are read-only
reports; neither colors or ranks anything on its own.

## ELO

ELO is a rating system: every player or team has a number, the winner of a
match takes points from the loser, and an upset moves more points than an
expected result. The gap between two ratings converts into a win probability.

In tennis, ELO ratings, overall and by surface (hard, clay, grass), are one
input to the blend beside a logistic regression and the market. ATP and WTA
forecasts use ratings Lineform computes from its own match results. Challenger
forecasts use TennisAbstract's published ratings. A third ELO, built from
TennisMyLife results, is stored separately and is not served. In the NFL, a team ELO (`nfl-elo-v1`) drives the game-line
spread and win probability, which are shown muted as reference.

## De-vig

A bookmaker's prices include a margin, called the vig. Convert both sides of a
two-way price to probabilities and they add up to more than 100%; the excess is
the overround. De-vigging removes it so the two sides add up to exactly 100%,
which gives the market's fair estimate of each side.

Lineform de-vigs a two-way market by dividing each side's implied probability by
their total. For example, -110 on both sides implies 52.4% each, 104.8% in all,
and de-vigs to 50% each. The de-vigged probability is the market number that
edges are measured against and the market input to the tennis blend.
