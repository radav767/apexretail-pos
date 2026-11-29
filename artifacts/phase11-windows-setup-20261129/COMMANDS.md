# Native Windows plan and independent PG16 restore — 29 November 2026

Base775c4cd, operator confirms push through that commit. No optional expansion. Native Windows tool facts are operator-reported: WSL explicitly not installed, GPG/Docker absent, SSH/SCP commands present. No installation/key/config changes reported. Exact installation plan: docs/PHASE11-WINDOWS-INSTALL-2026-11-29.md. Actual native installation, script execution, pinentry and restore acceptance remain pending.

## Public provenance and Windows steps

Primary pages checked29 November: Gpg4win download/integrity/system requirements; PostgreSQL Windows downloads and connection documentation; EDB binary archive/checksum. `public-package-pins.json` binds reviewed URLs, versions and public hashes. No downloaded Windows artifact has been run here; official published hashes are not a claim of an actual laptop check. Gpg4win issuer certificate is independently pinned by SHA256 in addition to Valid Windows Authenticode and file SHA256. Later changed/invalid pins stop the operator, not an automatic version substitution. Native portable PG16 tools do not register a service; no WSL/Docker installation required. Host OS/architecture, binary prerequisites and isolation behavior must actually pass.

Runbook requests platform check, verified Gpg4win installation/component version, then staged vendor-hashed PG16 ZIP/version checks without cluster initialization or service/PATH configuration. Key ceremony remains separate after qualified native tools and hash-bound source delivery; existing homes and all private material remain on Windows. No private key generated/exported/imported on Linux, no backup recipient provisioned.

## Independent Linux maintained-engine compatibility

Source download (sandbox DNS failed first; approved network retry succeeded):

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp curl --fail --location --proto =https --tlsv1.2 --max-time 120 https://ftp.postgresql.org/pub/source/v16.16/postgresql-16.16.tar.bz2 --output /tmp/phase11-postgresql-16.16.tar.bz2
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-windows-setup-20261129/build_pg16.py
```

Archive SHA2569d5cd8633043b75740d5d59749c6b7365e6aeb53c47098b1a5e80bb18f87881a matches publisher checksum before extraction. Bounded link-free/member-path validated source extraction into new /tmp root. First safe extraction stripped executable mode; first attempt failed configure with PermissionError. Fresh corrected build restores only verified source executable bits. `configure --without-readline --without-icu --with-openssl`, make-j2, install only to private /tmp prefix, pgcrypto build/install all pass. No system library/package/server/runtime installation or production upgrade. Full configure/build/install logs remain in retained build directory; digest, flags/versions, exact tool hashes and log identities in synthetic-pg16-build.json. Upstream make check/whole-OS advisory acceptance was not performed.

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-windows-setup-20261129/restore_pg16.py
```

Helper requires existing stopped owned synthetic14 fixture with private socket namespace/port55445, separate new PG16 cluster/target DB/socket55446, no TCP. Uses OS postgres only for test engines; no host membership/account/HBA change. Source production-era corpus already upgraded to head includes newer real-ASGI synthetic sale/logout/immutable PDF from earlier increment. This is not populated ordered migration on16.

First source start omitted previous command-line socket flags and failed to bind occupied default localhost5432; no successful listener and no production process changed. Retained initial-source-start-failure.log; corrected invocation explicitly sets empty TCP listener, private socket,55445 and group/modes. Restarts only this retained synthetic cluster.

PG16 pg_dump reads14.24 under the same exported REPEATABLE READ READ ONLY snapshot as canonical controls. Full custom dump restored single-transaction/exit-on-error into fresh16.16/template0 database, no --clean/--create, no production LOGIN or credentials. All96table/47row digests, numeric controls, shifts/enforcement, triggers and function hashes agree. Ownership/ACL intentionally mapped to sandbox postgres and recorded separately, not claimed identical. Original browser-local queue file is not in DB and remains retained at its original path; no device/queue clearance claimed. All old/newer transaction, revocation, pending print, quarantined request and immutable-document DB rows preserve their hashes. Linux read-only target checks confirm exact data directory, empty listen_addresses and absent apex_user LOGIN. Both owned clusters stop cleanly; dump/controls/logs/databases retained.

`synthetic-restore-result.json` and `synthetic-restore-controls.json` bind results and full private control-file hashes; per-stage logs retained here contain synthetic process status only. No production database was connected to by this increment. No real secret/customer data or private recovery key in repository evidence. No actual source encryption, laptop transfer, decrypt, genuine restore or recurring backup commissioning claimed. Cross-version logical restore does not resolve production14 EOL or authorize an unreviewed major upgrade.

## Verification and remaining gates

Seven existing public-recipient/native-negative recovery tests rerun pass; no private keys generated. Python AST/JSON/pin-runbook consistency/source SHA256/private-armor exclusion and git diff --check pass. Application/backend/frontend/Android/runtime inputs match775c4cd; full80 API tests not rerun for documentation/disposable rehearsal changes. No native PowerShell/Windows available; no native syntax/execution claim.

Genuine new key/public fingerprint/challenge; authenticated off-server transfer; protected independent second copy/unlock; consistent DB+configuration/media capture; private Windows/offline restore, recurring protection/failure visibility remain open. Also dedicated production OS/config/media/other-grantee/cutover/forward recovery, final default-disabled UI/business/offline acceptance, exact freeze and actual maintenance/device/queue/open-shift clearance. Production HOLD, Super Admin closed, no provider/messages/payout/APK or production schema/service/owner/credential actions.

Checkpoint: implementation a2462c6337da999a12d2ba1ac43244ae19895e8c; push failed128 GitHub HTTPS Username unavailable. Only copied initdb trailing blank line normalized after staged whitespace warning; private original raw log and recorded SHA256 preserved. checkpoint.json binds these outcomes; final source.sha256 supersedes this increment's earlier working-copy manifest without rewriting Git history.
