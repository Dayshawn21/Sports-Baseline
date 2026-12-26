# Fix: Sentry startup and outgoing headers

**Type:** Fix
**Status:** verified
**Branch:** `fix/sentry-startup`

## The problem

Three gaps left after feature 74:

- Nothing in the API's log said whether Sentry was on, so an empty or wrong
  `SENTRY_DSN` in the Render dashboard looked the same as a working one.
- A malformed `SENTRY_DSN` raised `BadDsn` at import and stopped the API (F-106).
- The SDK added trace headers to every outgoing request, Anthropic and Voyage
  calls included, although tracing is off (F-105).

## The fix

- Startup logs `Error tracking on` with the project id, environment and release,
  or `Error tracking off` with the reason. The DSN and its key are never logged.
- The DSN is parsed before `init`; a bad one logs an error and leaves Sentry off.
- `trace_propagation_targets` is empty, so no outgoing request carries the headers.

## Evidence

- Seven tests failed first (`BadDsn`, the missing log lines, and `sentry-trace`
  and `baggage` on an outgoing request), then all passed.
- `tests/test_error_tracking_startup.py` runs the real SDK in a subprocess with an
  in-memory transport, which also covers F-107.

## Not included

F-108 (bound SQL parameters in database error messages) stays open.
