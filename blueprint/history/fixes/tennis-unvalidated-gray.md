# Fix: unvalidated tennis values are gray

**Type:** Fix
**Branch:** `fix/tennis-unvalidated-gray`

## The problem

Green means a signal passed a pre-registered check, and the home page tells visitors so. No tennis
pick has passed one, yet tennis showed green in four places: the slate digest (EV and the LOCK and
STRONG tiers), the slate table's EV, the match page's EV, and sportsbook EV on the player page. That
player-page EV was also red when negative, and the LEAN tier was amber, which is for injuries only.

The project plan's opening also said the app surfaces only plays worth a bet.

## The fix

- Those values and tiers are gray. Green stays on an adopted line and its margin.
- The digest, match page, player page and legend say the numbers are model estimates, not validated.
- After review (G1-G3): the match page says "Priced pick" instead of "Best bet", an adopted line on the
  player page carries the word "Validated", and the test covers red and amber too.
- After review (C1, C2): a validated under on the player page shows the under's own hit rate, not
  P(over), and the README color key covers track record pages and warnings.
- The README, How it works and the project plan opening match.

Display only: no probability, EV, tier, sort, pick, model version or stored forecast changes.

## Done when

- A test lists the styles using green, red or amber in the four tennis stylesheets: green only on
  adopted lines, red nowhere, amber only on two warning notices.
- Sportsbook lines carry no EV color, positive or negative.
- The slate, match and player pages show the gray values in a browser, on desktop and phone.
- Verify passes.
