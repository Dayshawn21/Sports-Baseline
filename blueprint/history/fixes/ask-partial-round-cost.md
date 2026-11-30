# Fix - A cut-off Ask round costs one request's worst case

**Type:** Fix
**Fixes:** F-82

### The problem

The F-81 repair (`api/app/services/ask/answer_stream.py:55`) settles a cancel
with a round in flight to `reservation.amount_usd`. That is the worst case for
all `ask_max_tool_iterations + 1` requests: $0.021 with the current settings,
when one request's worst case is $0.0035 (20,000 input tokens at the
cache-write rate plus 2,048 output tokens). Closing the drawer mid-answer is
ordinary use, and each time it charges about 6x what the cut-off round could
have cost. About 47 such cancels exhaust the $1 daily cap.

### The fix

In `record_question`, when `partial`:

    cost = min(
        estimate_cost_usd(usage, prices) + max_question_cost_usd(prices, 1, settings.ask_max_tokens),
        reservation.amount_usd,
    )

- The finished rounds count at their estimated cost, as before F-81.
- The cut-off round counts at one request's worst case, using the same
  `max_question_cost_usd` and input-size assumption the hold itself uses, so the
  charge stays at or above the truth wherever the hold does.
- The `min` keeps the settled amount within the hold, so a settle never
  charges more than was reserved.

Must not break:

- A cancel with no round in flight, a 429 on open, and a disconnect before the
  body runs: none of these change.
- The `partial=1` log marker and the "before any await" placement.
- F-83 (mid-stream provider errors) stays out of scope.

### Build steps

- [x] **Step 1 - charge one request's worst case.** Change the `partial` cost
  in `record_question`. Update the two cancel tests in
  `tests/test_ask_route.py`, computing the expected values from
  `max_question_cost_usd(SETTINGS.ask_prices, 1, SETTINGS.ask_max_tokens)`
  rather than hard-coding them:
  - A cancel in round 1 settles to one request's worst case.
  - A cancel in round 2 settles to round 1's 0.00012 plus one request's worst
    case.
  - New: a cancel with a reservation smaller than that sum settles to the
    reservation.

  **Done when:** those tests and the rest of the Ask tests pass.

### Verify

- `cd api && .venv\Scripts\python.exe -m pytest tests/test_ask_route.py tests/test_ask_loop.py tests/test_ask_messages.py`
- Then the full Verify command.
- Not verified: real Anthropic billing on a cancelled stream (a paid request).

## Findings

### ask-partial-round-cost/F-82 [P3] closed - A cut-off Ask round settles the whole question's hold, not one round's worst case

**File:** api/app/services/ask/answer_stream.py:55
**Found:** 2026-11-29 by /audit (scope: commits 9089f261 + de801eac; lenses: quality, security, performance, tests)
**Why it matters:** The F-81 repair settles a cancel with a round in flight to `reservation.amount_usd`, the worst case for all `ask_max_tool_iterations + 1` requests (about $0.021 with the current settings). A user closing the drawer mid-answer is ordinary, and each such cancel now charges about 6x a single round's worst case (about $0.0035) and roughly 10x a typical question's real cost. That is safe (never undercounts), but benign cancels burn the $1 daily cap faster than needed: about 47 cancels a day exhaust it.
**Suggested fix:** Settle to the counted rounds' estimated cost plus one request's worst case (`max_question_cost_usd(prices, 1, max_tokens)`), capped at the hold. That bound is still never below the truth under the hold's own input-size assumption. Add a test asserting the round-2 cancel settles to round 1 plus one request's worst case.
**Resolution:** Fixed on `fix/ask-partial-round-cost` (2026-11-29): a cut-off round now settles the finished rounds' estimated cost plus one request's worst case (`max_question_cost_usd(prices, 1, ask_max_tokens)`, about $0.0035), capped at the hold. Tests cover a cancel in round 1, round 2, and the cap. Closed by /audit re-review (2026-11-29, scope: commit 43d1c7b6, all lenses): the partial charge is the counted rounds' exact estimate plus `max_question_cost_usd(prices, 1, ask_max_tokens)`, the hold's own per-request bound (20,000 input tokens at the dearer rate against a typical 3,600), so it is never weaker than the hold; `min` keeps it within the reservation; the logged cost is the settled one; the round-1, round-2 and cap tests derive their expectations from settings. Doc drift left since F-81 is tracked as F-84.
