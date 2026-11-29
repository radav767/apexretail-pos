# New Windows recovery preparation and real-principal permission qualification

Date28November2026 UTC; base906bf6a. New user authorization supersedes old-key recovery as a prerequisite. No optional features/Super Admin commissioning. No real new backup private key generated on Linux, production backup/restore, off-host transfer, scheduler/service/account/credential/owner/grant change or deployment performed. Old keys/backups/worktrees/data preserved.

## Windows coordination/public material boundary

User reports tools unknown and mentions a second approved device. Only requested action so far is the read-only PowerShell availability check for gpg/docker/wsl/ssh/scp. No result/new recipient/second-copy proof received. Linux session has no assumed Windows access. Public source toolkit/ZIP and source SHA256 are prepared; **native Windows execution has not been performed**. START-HERE requires only tool check now; initializer execution waits for actual tool/provenance/method verification. Do not bypass organization execution policies.

Initialize-ApexRecovery.ps1 prepares a new private local ACL/GnuPG home only on Windows, requests protected native pinentry, RSA4096 v4 primary/signing+encryption subkey, checks protected key-store markers locally and exports public files/metadata only. No private export/passphrase automation/old-home modification or success receipt is manufactured. Source cannot witness actual laptop/copy/restore until operator executes. Full source is in ops/phase11/recovery; record public fingerprints/hash/time only after actual generation.

`public_recipient.py` performs bounded public-only armor/packet/CRC/MPI checks and computes v4 identifiers, rejecting secret/compressed/encrypted/partial/truncated/duplicate inputs before native GPG. `key_context.py` requires independent primary/subkey/export hash, refuses old identities/existing/escaping destinations, validates native self-signatures/capabilities/windows/public-only state in a new context, and never uses always-trust. Source public context installation remains unexecuted; positive Windows/server qualification remains open.

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-release-qualified-311/bin/python -m unittest discover -s ops/phase11/recovery -p 'test_*.py' -v
```

7pass. Structural tests use unusable synthetic packet bytes; native negative test rejects missing valid signatures. No private keys generated or imported in tests. Passing parser/negative tests is not genuine recipient/custody/decryption/restore acceptance. New actual-state.json explicitly records every such gate false/pending and old-key prerequisite false.

## Production metadata-only permission inventory

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-release-qualified-311/bin/python ops/phase11/permissions_preflight.py
```

Approved outside sandbox for actual process/socket metadata. Parses established unit/cwd dotenv/live-process DATABASE_URL in memory; no credentials/signing keys/business rows printed. Asserts REPEATABLE READ READ ONLY before metadata queries. Actual source p10a,79tables/29app-owned,51functions/3app-owned guard functions,1sequence; no memberships/security-definer/default ACL records. Full JSON is schema/permission metadata only, not data or secrets. Proposal includes exact object names/delta/source-policy hash. No production mutation path exists in permission_profile.py.

## Isolated strict-peer cluster

`prepare_permissions.py` creates only a new `/tmp/apex-phase11-permissions-pg-*` cluster/socket port55445/listen_addresses empty, synthetic apex_user LOGIN without production password, and a new whitelisted DB. Peer map root/postgres→postgres, nobody→apex_user; no TCP or host HBA/account/group-membership changes. Root group set explicitly; source/private runtime not chmodded broadly. State/evidence/home under exclusive /tmp paths in result JSON. First attempt failed socket-group startup and was retained; second fresh cluster uses postgres process primary group nogroup, not a new host group assignment.

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-new-recovery-20261128/prepare_permissions.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-new-recovery-20261128/qualify_permissions.py
```

Qualification initializes p10a, mirrors exact old business-role effective table/column authority+owner metadata, then explicitly narrows ownership/structural rights while preserving business DML, function execution, role and RLS semantics. `alembic_version` becomes SELECT-only. PUBLIC grants normalized in this lab; production installer must separately preserve reviewed other grantees and account for schema PUBLIC CREATE reduction. Role module refuses production DB/port/data directory and security-definer ownership changes. No production owner/grant changes authorized by this synthetic helper.

All29 source migrations to head pass; original data/numeric/ownership/function/trigger controls match after upgrade. The initial OS probe failed because the source venv's base runtime lives under a private directory. Retry uses the previously sealed readable3.11.18 runtime, preserving private directory permissions. `qualify_permissions.py --probe-only` then passes6 structural/admin denials and actual owner-connection denial under OS nobody/DB apex_user. No API service running under nobody is proposed for production; a dedicated real service identity/access profile remains a separate gate.

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-release-qualified-311/bin/python ops/phase11/test_permission_profile.py -v
```

