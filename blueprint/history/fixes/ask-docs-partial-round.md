# Fix - Ask docs describe the cut-off round charge

**Type:** Fix
**Fixes:** F-84

### The problem

Since F-81 and F-82, a disconnect that cuts a round off adds that round at one
request's worst case, capped at the hold, and logs `partial=1`. Three places
still describe the old behavior:

- `docs/commands.md:322-340` (Ask guardrails): the hold paragraph lists only the
  release cases, the documented log line has no `partial=`, and the notes end
  with "A round cut off mid-stream by a disconnect is not counted".
- `api/app/services/ask/answer_stream.py` (`ask_frames` `finally`): the comment
  says usage is final once the task is cancelled because "a round it cuts off
  is never added", which no longer explains why `record_question` runs before
  any await.
- `docs/ask-lineform-study-guide.md:741` (local and untracked): known limit 5,
  "Cancelled rounds are undercounted".

### The fix

- `docs/commands.md`: in the hold paragraph, add that a disconnect cutting a
  round off settles the finished rounds' estimate plus one request's worst
  case, capped at the hold. Add `partial=` to the log line, with what `1` means,
  and drop the "not counted" sentence.
- `answer_stream.py`: reword the comment so it says what the code relies on.
  Once the task is cancelled, nothing else is added, so usage and
  `round_in_flight` are final at this point. No code change.
- Study guide: rewrite limit 5 to the current rule, keep F-83 (mid-stream
  provider errors still count only finished rounds) as the remaining gap, and
  fix its pointer to the `finally` comment. The file is untracked, so edit it
  on disk and never stage it.

Must not break: anything. This is text only, apart from one code comment.

### Build steps

- [x] **Step 1 - update the three descriptions.** The edits above.
  **Done when:** the commands.md section and the study guide match
  `record_question` (release cases, partial charge, `partial=` in the log), the
  comment is accurate, and `git status` shows the study guide still untracked.

### Verify

- Read the diff against `record_question` in `answer_stream.py`.
- Run the Ask tests (the comment edit touches a source file):
  `cd api && .venv\Scripts\python.exe -m pytest tests/test_ask_route.py -q`
- Then the full Verify command before `/complete`.
