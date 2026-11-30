# Fix - Cancelled Ask rounds keep their spend hold

**Type:** Fix
**Fixes:** F-81

### The problem

`run_ask` (`api/app/services/ask/loop.py:117-130`) adds a round's usage only
after `stream.get_final_message()`. When the browser disconnects,
`ask_frames` (`api/app/services/ask/answer_stream.py:115-124`) cancels the task
and calls `record_question`, which sees only finished rounds:

- A cancel during round 2+ settles the reservation to the earlier rounds and
  drops the cut-off round's cost.
- A cancel during round 1 sees `usage.requests == 0` and **releases the whole
  hold**, although Anthropic has already billed the input tokens (system
  prompt and tool definitions, most of a question's cost).

A client that starts questions and disconnects mid-answer can spend without
counting against `ask_daily_spend_cap_usd`. Only the Console monthly limit
stops it.

### The fix

Settle a cut-off round conservatively to the question's hold, which is its
worst-case cost (`question_reserve_usd`), so it can never undercount.

- `AskUsage` (`app/core/ask_messages.py`) gains `round_in_flight: bool`, plus a
  `start_round()` that sets it. `add()` clears it, so it is true only between
  opening a stream and recording that round's usage.
- `run_ask` calls `usage.start_round()` just before `client.messages.stream(...)`.
- `record_question`: when `stop == "cancelled"` and `usage.round_in_flight`,
  settle the reservation to its full `amount_usd` and log the line with
  `partial=1`. Otherwise the behavior stays the same: no requests means release,
  and finished rounds settle to their estimated cost.

Why not read the stream snapshot instead: input tokens arrive with
`message_start`, but output tokens for partial text are not final until
`message_delta`. A snapshot would still undercount, and it needs a stream to
have started at all. The hold is simple and safe, and cancels are rare
enough that overcounting them costs nothing important.

Must not break:

- A disconnect before the body runs still releases (`ReservedStreamingResponse`).
- A provider error before any round finishes (for example a 429 on open) still
  records nothing: the rule applies only to `stop == "cancelled"`.
- A disconnect after a round finishes but before the next stream opens counts
  only the finished rounds.
- `record_question` still runs before any await in the `finally`.

### Build steps

- [x] **Step 1 - hold a cut-off round.** `AskUsage.start_round`/`round_in_flight`,
  the `run_ask` call, and the `record_question` branch. Tests in
  `tests/test_ask_route.py`:
  - A disconnect during round 1 (the `HangingClient`) leaves
    `spend.spent == RESERVE`, `held == 0`, and the log line has `stop=cancelled`
    and `partial=1`.
  - A disconnect during round 2 (`FakeStream` then `HangingStream`) settles to
    `RESERVE`, not the 0.00012 of round 1. This updates
    `test_a_disconnect_after_a_round_records_it_as_cancelled`.
  - A unit test in `tests/` for `AskUsage`: `start_round` sets the flag and
    `add` clears it.

  **Done when:** those tests pass, the existing "never reached Claude" and
  "disconnect before the stream starts" tests still pass unchanged, and
  `python -m pytest tests/test_ask_route.py tests/test_ask_loop.py` is green.

### Verify

- `cd api && .venv\Scripts\python.exe -m pytest tests/test_ask_route.py tests/test_ask_loop.py`
- Then the full Verify command. The last review's full `pytest` run stalled, so
  if it stalls again, run the API half on its own and report where it stopped.
- Not verified here: real Anthropic billing on a cancelled stream (that needs a
  paid request and separate approval).

## Findings

### ask-cancel-hold/F-81 [P2] closed - Cancelling a partial Ask round releases its spend reservation without counting the round

**File:** api/app/services/ask/loop.py:126; api/app/services/ask/answer_stream.py:52
**Found:** 2026-11-29 by /audit (scope: full, partial coverage; lenses: quality, security, performance, tests)
**Why it matters:** `run_ask` adds usage only after the entire provider stream finishes and `get_final_message()` returns. A disconnect while text is being generated cancels that round before `usage.add`. `ask_frames` then settles only previous completed rounds; if the first round was interrupted, `record_question` releases the entire hold and logs no request even though text has already been generated. Repeated partial cancellations therefore undercount activity against the in-memory spend cap. Existing cancellation tests cover silence and previously completed rounds, not partial usage in the interrupted round. Actual provider billing was not measured.
**Suggested fix:** Track usage from provider stream events or snapshots during the round and settle it on cancellation. If final usage is unavailable after a request starts, conservatively retain the appropriate reservation rather than treating it as a request that never reached the provider. Add a partial-stream cancellation regression case with a fake provider.
**Resolution:** Fixed on `fix/ask-cancel-hold` (2026-11-29): `AskUsage.round_in_flight` is set when a round's stream opens and cleared when its usage is added; a cancel with a round in flight settles the full worst-case hold (`partial=1` in the log). Regression tests for a cancel in round 1 and round 2 in `tests/test_ask_route.py`. Closed by /audit re-review (2026-11-29): a round is flagged from `start_round()` until `add()`, with no await between `get_final_message` and `add`; cancels between rounds count only finished rounds; a 429 on open still releases (rule applies only to `cancelled`); the hold covers counted plus partial rounds, so it cannot undercount. Two refinements tracked as F-82 and F-83.
