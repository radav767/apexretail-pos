# Shared authority and register-revision fences —4December2026 UTC

Original requirements A01/M04/F02 and E04/F02; demonstrated defects, not optional scope. Purchasing E32 originally exercised the unchanged E31 application; this security batch changes shared wait/finalization boundaries and therefore requires affected transaction regression evidence separately.

## Credential authority

`python3 artifacts/phase11-programme-security-20261201/qualify.py` — final **6passed**,3existing Pydantic warnings,12.13s (`tests.log`). Inspected synthetic-only database/socket guard, sealed interpreter hash, env-i, OSnobody/appapex_user; no inherited production settings. Six new independent-connection cases retire a managed BusinessSession without changing User.session_version while invoice/source/request/finalization waits, including committed replay; ordinary sale/GRN finalization and opaque POS-only retirement similarly reject401 and roll back effects/proofs. A genuinely new authorized session can retry the unchanged original body; revoked credentials remain revoked.

The shared scalar metadata check deliberately takes no credential row lock across domain waits. Existing actor, tenant, role, register, permission, subscription, lease, payload, cancellation and proof checks remain required. Workflow finalization refreshes current scope and reauthorizes the record; stock/sale repositories revalidate before commit/flush. This closes the observed retirement windows; it does not promise that logout cancels a transaction already committed before retirement, or replace every domain permission check.

Earlier three-case pass and a six-case fixture failure are retained. The failed POS fixture lacked receiving permission and never reached its barrier; only its synthetic permission was corrected, no application permission was relaxed.

## Print context

The actual deliverJob queue component previously allowed a revision-only local register change during its claim wait to invoke transport (`print-before-fix.log`). The fix adds the existing device_assignment_revision to the captured print context. It does not change startup authentication/bootstrap metadata or retained print intents.

`PLAYWRIGHT_BROWSERS_PATH=/tmp/apex-phase11-browser-cache-20261129 node artifacts/phase11-programme-security-20261201/print-revision.mjs firefox` — PASS Firefox159.0.
`node artifacts/phase11-programme-security-20261201/print-revision.mjs chromium` — PASS Chromium153.0.8010.12.

Actual queue source is bundled with explicit prohibited API/physical fallbacks and synthetic client/transport controls. Revision-only changes during claim/ready prevent transport; changes after transport starts leave the one invocation unconfirmed and prevent old-context result posting. Unchanged context positive control submits once. Original job JSON and retained print intent bytes stay unchanged. Output JSON records actual source hashes. These are software queue-component checks, not cloud/physical printer or installed-device acceptance. Initial bundle-shape fixture error is retained separately.

## Affected integration

`python3 artifacts/phase11-programme-security-20261201/affected-regressions.py` runs inspected purchasing/document/recovery/C11, ordinary refund/tax and shift suites because their shared guards/finalization changed. **102passed/5subtests**,3existing Pydantic warnings,124.36s (`affected-regressions.log`); this is justified affected regression, not repetition of unchanged acceptance for test totals.

No production service/schema/configuration/credential/provider/payment/message/APK change. All posting modes retain their existing default-disabled qualification boundaries. Full original-scope acceptance, one-VPS recovery and genuine operational clearance remain required; Super Admin remains closed.