2pass: explicit migration-version read-only delta/business DML preservation and safe function-signature/injection rejection.

## Actual unprivileged first-party API regression

`run_unprivileged_api.py` launches inspected tests via runuser nobody, env-i HOME/TMPDIR in new private unprivileged home, PYTHONDONTWRITEBYTECODE1, APP_ENV=test, synthetic JWT, DATABASE_URL/APEX_PHASE7D_TEST_DATABASE_URL both `postgresql+asyncpg://apex_user@/apexretail_phase7c_test_phase7e?host=<new-private-peer-root>&port=55445`. PYTHONPATH points to isolated repo backend/tests; no inherited production settings. Uses sealed runtime, `pytest -p no:cacheprovider -q`, so source/shared dirs need no write permission. Existing explicit whitelisted outer-rollback/savepoint fixture chain inspected.

Suites: phase11 user_sessions, remembered_sessions, identity_boundaries, sale_replay, stock_replay, financial_replay, procurement, durable_counts, reconciliation_exports, document_media, document_outputs, document_retention, auth_capabilities, offline_lease and tax_credit_refunds.

**80pass/32subtests/no skips**, existing Pydantic warnings. This is the same bounded test set under real restricted principals, not80 new requirements. No optional posting/provider/sink modes enabled; no physical/hardware/Windows/whole-shell acceptance claimed.

## Populated role-transition and real APIs

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-new-recovery-20261128/qualify_populated_profile.py
```

New database apex_phase11_release_permission_rich, same private cluster. Never overwrites/downgrades old fixtures.30-row/78non-version-table source corpus includes two tenants, cash/credit/refund/collection/debt, stock/open shift, original revoked POS session/pending print/quarantine and retained browser frame. Mirror/narrow preserve old row digests/numeric controls/guard function bodies; explicit ownership changes independently verified. Full head upgrade preserves original ownership/data/security controls; golden controls22.50net/3collection/7debt/98stock/open shift1 remain.

Actual ASGI calls under OS nobody + peer DB apex_user (not owner/get_db fake permissions) publish immutable template/document/PDF, post a newer ordinary cash sale, invoke logout-all; a fresh process checks old token401, current read200, identical stored PDF/receipt and authorized same-owner exact replay/original ID. Final4sales/net35/stock97/user epoch1/original revoked POS/pending print/quarantine1each. Queue hash retained. Normal trial initialization is synthetic fixture setup through existing service; no fake renewal/provider. No root service switch/deployment is claimed.

## Preservation and remaining work

Only schema/permission metadata inspected in production. Original POS/Android/app/runtime inputs unchanged this turn; no production data read/export or operation beyond verified metadata transaction. No test credentials/private material/customer data in source artifacts. Public source ZIP contains only scripts/instructions/hash manifest, not keys or data.

Native Windows tool/protection/decryption/actual public export/custody/copy/restore steps are pending. Capture/config-media consistency, actual Windows pull/restore verifier, recurring encryption/retention/failure visibility still require implementation and genuine commissioning; no scheduler activated. Existing source timer remains one legacy02:00 job. No source schedule conflict created. PostgreSQL14 upstream EOL requires a supported-engine qualification path, not an unreviewed production upgrade. Dedicated production OS/config/media/cutover and remaining default-disabled business/UI/offline acceptance remain P0 work.
