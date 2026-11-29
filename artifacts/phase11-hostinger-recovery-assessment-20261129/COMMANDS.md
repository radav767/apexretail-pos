# Weekly provider evidence and independent role-boundary qualification

29 November2026 UTC. App qualification candidate9983502 unchanged. [Assessment](../../docs/PHASE11-HOSTINGER-RECOVERY-ASSESSMENT-2026-11-29.md) records the exact operator-reported weekly backup entries/timezone unknown; no production restore, new backup, custody acceptance or maintenance clearance. User's acknowledgment is not missing evidence. No laptop key ceremony.

Provider evidence is structured in provider-availability.json. It is user-reported hPanel availability, not direct agent access, actual restore, measured2h2m duration or a fresh predeployment point. Source guide checked read-only: https://www.hostinger.com/support/1583232-how-to-back-up-or-restore-a-vps-at-hostinger/ . No provider API used or real message sent. Sole current operator check asks whether an existing separate organization-accessible restore server/environment exists; no purchase/resource/credential/restore request.

Inspected role-boundaries-preflight.py imports the existing effective runtime DB resolver, requires exactly the established runtime identity/database/role, sets readonly defaults and REPEATABLE READ READ ONLY, asserts transaction_read_only before catalog queries. Reads only role names/flags/memberships, database CONNECT, schema ACL/effective rights, relation ownership/ACL and function ownership/PUBLIC execute. Does not query customer/sale/session rows or password fields, alter roles or change credentials. Errors withhold DSN/value details. Current capture:2legacy non-system roles beyond postgres/apex_user, both production CONNECTfalse; PUBLIC schema UC and PUBLIC execute51functions. Preserve CONNECT denials; fixture-only PUBLIC reductions are not an approved production transition for other principals.

Exact commands from repo root:

```text
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-hostinger-recovery-assessment-20261129/role-boundaries-preflight.py > artifacts/phase11-hostinger-recovery-assessment-20261129/production-role-boundaries.json
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-release-qualified-311/bin/python -m unittest discover -s ops/phase11 -p test_permission_profile.py -v > artifacts/phase11-hostinger-recovery-assessment-20261129/permission-policy.log 2>&1
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-release-qualified-311/bin/python -m unittest discover -s ops/phase11 -p test_release_guard.py -v > artifacts/phase11-hostinger-recovery-assessment-20261129/release-guard.log 2>&1
```

All exit0. Policy2tests and guard5tests pass. Guard suite uses only temporary synthetic files/clearances; never real production recovery authority. Existing app/runtime/config/cutover rehearsal inputs not changed or rebuilt. No dependency installs, production service/account/grant/ownership/schema/config/credential/key/schedule change, real provider/messages/payouts or APK. Super Admin closed. Scope remains finite P0; no backup framework or optional feature expansion. Production runtime/cutover and actual operations/independent restore gates remain open; see assessment for minimum actions.
