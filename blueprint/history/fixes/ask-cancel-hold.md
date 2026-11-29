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
