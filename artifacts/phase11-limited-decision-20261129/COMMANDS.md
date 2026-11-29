# Finite release qualification — 29 November 2026 UTC

Decision: **BLOCKED, not deployed**. Current contract and minimum remaining actions: [release decision](../../docs/PHASE11-LIMITED-RELEASE-DECISION-2026-11-29.md). Windows ceremony paused; organization destination, shared vault and emergency custody must be proved. No optional recovery framework was added.

## Identity and isolation

Qualification source `9983502e671bf1528fdce9a1afb10ca4a18e2ea7`, branch `phase11/baseline-reconciliation`. `candidate-final.json` pins git-archive SHA256, effective production public ring SHA256 and every output file. Both builds use Node20.20.2/npm10.8.2, `/api`, production Backoffice origin, and the effective runtime **public** ring; no inline private or synthetic build key. Owned dependency copies have identical lockfiles and confined links. No npm ci, shared dependency mutation, Android change or APK build/publication.

`prepare_candidate.py` archives HEAD into a new exclusive temporary tree; stage both dependency trees before compiling because POS imports shared Backoffice components. First preparation failed before this dependency-order correction; failed tree retained. C0 is clean a66a949; C1 is that source plus the one explicitly recorded ReturnInspectionPanel overlay; C2 is clean9983502. `qualification-bindings.json` verifies all469 backend Python files unchanged from the80-test run and C1/C2 output bytes identical. The later14 transaction tests and ordinary browser journeys ran against C2. This binds scoped evidence to a candidate, not to a deployed/configuration-qualified system.

All generic commands start with `env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp`. API/tests use only the whitelisted retained disposable database `apexretail_phase7c_test_phase7e` on socket-only port55445 under `/tmp/apex-phase11-permissions-pg-4ze57fos`, peer-authenticated `apex_user`, OS nobody, no application DDL. Synthetic JWT/key/provider-free environment supplied explicitly. API listens only127.0.0.1:18132. Sealed private3.11 interpreter hash is checked against the retained plan by each launcher. These fixture accounts/paths are not a proposed production identity.

## Exact commands and results

From repository root, with isolated state files already established by the preceding permission rehearsal:

```text
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 artifacts/phase11-limited-decision-20261129/prepare_candidate.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 artifacts/phase11-limited-decision-20261129/qualify_runtime.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 artifacts/phase11-limited-decision-20261129/qualify_runtime.py --transactions-only
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 -m unittest discover -s ops/phase11 -p test_release_guard.py -v
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 artifacts/phase11-limited-decision-20261129/launch_api.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp node artifacts/phase11-limited-decision-20261129/daily-shell.mjs
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp node artifacts/phase11-limited-decision-20261129/finance-receipts-shell.mjs
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp node artifacts/phase11-limited-decision-20261129/pharmacy-shell.mjs
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp node artifacts/phase11-limited-decision-20261129/pharmacy-new-forms-shell.mjs
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp node artifacts/phase11-limited-decision-20261129/old-tab-shell.mjs
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-limited-decision-20261129/reconcile.py
```

Commands require their original test fixtures; do not repoint them at production. API fixture-chain inspection confirmed disposable-DB whitelist/outer rollback/savepoints. Production APP_ENV and explicit disabled split/saved-pricing/email/delivery modes apply throughout the production-mode suites.

| Evidence | Result and boundary |
|---|---|
| runtime-production-mode.log |80pass,32subtests,3existing Pydantic warnings; session/revocation/lease, replay, procurement/count/export/media/document, tax/refund. |
| transactions-production-mode.log |14pass,3existing warnings; shift commands and refund replay with the actual restricted fixture principal. |
| migration-guard-tests.log |5pass; negative production-authority/expiry/hash/queue/revocation fence checks. Prior unchanged29-step populated/interrupted/forward-recovery and14→16 restore evidence remains separately recorded; no new production migration claimed. |
| *-build-final.log | Both production-origin builds pass; existing chunk-size warning. Exact outputs in candidate-final.json. |
| daily-candidate-final* | Real owner/restricted POS/BO navigation, original transfer/count request recovery, permitted receipts, secure one-use handoff, history/deep links and bounded reflow. |
| finance-candidate-final*, finance-controls.json | Default-disabled ordinary cash/credit/collections, partial/final refunds and exact concurrent replay; revenue18, collection3, debt3, cashflow15, expectedshift23, stock98.500. Actual split request503, no enablement. Lost document/PDF/job response recovery preserves saved bytes and original payload; logout/revocation/concurrent tabs drop stale output and suppress transport. |
| pharmacy-shell.log, pharmacy-recovery-result.json | Actual retained batch/inspection lost-response recovery, concurrent tabs, wrong tenant/actor and actual register reassignment; original sale/refund evidence unchanged. |
| pharmacy-new-forms-* | Real new receive/disposal forms, expiry rejection and distinct revised request, lost responses/reload and concurrent once-only movements. Pre-fix red exposed a real canonical error-code mismatch;9983502 fixes only the precise expired-return code. Generic conflicts/identity/recovery guards retained. |
| old-tab-shell.log / old-tab result | Actual copied deployed assets log in, post a cash sale, recover its original request and read it in old BO. **After settled legacy logout, employee profile401 but cached-owner profile200**. This is a release blocker, not passing old-tab acceptance; verify the existing explicit server-revocation endpoint as the cutover mitigation, retaining queues. |
| independent-reconciliation.json | Read-only **synthetic** persisted row/stock/debt/movement checks agree; no join multiplication/duplicate receipt/disposal. |

