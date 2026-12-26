# Feature: Error tracking with Sentry

**From build-plan:** feature 74
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/sentry-error-tracking`
**Worktree:** `.claude/worktrees/74-sentry-error-tracking`

## Goal

Find out when the hosted API throws, without reading Render's logs by hand.
Right now an unhandled exception on `sportapp-api` is a stack trace in a
log stream nobody watches, and a 500 looks to a visitor like an empty page.

`sentry-sdk` on the FastAPI service sends each unhandled exception and
unexpected 5xx response to Sentry, grouped and tagged with the deployed commit,
and Sentry's own email is the alert. Scope is the API only (the owner's choice,
2026-12-01). The web bundle stays as it is.

## In scope

- `sentry-sdk` (with its FastAPI integration) in `api/requirements-api.txt`.
- Two new `Settings` fields:
  - `sentry_dsn: str = ""`. Sentry is off unless it is set, and an empty value
    never initializes the SDK.
  - `render_git_commit: str = ""`. Render sets `RENDER_GIT_COMMIT` on every
    deploy, and it is used as the release.
- A pure module, `app/core/error_tracking.py`, written test-first:
  - `sentry_options(dsn, api_env, release)` returns the `init` keyword
    arguments, or `None` when the DSN is empty.
  - `scrub_event(event, hint)` is the `before_send` hook. It removes request
    headers, cookies, body data and user/IP fields before anything leaves the
    process.
- Initialization in `app/main.py` before the `FastAPI` app is created, only
  when `sentry_options` returns options.
- Privacy and noise settings, all set explicitly rather than left to SDK
  defaults:
  - `send_default_pii=False` and `max_request_body_size="never"`. Ask
    questions and the `X-API-Key` header never leave the process.
  - No performance tracing or profiling: `traces_sample_rate` and
    `profiles_sample_rate` stay unset.
  - `failed_request_status_codes` is 500 to 599 except 503. A 503 is this
    API's deliberate "snapshot missing" or "Ask off" answer, and the 73
    freshness check already watches the snapshots.
  - `environment` comes from `api_env`, and `release` from the Render commit
    when present.
- `render.yaml`: `SENTRY_DSN` with `sync: false`, beside the other
  dashboard-only secrets, for documentation. The value goes in the Render
  dashboard, since Render does not sync blueprint edits.
- Docs: a short "Error tracking" note in `AGENTS.md` under Deploy, setup steps
  in `docs/commands.md`, and the interview guide (if present).

## Out of scope

- The web app (`@sentry/react`), the ingest CLIs and GitHub Actions jobs.
  Actions failures already email the owner, and 73 covers stale data.
- Performance tracing, profiling, session replay and Sentry's logs product.
- Alert routing beyond Sentry's default issue email (Slack and so on).
- Making a DSN mandatory in production. `validate_production_settings` does
  not change, and a deploy without a DSN simply reports nothing.
- Creating the Sentry account or project. That is the owner's step (below).
- Any public route that raises on purpose to test Sentry.

## Build loop

One step at a time. Show the diff and the done-when evidence after each step,
then wait for approval. `/implement` offers a checkpoint commit as a per-step
choice, never automatically. `/complete` makes the feature commit.

## Build steps

- [x] **Step 1 - Options and scrubber (test first).**
  `app/core/error_tracking.py`, with `tests/test_error_tracking.py` written
  first and shown failing. Tests:
  - an empty or whitespace DSN gives `None`
  - a DSN gives `send_default_pii=False`, `max_request_body_size="never"`, no
    trace or profile sample rate, the environment from `api_env`, and the
    release from the commit, or no release when the commit is empty
  - `failed_request_status_codes` holds 500 to 599 but not 503
  - `scrub_event` removes `request.headers`, `request.cookies`,
    `request.data`, `request.env` and `user`, keeps the URL, method,
    exception and stack, and handles an event with no `request` key

  The module stays pure: it returns plain values, and the integration object
  is built in `main.py`.
  *Done when:* the new tests pass and no import of `sentry_sdk` appears in
  `app/core/`.

- [x] **Step 2 - Dependency, settings and initialization.**
  - Pin the latest `sentry-sdk` 2.x in `requirements-api.txt`, checked with
    `pip index versions sentry-sdk` at build time.
  - Add the two `Settings` fields.
  - Initialize in `main.py` with `FastApiIntegration` and
    `StarletteIntegration`, both given the step 1 status codes.
  - Add `sentry-sdk` to the hosted-set assertion in `tests/test_api_install.py`.
  - Measure the import's memory cost: RSS of the API process after startup,
    with and without a dummy DSN, on the 512 MB plan's budget.
  *Done when:*
  - pytest passes.
  - The API starts with no DSN (no Sentry call) and with a dummy DSN.
  - The memory delta is recorded in Evidence, and stays under 15 MB. If it is
    larger, stop and report before going further.

- [x] **Step 3 - Local proof against a real project.**
  The owner creates the Sentry project and puts the DSN in `api/app/.env`.
  Then:
  1. Start the API locally with `api_env=dev`.
  2. Trigger one unhandled exception through a temporary local-only route,
     never committed. A `python -c` that calls `sentry_sdk.capture_exception`
     after the same `init` is an acceptable alternative.
  3. In Sentry, confirm the event's environment and release, a stack trace,
     and no headers, body, cookies or IP.
  4. Confirm a 503 (for example `/ask` with Ask off) creates no event.
  5. Remove the DSN, or leave it for local use.
  *Done when:* the Sentry issue's screenshot or JSON is recorded in Evidence,
  with the scrubbed fields absent.

- [x] **Step 4 - Render wiring and docs.**
  - `SENTRY_DSN` (`sync: false`) in `render.yaml`.
  - `AGENTS.md` Deploy note, `docs/commands.md` setup steps (create the
    project, copy the DSN, set it in the Render dashboard, redeploy), and the
    interview guide.

  Setting the dashboard value and redeploying are the owner's actions, each
  needing a separate yes.
  *Done when:* the docs match the code.

- [x] **Step 5 - Verify.** `npm --prefix web run verify && cd api && python -m pytest`.

## Files / areas

- New: `api/app/core/error_tracking.py`, `api/tests/test_error_tracking.py`
- Edited: `api/app/main.py`, `api/app/config.py`, `api/requirements-api.txt`,
  `api/tests/test_api_install.py`, `render.yaml`, `AGENTS.md`,
  `docs/commands.md`, `blueprint/build-plan.md` (item 74, already added),
  `docs/SportApp-Employer-Interview-Guide.md` (local, untracked, never staged)

## Data / contracts

- **Environment:**
  - `SENTRY_DSN`: optional. Empty means off. It is a secret and is never
    committed.
  - `RENDER_GIT_COMMIT`: set by Render. It is empty locally, so local events
    carry no release.
- **What leaves the process:** exception type, message, stack frames with
  source lines but no local variables, URL path and query, HTTP method, status,
  environment, release and server name.
- **What never leaves:** request headers (including `X-API-Key` and
  `CF-Connecting-IP`), cookies, request bodies (Ask questions), user or IP
  fields, frame local variables, breadcrumbs, and session counts.
- **Local variables are off** (`include_local_variables=False`). The original
  assumption that no request-path local holds a secret was wrong; see Evidence.
- No database, API response or web change.

## Testing

- `app/core/error_tracking.py` is test-first: options for empty and set DSNs,
  status codes, and the scrubber on full and minimal events.
- The `test_api_install.py` assertion covers the hosted dependency.
- Startup with and without a DSN is checked by running the API (Step 2).
  Delivery to Sentry is checked against a real project (Step 3). Neither is
  unit-tested.
- The final gate is the Verify command. CI runs with no DSN, so Sentry stays
  off there.

## Evidence

### Step 1 (2026-12-01)

- `tests/test_error_tracking.py` failed first on the missing module, then 9
  passed.
- The import guard first failed on a docstring that names `sentry_sdk.init`.
  It now checks import lines only.
- `scrub_event` works on a copy, so the SDK's event is never mutated in place.
  `options` is a `SentryOptions` TypedDict, with no `Any`.

### Step 2 (2026-12-01)

- Pinned `sentry-sdk==2.77.0`, the last 2.x. 3.0.2 is out, but the spec
  allows 2.x, and a major upgrade is its own change. Its only dependencies,
  `urllib3` and `certifi`, are already installed. Its `ClientConstructor`
  accepts every option `sentry_options` sets, and its default
  `traces_sample_rate` is `None`, so tracing stays off.
- `main.py` imports the SDK inside `configure_error_tracking` only when a DSN
  is set, so a deploy without one never loads it.
- Startup measured by importing `app.main` and running its lifespan (models
  loaded), 3 runs each, on Windows. The SDK sat in a scratch folder on
  `PYTHONPATH`, not in the shared venv.

| DSN | Sentry active | SDK loaded | Working set | Private |
|---|---|---|---|---|
| none | no | no | 259.2 to 260.0 MB | 1,064 to 1,066 MB |
| dummy | yes | yes | 264.0 to 264.5 MB | 1,070 MB |

  The cost is about 4.5 MB working set and 5 MB private, under the 15 MB
  limit. The absolute numbers are a Windows dev process, not Render's Linux
  RSS. Only the difference carries over.

- Focused tests: `test_error_tracking`, `test_api_install` (now asserting
  `sentry-sdk` in the hosted set), `test_production_settings` and
  `test_ask_route`, 87 passed.

### Privacy fix (2026-12-25)

- The branch was fast-forwarded to `68799ff5` and the work reapplied.
- Running the real app with a fake Sentry transport showed that frame local
  variables carried the Ask question, `CF-Connecting-IP`, `X-API-Key`, cookies
  and the database password. `include_local_variables=False` fixes it.
- The same check under real uvicorn showed the visitor's IP in breadcrumbs, from
  the access log. `scrub_event` now drops breadcrumbs, and
  `auto_session_tracking=False` stops the per-minute session counts.
- Both changes were test-first (1, then 2 failing tests; 9 pass after).
- Recapture under uvicorn: 500, 502 and a failing Ask stream each send events
  with environment and release; 503 and 404 send none; no marker was found.
  A failing Ask question sends two events, the logged error and the exception.

### Steps 4 and 5 (2026-12-25)

- `render.yaml`, `AGENTS.md`, `docs/commands.md` and the local interview guide
  are updated. The dashboard value is still the owner's to set.
- Verify's parts were run separately, in parallel, not as the one command:
  - Web lint, docs lint, 2,095 tests, typecheck and build pass.
  - Ruff passes. pytest: 7,461 passed, 416 skipped (`tests/postgres`, no local
    `TEST_DATABASE_URL`; CI runs them).

### Step 3 (2026-12-25)

- Project `dayshawn/sportapp-api` created with the owner's yes. The app ran under
  uvicorn with the real `init`, a temporary route kept outside the repo, a dead
  database URL and marker values in the request.
- `SPORTAPP-API-1`, `RuntimeError: Sentry test error 1798251312`, arrived with
  environment `dev`, the full commit as release and 31 readable frames.
- Absent from the stored event: request headers, cookies, body, visitor IP, local
  variables, breadcrumbs and the database password.
- Sentry adds a rough location for the sending connection. Here that is the dev
  machine; in production it is Render's server, not the visitor. `server_name`
  is the machine's host name.
- `/ask` with no Anthropic key answered 503 and sent no event.
- Sentry's default high-priority email alert fired 16 seconds later.
- The DSN line in the main checkout's `api/app/.env` is commented out: active, it
  would make local test runs report too.

## Notes for the AI

- Main checkout: master's `current-feature.md` holds the open tennis ELO v4
  fix. At `/complete`, commit master's version of that file unchanged (as 73
  did) so the merge never clobbers it. Work only in this worktree.
- Read every setting through `Settings`. Never read `os.environ`, including
  for `RENDER_GIT_COMMIT`.
- Keep `sentry_sdk` imports out of `app/core/`, so the pure module stays
  testable with no SDK state.
- The memory budget matters: production runs on 512 MB and has crashed from
  memory before (see the Deploy notes in `AGENTS.md`).
- The owner creates the Sentry account and project. Never create one, accept
  terms, or paste the DSN into chat output or committed files.
- Spec-time Verify was not run: the worktree has no `web/node_modules`. Step 5
  runs it.

## Open questions

- None blocking. Step 3 needs the owner's Sentry DSN, and it can wait while
  Steps 1 and 2 are built.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":13016,"specSha256":"592694c83117072fa8350625eedc2a99d0d69de987336f24781b6a40861d4b05","branch":"refs/heads/feature/sentry-error-tracking","head":"4520b4909896273a9b639660b58f617ab4f6a481","baseRef":"refs/heads/master","baseCommit":"68799ff5eef3b9011dd394ff70c7d3ba92789376","sourceTree":"ee239b0937b07139dc45ae390e00b03b80f18b4c","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** 4520b4909896273a9b639660b58f617ab4f6a481
**Base commit:** 68799ff5eef3b9011dd394ff70c7d3ba92789376
**Base ref:** master
**Spec hash:** 592694c83117072fa8350625eedc2a99d0d69de987336f24781b6a40861d4b05
**Prepared by:** claude
**Builder model:** claude-opus-5-6
**Requested reviewer:** claude
**Requested model:** runtime default (exact model not known until reviewer starts)
**Requested execution:** automatic
**Requested at:** 2026-12-26T02:19:26+00:00
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-6
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-26T02:26:39+00:00
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `68799ff5eef3b9011dd394ff70c7d3ba92789376..4520b4909896273a9b639660b58f617ab4f6a481` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `python -m pytest` on `test_error_tracking`, `test_api_install`, `test_production_settings`, `test_rate_limits`, `test_gzip`, `test_admin_session`, `test_write_route_guard` and `test_ask*` (no DSN): pass, 489 passed
- The same tests with a dummy DSN, sentry-sdk 2.77.0 and an in-memory transport: pass, 489 passed
- `python -m ruff check` on the five changed Python files: pass
- `npm run lint:md`: pass, 0 errors
- `git diff --check` over the delta: pass
- Scratch probes of the real app with an in-memory transport and dummy DSN: pass for the privacy and status-code contract, one probe stopped early (see Remaining risk)
- Full pytest suite, web lint, web tests and web build: unavailable (not run in this review)

### Evidence

- Target, merge base with `master`, spec hash and working tree matched the request before review.
- 500, 502 and 504 each reported one event; 503 and 404 reported none. A logged exception behind a 503 still reports, as the docs say.
- Marker API key, visitor IP, cookie, baggage, Ask question, provider key and database password were absent from the events of a failing `/ask` under uvicorn and a failing props route.
- Tracing, profiling, Sentry logs and session items stayed off; only error events reached the transport.
- Outgoing requests carried `sentry-trace` and `baggage` (F-105); a malformed DSN stopped startup (F-106); SQL parameters appeared in a message (F-108).

### Findings

- F-105 (P3, open)
- F-106 (P3, open)
- F-107 (P3, open)
- F-108 (P3, open)

### Remaining risk

- The full Verify command was not run in this review; the spec records its parts passing. Focused tests, Ruff and docs lint were rerun here.
- The uvicorn probe timed out on its database-backed routes with the dummy database; one of them was covered instead by a TestClient probe with a simulated connection failure.
- Delivery to Sentry, its alert email and the 4.5 MB memory figure (measured on Windows) were not re-verified; Render's Linux memory is unmeasured.
- `sentry-sdk` was read and run from the unpacked pin; no vulnerability scan was run.

## Try it now

Sentry is off without a DSN, so the safe local look is the option and scrubber
tests. From `api/` with the venv active:

```text
python -m pytest tests/test_error_tracking.py
```

- **Expect:** 9 passed.
- **After the deploy:** with `SENTRY_DSN` set on `sportapp-api`, new events in the
  Sentry project `sportapp-api` carry environment `production` and the deployed
  commit as their release.
- **Wrong:** any event that shows request headers, a body, a visitor IP, local
  variables or breadcrumbs, or an event for a 503 response.
