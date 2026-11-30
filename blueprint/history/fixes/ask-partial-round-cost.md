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