From isolated C2 `pos-web` cwd, env-i Node commands `node scripts/run-auth-lifecycle-tests.mjs` (8pass), `node scripts/run-offline-lease-tests.mjs` (11pass), `node scripts/run-entitlement-tests.mjs` (7pass), `node scripts/test-offline-quarantine.mjs` and `node scripts/test-offline-orders.mjs` pass. Their logs are retained. Fake in-memory storage/HTTP evidence is not installed Android queue/hardware acceptance.

## Real-shell routing and retained attempts

Chromium headless shell1243 via existing Playwright. Actual production-origin browser navigation serves isolated candidate outputs; every API is intercepted to the synthetic loopback service. Production private keys and business data are never used. `window.print` throws if invoked; no printer/provider transport. Synthetic API entitlement key intentionally differs from the unchanged production build ring: unknown-key rejection is fail-closed, not positive production-key offline issuance acceptance.

Retained failed attempts are explicit harness diagnostics, not passing acceptance. Daily first attempt used an obsolete seed connection. Finance attempts corrected observed response field names, recovery capability, a malformed split request (422 versus the intended valid503 check), actual settings leaf/receipt labels and readiness/identity timing. The pharmacy new-form pre-fix canonical API code failure was an actual application issue, separately fixed and tested. Old-tab attempts corrected API-origin interception, absent Pay control, actual payment dialog/tender field and duplicate visible logout buttons; no old source, API permission, CORS or security guard was changed to accommodate the harness. A refused-connection attempt preceded the synthetic API restart. An immediate employee-profile200 raced the old asynchronous logout; the corrected check waits for its200 response before asserting employee401 and separately checking cached-owner200. Do not describe the race as settled employee revocation failure.

## Production and advisory inspection

`infra-review.json`, `runtime-metadata.json`, `production-preflight.json` are sanitized read-only configuration/metadata inspection; production transactions assert REPEATABLE READ READ ONLY before metadata. `/tmp/phase11-finite-infra-review.py`, `/tmp/phase11-runtime-metadata.py` and existing `artifacts/phase11-limited-release-20261127/production_preflight.py --export-public-ring /tmp/apex-phase11-limited-final-public-ring-20261129.json` supplied those records. Only public ring bytes were exported, no signing credential. Current unauthenticated GET health via `/tmp/phase11-readonly-health.py`: API/POS/BO200, SuperAdmin503; this is the existing deployment, not postdeployment evidence.

Existing single02:00UTC timer active, last job exit0, but its inspected script has pg_dump without encryption/off-server transfer; empty OnFailure. No activated encrypted schedule or genuine independent restore receipt found. Existing Drive configuration has protected credentials and personal-email binding; organizational control/shared access is unproved, not disproved. Presence checks for known local cloud/vault configurations are bounded and do not prove none exist elsewhere. Historical encrypted package restore flags remain false. Nothing was rotated, scheduled, pruned or transferred by this inspection.

Scoped live advisory queries: `npm audit --json --registry=https://registry.npmjs.org` in both isolated candidate directories gives0findings; OSV querybatch for41 installed locked Python runtime/document packages gives0records. Initial sandbox DNS failures were retried with approved network access. No dependencies installed/changed. Advisory JSON includes scope/date; no whole-OS/PG14 safety claim.

## Release limits

No production mutation/deployment, service/config/grant/ownership/credential change, genuine backup capture/off-host retrieval/decryption/restore, shared-vault/emergency custody, maintenance/device/queue/open-shift clearance or complete cutover qualification is claimed. Retained synthetic databases/queues and original checkouts/Phase10/frozen login fix remain untouched. No real provider/messages/payouts. Super Admin closed. Physical printer, native installed device/queues, positive production-key native offline, Firefox/WebKit/native assistive technology remain unaccepted. Unsupported features and test-only posting stay disabled. Passing executions do not close untested audit requirements.
