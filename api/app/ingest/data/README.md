# TennisMyLife ELO identity registry

Reviewed inputs for `python -m app.ingest.tennis_elo` (build-plan 41b, Step 4b).
They normalize provider identities before deduplication, replay and local
mapping. They never modify `players`, `player_aliases`, `player_elo` or any
match link.

**Status:** every tracked row is verified and applied by the ingest (67 aliases,
13 local overrides and 17 row corrections on 2026-12-30). On 2026-10-20 the owner delegated the remaining seven decisions
("Do what you think is best"). The six local overrides follow the established
rule; Ilagan now has independent official result corroboration (below).
This review does not approve a database write.

## Files

- `tennis_elo_identities.csv` maps a raw `(namespace, raw_provider_id)` to a
  `canonical_provider_id` in the same namespace. An ID absent from the file is
  its own canonical key. Canonical keys never cross ATP/WTA.
- `tennis_elo_local_overrides.csv` pins a canonical provider identity to one
  local `players.id` when its provider names resolve to several local rows.
- `tennis_elo_row_corrections.csv` fixes one player's ID on one match, keyed by
  `(namespace, event_id, round, player_name, wrong_provider_id)`. Use it when the
  provider files a match under another real player's ID: an alias would move that
  player's whole history. It applies before aliases, and stops applying when the
  provider's ID or name for that row changes. A registry change like any other,
  it cannot be amended after activation.
