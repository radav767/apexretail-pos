# E69 — private disposable ordinary operator environment

This is the implementation/evidence record for the [existing operator plan](../../docs/PHASE11-OPERATOR-TEST-PLAN-2026-12-22.md#environment-readiness-for-actual-use--started-23-december-2026); that plan contains the Windows tunnel/CA/login commands and exact supported/blocked steps. No second plan or application feature was created.

Original requirement: make B09/B12 counts and I01 saved-document acceptance usable with daily POS/preferences/display/manual sharing, on a genuinely isolated matching runtime. Starting branch `phase11/baseline-reconciliation`, source `9b252a859822a670af1f0bc2bd32c22c8d87bbae`. Bounded scope: complete exact source/dependency/runtime copy, new synthetic schema, staging-only origin/signing identity, private routing, ordinary seeded records, actual integration checks and operator access. Requirement status counts remain A1/U80/M5/B7; physical/operator/provider/full financial acceptance is still open.

## Exact identity and provenance

- [Configuration manifest](configuration.json), canonical SHA256 `ec931e93edb09203338746d843c948dd1ea9aa1facb63b624f8256820f7c464c` (computed over sorted compact JSON before adding configuration_sha256).
- [Source/build manifest](build-result.json): every tracked input and emitted asset SHA256, both locked dependency inputs, standard builds and POS namespace rebuild.
- [Environment preparation](environment.json): exact source/tree/runtime donor copy and input hashes; no donor/worktree modifications. CPython3.11.18, PostgreSQL14.25, all runtime/document-lock versions verified.
- [Staging configuration](staging-identity.json): redacted effective env, protected config fingerprint, public keyring/CA digests. No production env/key loaded. New staging-only RSA signing identity uses established cryptography APIs with signature validation intact. Production frontend evidence/assets remain immutable; both origin-affected apps rebuilt using normal scripts/pinned dependencies, then POS rebuilt with `/pos/` base to separate same-name public assets.
- [Qualification](qualification.json): source snapshot matches commit; schema genuinely upgraded from empty via normal Alembic to AY,116tables/144triggers; effective non-superuser app role, Unix-only new DB, fixed loopback API, CA+hostname verification, all served assets match.

New cluster `/tmp/apexpos-operator-20261223-8touiabi/private/postgres`, database `phase11_operator_synthetic`, private Unix socket port55461. `operator_migrator` administers only this new cluster. Application role `apex_user` is non-superuser and owns its migrated objects. This ordinary fixture profile is not a protected financial-role/deployment qualification. All migrations executed as committed, no version stamping, migration/schema/guard edit or restricted qualification. Gateway/API run as UID65534; secrets and service logs stay private. No provider worker process was started. APP_ENV=production controls normal application behavior; the effective database/keys/origin are staging only.

## Executed preparation and affected checks

Order: `prepare.py`, `bootstrap.py`, `build.py`, `rebuild-pos-base.py`; copied control/gateway to owned disposable root; `control.py start`; `seed.py`, `seed-reviewer.py`, `browser-check.mjs`, `ordinary-check.py`, `audit.py`, `freeze.py`. These are records/reproducers, **not an instruction to rerun seeding/bootstrap against the running environment**. Runtime/dependency donors are read-only copied, no pip/npm install in original worktrees.

- Standard POS/Backoffice staging builds pass; [POS standard log](pos-web-staging-build.log), [Backoffice standard log](backoffice-staging-build.log), [affected POS namespace build](pos-base-build.log). Pre-namespace artifact manifest retained separately.
- [Chromium153 real candidate browser checks](browser-result.json): ordinary BO managed-session login, real count workspace/saved original PDF, POS email/password/PIN/zero-float shift/selling view. Exact staging leaf SPKI pin only, no global HTTPS-error ignoring; external requests and page errors empty.
- [Actual synthetic API checks](ordinary-result.json): normal reviewer login/count read; actual barcode selection, baseline-equal measured quantity/no stock change; saved HTML and original real rendered PDF preserved. Fresh partial practice count left for operator.
- [Runtime/schema/static/TLS/listener audit](qualification.json): all checks passed. No sales; no count approval; no recipient/provider action. Python HTTPS checks validate CA chain+hostname normally.

No unchanged E61–E68 suite was rerun. The application source is unchanged. Financial/mode activation, restricted work, native hardware/OS handoff and full-scope release are not qualified by this batch.

## Preserved failures and corrections

The first local staging CA name exceeded the library's64-character CN bound; shortened before DB initialization, no existing service affected. Shared static names initially collided between apps; scoped POS assets to `/pos/` via its build base. Explicit index aliases were added to the private gateway after an audit404. The first two browser attempts used incorrect email/password placeholder locators; [attempt1](attempt-1-browser-locator.json) and [attempt2](attempt-2-browser-locator.json) remain retained; corrected ordinary selectors pass. An initial metadata query requested protected server data_directory through the application role; changed only the audit to use this new cluster's administrator, without broadening app privileges. No application/guard changes resulted.

## Remaining external acceptance and lifecycle

Use the existing plan and its single consolidated provider/product/operator input table. Exact remaining inputs: authorized Windows SSH access/local18443, verified staging CA trust, dedicated browser profile, normal synthetic device login; actual scanner/display/OS/AT and original-sheet printer/paper/layout witness; installed WhatsApp download/file-share/attachment cancellation witness, stopping before Send. Original count scale/lot/location/operator and real recipient/provider acceptance stay open. Existing Android58mm Bluetooth receipt evidence remains current for that setup. Financial S3/N4, real sends W3 and restricted boundary remain blocked. Super Admin stays closed.

The environment is left running at `https://localhost:18443/` (BO) and `/pos/` (POS), over SSH only. Status/start/stop/cleanup use `/tmp/apexpos-operator-20261223-8touiabi/control.py`; commands in the existing plan. Cleanup was not executed and would delete only this unique synthetic root. Production nginx/services/firewall/data, root modifications, divergent worktrees, prior synthetic DBs, queues and both untracked Phase11 artifact directories are preserved. No deployment.
