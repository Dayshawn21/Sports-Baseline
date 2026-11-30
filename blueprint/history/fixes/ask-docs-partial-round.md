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

## Findings

### ask-docs-partial-round/F-84 [P3] closed - The Ask docs still say a cut-off round is not counted

**File:** docs/commands.md:335-340
**Found:** 2026-11-29 by /audit (scope: commit 43d1c7b6; lenses: quality, security, performance, tests)
**Why it matters:** Since F-81 and F-82, a disconnect that cuts a round off adds that round at one request's worst case and logs `partial=1`. The Ask notes still document the log line without `partial=` and end with "A round cut off mid-stream by a disconnect is not counted", which now states the opposite of the code. The hold paragraph above it (lines 322-327) also lists only the release cases.
**Suggested fix:** Add `partial=` to the documented log line and replace the last sentence with what a cut-off round now costs (the finished rounds plus one request's worst case, capped at the hold).
**Resolution:** Fixed on `fix/ask-docs-partial-round` (2026-11-29): `docs/commands.md` now describes the cut-off round charge and documents `partial=` in the log line; the `ask_frames` `finally` comment says `round_in_flight` still marks a cut-off round; the local study guide's limit 5 is rewritten (unstaged). Closed by /audit re-review (2026-11-29, scope: commit 804f2fbb, all lenses): each claim checked against `record_question` and settings (one request $0.003524, hold $0.021144, log line ends `ms= partial=`); the `finally` comment matches the cancel path; the F-82 archive move kept the ledger at 27 entries. One nuance left as is: `start_round()` runs just before the stream opens, so a disconnect while the request is still connecting is charged rather than released, which the doc's "before the stream starts" reads loosely over.