- `tennis_elo_identity_amendments.csv` holds verified rows appended after
  activation, under a pinned identity contract only (see "Identity
  amendments" below). It is empty while the active experiment pins no
  contract, and any row there stops both the refresh and the freeze.

`status` is `verified` or `proposed`. Only `verified` rows may be applied; a
`proposed` row stays blocking until the owner decides it.

## Canonical key rule

Within a group, the canonical ID is the one with the most admitted matches in
the audited manifest, ties broken by earliest provider date, then the ID
string. It is a stable label, not a claim that one ID scheme is "correct".

## What the audit found

Audited manifest `8ce25f5b...37a7` (27 files, 71,346 unique admitted matches,
2,755 provider identities), including every untracked opponent.

- **WTA renumbering.** In 2026 TennisMyLife began filing some players under
  their WTA-official player IDs (`3xxxxx`) instead of the legacy `2xxxxx` IDs.
  Queen's Club and 's-Hertogenbosch 2026 use official IDs for every player;
  about fifteen other 2026 events mix in a few. 73 official IDs appear; 51
  pair with a legacy ID by exact name, 6 more by spelling-normalized name.
- **Provider ID errors.** WTA `200035` (one Stuttgart 2026 row for Shuai
  Zhang) is officially another player's ID; the row's age, country and the
  independent local livetennis match confirm it is Zhang. Three US Open 2026
  rows (Quevedo, Stoiana, Brantmeier) use one-off IDs.
- **ATP.** Two spelling/ID forks: Hernandez-Aguila (`A0JF`, `H811`) and
  Ilagan (`I0A0`, `I0B0`).

## Evidence standard

The standard provider-alias evidence requires all of these:

1. Same normalized name, or the same name after removing spaces, hyphens and
   token order, in the same namespace.
2. Birth dates implied by the provider's own `*_age` column and
   `tourney_date` agree within 2 days. Observed spread: 0 or 1 day for all 59.
3. Same country, allowing a recorded nationality switch with an identical
   birth date (Kasatkina RUS/AUS, Rakhimova and Kudermetova RUS/UZB, Quevedo
   USA/ESP) or a missing country.
4. The IDs never appear in the same event and never play each other, so a
   merge cannot create a self-match.

Ilagan is a documented exception to the age requirement: both raw-ID results
are corroborated by the official tournament draw, with ATP's indexed result
identifying the canonical ID. Local overrides use the separate rule below;
known local birth-date discrepancies remain recorded and unmodified.

Spot checks against official WTA profiles (checked 2026-10-20) matched the
implied birth date for 324166 Rybakina, 318711 Sherif, 311779 Zhang, 329512
Brantmeier, 321157 Burillo, 323119 Bulgaru, 327252 Ku, 322417 Ma, 330970
Rakotomanga Rajaonah and 313169 Begu.

ATP profile pages are not evidence: they render whatever name the URL slug
carries, for any ID.

## Not merged

- **ATP `C0KH` / `P0IL` (Julio Cesar Porras).** Different countries (ARG,
  ESP), no age data. Kept as two identities; neither maps to a local player.
- **18 official WTA IDs with no legacy partner** (for example Yihan Qu,
  Kristina Liutova). No same-person candidate; they stay standalone.
- **Name-token false positives** such as Elena Micic and Elena Rybakina,
  Vivian Wolff and Vivian Yang, Jana and Alena Kovackova.

## Final seven decisions (2026-10-20)

- **ATP `I0A0` to `I0B0` (Andre Ilagan).** Same name and country (USA); the
  two Washington qualifying matches (2026-07-27) fall in a gap in `I0B0`'s
  schedule. No age data on `I0A0`. The [official Washington qualifying draw](https://www.protennislive.com/posting/2026/418/qs.pdf)
  confirms both cached results: Ilagan beat Bertola 7-5 7-6(2), then lost to
  Giron 6-3 7-6(2). [ATP's indexed Washington results](https://www.atptour.com/en/scores/current/washington/418/results?gsid=f2c28d95-f94e-4817-bf2e-1d90e1f80dee)
  identify Ilagan as `i0b0` in the Bertola result. The live ATP page returned
  403; the indexed result and accessible official PDF were checked on
  2026-10-20. Accepted on this result-level evidence, not a profile URL slug.
- **Six local overrides for the spelling-fork merges** (Begu, Burillo,
  Bulgaru, Ma, Ku, Rakotomanga Rajaonah). Merging their provider IDs joins
  two name variants, and each variant resolves to a different local row.
  Each override targets the row with the `livetennis_id` and most local
  matches, the same rule as the approved overrides. Found by the first
  normalized dry run, after the registry draft was reviewed.

## Local tour labels

From v5, an `ATP` provider identity links to local rows labelled `ATP` or
`CHALLENGER`, because men first seen in a Challenger draw keep that label. Up to
v4 those men never got a candidate rating. `WTA` links to `WTA` rows only. An
exact name wins over an alias, and one name held by two local rows is a
conflict. The experiment pins do not hash this code, so changing it needs a new
identity version and a new experiment. The labels are `LOCAL_TOURS` in
`app/core/tennismylife.py`, shared with the box-score ingest.

## Local overrides

Each override targets the local row that carries the `livetennis_id`, so the
candidate rating lands on the player that upcoming matches link to. The other
local rows keep their data and simply receive no candidate snapshot.

| Provider | Local rows | Target | Why |
|---|---|---|---|
| ATP `T0BW` James (Kent) Trotter | 275, 108300 | 108300 | livetennis 479, 49 matches and latest; birth date and country exact |
| ATP `B0GI` Alexandr / Alexander Binda | 465, 73871 | 465 | livetennis 656, 19 of 22 matches and latest; local birth date discrepancy recorded |
| ATP `B0V0` Nikita Belozertsev / Bilozertsev | 24877, 64337 | 64337 | livetennis 934, 9 of 10 matches and latest, birth date exact |
| ATP `D0LJ` Diego Dedura(-Palomero) | 138604, 419, 17602 | 138604 | livetennis 330, latest matches, birth date 2008-03-12 vs implied 2008-03-13 |
| WTA `213873` Gabriela (Andrea) Knutson | 2503, 53141 | 53141 | livetennis 805, all local matches; its stored birth date (1989) disagrees with the provider's (1997), recorded, not corrected |
| WTA `216133` Xinyu / Xin Yu Wang | 2153, 9331 | 9331 | livetennis 791, all local matches, birth date exact |
| WTA `201593` Irina-Camelia Begu | 2147, 65719 | 65719 | livetennis 987, all local matches; local birth dates disagree with provider/profile, recorded in CSV |
| WTA `213706` Irene Burillo | 2664, 32240 | 2664 | livetennis 241, 40 of 45 matches and latest; local birth date discrepancy recorded |
| WTA `214480` Miriam Bulgaru | 2556, 91667 | 2556 | livetennis 1577, 39 of 40 matches; local birth date discrepancy recorded |
| WTA `215946` Yexin Ma | 2547, 74631 | 74631 | livetennis 1099, all local matches, birth date exact |
| WTA `220454` Yeonwoo Ku | 2507, 92193 | 92193 | livetennis 1589, all local matches, birth date exact |
| WTA `239456` Tiantsoa Rakotomanga Rajaonah | 2370, 9335 | 2370 | livetennis 281, 30 of 39 matches and latest; local birth date discrepancy recorded |

## Changing this registry

Before activation, any edit invalidates an uncommitted reviewed manifest. After
activation, the three base CSVs never change while the experiment runs.

- **No contract pinned** (v3): any registry change needs a new normalization
  version and a separate experiment review, closing the running experiment.
- **Contract pinned** (from v4): a new verified alias or override that meets
  the contract goes into the amendments file instead, and accrual continues.
  Anything else still closes the experiment.

New conflicts found by a daily dry run block the write until reviewed here.

## Shadow experiment pins

`tennis_elo_experiment.json` pins the identity registry, frozen coefficients,
reliability/staleness gates and incumbent model versions for
`python -m app.ingest.tennis_elo_comparison --dry-run`.

`activated_at: null` means inactive. Preview counts can show available pairs,
but none are forward observations and `--write` refuses to activate the
experiment. Activation requires a separate reviewed timestamp. Its first
eligible date is the next full UTC day after activation and spec approval;
a complete candidate snapshot from that day is required before freezing.
The config hash is copied into pairs and coverage attempts, so later pin
changes stop accrual even when the previous cycle had only missing-source
skips. Never update this file automatically to match a changed runtime.

### Experiment history

| Experiment | Identity version | Status |
|---|---|---|
| `tennis-elo-source-v1` | `tennis-elo-identities-v1` | Closed 2026-10-29, stopped with no verdict. Activated 2026-10-21; the WTA alias fix (`e4fe60b7`) changed the registry and stopped accrual on 2026-10-28. Its 52 pairs and 6 freeze cycles stay stored unchanged and are never pooled with v2 or scored. |
| `tennis-elo-source-v2` | `tennis-elo-identities-v2` | Closed 2026-11-06, stopped with no verdict and no rows. Activated 2026-10-29T20:00:36Z, but its `identity_sha256` was hashed from a Windows CRLF checkout of the registry, so the Linux runner never matched it and every scheduled freeze from 2026-10-30 stopped on the pin guard. No v2 freeze cycle or comparison was ever stored. |
| `tennis-elo-source-v3` | `tennis-elo-identities-v3` | Closed 2026-11-29, stopped with no verdict. Pinned 2026-11-06 after the Rajeshwaran Revathi alias (`WTA 266722 -> 266652`), activated 2026-11-06T19:56:33Z. From 2026-11-21 TennisMyLife renumbered Lisa Zaar and Nauhany Vitoria Leme Da Silva on their BJK Cup play-off rows, so every candidate refresh blocked. Its rows stay stored unchanged and are never pooled with v4 or scored. |
| `tennis-elo-source-v4` | `tennis-elo-identities-v4` | Pinned 2026-11-29 with the two aliases (`WTA 323018 -> 221369`, `WTA 267382 -> 266644`) in the base and `identity_contract` `tennis-elo-identity-contract-v1`. Coefficient, gate and incumbent pins are unchanged from v3; the rule adds only the `identity` entry. Activated 2026-12-02T04:19:55Z (owner-approved); first eligible UTC day 2026-12-03. Closed by v5, stopped with no verdict: Challenger-labelled men could not get a rating, so its Challenger coverage (34 of 75) could not realistically reach 90%. Its rows stay stored unchanged and are never pooled with v5 or scored. |
| `tennis-elo-source-v5` | `tennis-elo-identities-v5` | Pinned 2026-12-26 with the wider local tour labels and three overrides (`ATP T0BW -> 108300`, `B0GI -> 465`, `B0V0 -> 64337`). Contract, coefficient and gate pins are unchanged from v4; the rule changes only the experiment name. Re-pinned before activation, with no rows stored, to the logistic model 76a serves (ATP and WTA `ensemble-v3+logit-v1`). Re-pinned again on 2026-12-30, still inactive with no rows, for the 17 row corrections and the Tobon alias (`ATP T133 -> T0I3`) that TennisMyLife's 2026-12-28 to 12-30 rewrite made necessary; evidence in `docs/tennis-wrong-ids-review.md`. Inactive until a reviewed activation, which needs migration `0062` and 76a live first. |

v5 pins the identity contract, so a later verified alias or override goes into
`tennis_elo_identity_amendments.csv` with a future `effective_from` and accrual
continues. Anything outside the contract still closes v5.

### Identity amendments

Under contract v1 (`app/core/tennis_elo.py`, `check_amendments`), a row in
`tennis_elo_identity_amendments.csv` (`namespace,kind,provider_id,target,effective_from,evidence`)
is admitted only if:

1. `kind` is `alias` (raw ID to canonical ID) or `override` (canonical ID to
   local `players.id`). There is no `status` column: commit only verified rows.
2. It adds a new key. An alias's raw ID is not already a base or amended
   alias, a canonical ID, or an overridden key. An alias's target is not an
   alias anywhere. An override's key is not overridden or aliased, and its
   local ID is not another override's target.
3. Its `effective_from` is after the activation UTC day, and rows stay in
   `effective_from` order. Always use a **future** UTC day: a row dated today,
   committed after the 11:00 UTC refresh, costs that day's freeze (a
   one-day `invalid_daily_snapshot` coverage miss).
4. Its evidence meets the standard above with no exceptions. A judgment-based
   case like Ilagan needs a new experiment version.
5. The base has no `proposed` rows. A proposed row has no effect, so the
   contract cannot tell whether an amendment re-decides it.

Each day replays with the base plus the amendments in effect. The manifest,
every frozen pair and every coverage attempt record that set's count and
digest; the freeze stops if any stored set is no longer the head of the file.
**Never edit, reorder or delete an amendment row.** A violation stops accrual
for review, exactly like a changed pin. The report's identity pin stays the
base digest; at v4, `RULE` adds a context-only sensitivity line excluding
pairs that involve an amended player.

Pins must hash the same bytes the runner reads. `.gitattributes` checks the
registry CSVs out with LF on every platform, and
`test_registry_files_are_checked_out_with_lf_so_every_platform_hashes_the_same_bytes`
fails on a CRLF working copy. Re-check out the registry CSVs before deriving
pins on a checkout that predates that rule.

The workflow cache keys hash `core/tennis_elo.py`, `ingest/tennis_elo.py` and
the four registry CSVs. A push that changes any of them between the 11:00 UTC
refresh and the 13:30 UTC freeze makes that day's freeze miss the cache, so
push outside that window.

## Scheduled handoff and recovery

The 11:00 UTC TennisMyLife workflow starts an isolated candidate refresh after
the existing box-score job succeeds. The 13:30 UTC prediction workflow starts
the shadow job after predictions and existing prop snapshots succeed. The
`tennis-elo` and `tennis-elo-comparison` dispatch choices run just the selected
new job. Each has its own non-cancelling concurrency group; database locks and
immutable daily/cycle contracts also protect local and runner retries.

The jobs restore exactly the same UTC-day, implementation and identity-keyed
Actions cache containing `files/` and `manifests/`. Refresh shares the cache
only after `--check-snapshot` verifies the entire stored roster and original
source-file hashes. No previous-day cache is accepted. A cache is disposable:
if today's database roster already exists but its originals are unavailable,
refresh cannot recreate them by downloading changed upstream files. Its cache
validation fails, and an active shadow cycle records eligible coverage attempts
but freezes no pairs. A new daily refresh can recover the next UTC day. Keep
the original local cache with the review evidence for manual recovery.

`--scheduled` performs no database work while inactive or before the first
full eligible UTC day. Explicit `--write` continues to reject those states.
Missing/invalid daily inputs never fall back to a different ELO source.

## Once-only report artifacts

`python -m app.backtest.tennis_elo --count` is the safe default. No workflow
runs `--score`. A separately approved `--score --group ATP`, `WTA` or
`ATP_CHALLENGER` locks the sample before calculating losses. Preserve the
whole `api/data/tennismylife-elo/reports/` directory with experiment evidence
and copy it before moving report execution to another machine. File locks
protect concurrent local invocations; they do not coordinate independent
machines. Never score the same experiment/group independently on a fresh
runner or delete its artifacts to obtain another result.

## Approved activation

Owner approved Step 7 and continuing shadow activation. Activation is recorded
at `2026-10-21T02:25:51.864941+00:00`. The first eligible full UTC day is
`2026-10-22`; the config SHA-256 is
`bdab3a645c923bef5742a1ff179504a342462afe7f023d6319ccc8814633e2a5`. No earlier case can enter.
The first real freeze and GitHub runner acceptance remain pending. This
activation does not switch the served ELO source or authorize scoring.
