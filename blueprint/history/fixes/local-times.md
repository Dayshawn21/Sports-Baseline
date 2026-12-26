# Fix: Show times in the visitor's time zone

**Type:** Fix
**Status:** implemented, awaiting review
**Branch:** `fix/local-times`

## The problem

Every time on the site was written in Central, whatever the visitor's zone.

## The fix

- `LOCAL_TZ` and `TZ_LABEL` in `web/src/utils/format.ts` replace `CENTRAL_TZ` and
  the fixed `CT` label. The label is the short name (`ET`, `CT`, `PT`), or the UTC
  offset where there is none.
- A label beside a time uses the offset at that time, so it stays right across
  daylight saving. NFL prime time is still decided in Central, the league schedule.
- A device zone the browser cannot format falls back to Central.
- The tennis slate splits days at the visitor's midnight, and fetches the UTC
  dates that local day spans.
- The slate time column wraps, since `GMT+5:30` does not fit on one line.
- Tests pin `TZ` to America/Chicago in `web/vite.config.ts`.

NBA, NHL and other slate dates still follow the league's own calendar. Ask
Lineform still answers in Central, because the API writes those times.

## Verify

The Verify command, then the slates and prop boards in a US zone and in
Asia/Kolkata.
