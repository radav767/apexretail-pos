# Hostinger boundary and bounded runtime/cutover qualification

29 November2026 UTC. Qualification app candidate9983502; evidence-only changes do not replace it. User confirms Hostinger and real POS sales: existing data treated live. No production reset, restore, replacement, service/account/config/grant/key modification or provider transaction.

Reviewed read-only commands:

```text
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 /tmp/phase11-finite-infra-review.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-limited-release-20261127/production_preflight.py
```

Sanitized results: server-backup-review.json and production-preflight.json. Secret file bodies, passphrases, DSNs and customer rows not output. Production schema transaction asserts read-only before metadata. Runtime app/lock, dotenv, systemd unit-file hashes, effective public ring and schema match the preceding finite-decision capture. Live root/3.10/PostgreSQL14/p10a still observed, not changed. Existing02:00UTC local job success is not off-host recovery; Hostinger hPanel settings and actual backups remain unknown.

Pending **single** operator check: newest automatic backup entry's date/time/status in correct VPS hPanel, or none. No create/restore/delete/schedule clicks. [Current checkpoint and provider documentation distinction](../../docs/PHASE11-HOSTINGER-RECOVERY-CHECKPOINT-2026-11-29.md).

Synthetic database start, only the retained owned fixture:

```text
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /usr/sbin/runuser -u postgres -g nogroup -- /usr/lib/postgresql/14/bin/pg_ctl -D /tmp/apex-phase11-permissions-pg-4ze57fos/data -l /tmp/apex-phase11-permissions-pg-4ze57fos/server.log -o '-c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group=65534 -k /tmp/apex-phase11-permissions-pg-4ze57fos -p 55445' -w start
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 artifacts/phase11-hostinger-runtime-20261129/runtime-cutover-rehearsal.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /tmp/apex-phase11-release-qualified-311/bin/python artifacts/phase11-hostinger-runtime-20261129/verify-runtime-persistence.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp /usr/sbin/runuser -u postgres -g nogroup -- /usr/lib/postgresql/14/bin/pg_ctl -D /tmp/apex-phase11-permissions-pg-4ze57fos/data -m fast -w stop
```

All commands pass. runtime-cutover-rehearsal.py inspected before execution; refuses non-whitelisted fixture state, only127.0.0.1:18134 and private55445 Unix socket. Uses hash-checked sealed3.11 interpreter, OS nobody/peer apex_user, APP_ENVproduction and all four optional modesdisabled. Existing candidate backend source unchanged. New private fixture under `/tmp/apex-phase11-runtime-cutover-jqdyn4ha` retained, never installed as production account/service/config.

Actual unprivileged process reads a root-owned/group-readable .env from a dedicated private working directory, resolves the explicit credential filename through a **synthetic** CREDENTIALS_DIRECTORY, validates ring and writes owned media. Root-owned config/source writes and owner-only recovery-sentinel reads denied (3checks). Missing credential directory fails closed; no inline fallback. Synthetic key stays within retained private test fixture, never Git. This credential-directory shim is **not** an actual systemd readonly credential mount or proof of its production access/ownership. File mode tests do not claim mount-level immutability. No production signer copied or rotated; candidate public build ring unchanged.

Real API creates two ordinary cash sales, exact-replays the first retained request, revokes the original owner token, reauthenticates, and commits the newer sale. API is stopped, exact source pointer selected, health absence observed, then process resumed forward against the same existing synthetic DB/config. Revoked profile and original bearer replay401; newer sale replay returns original ID; original receipt and retained request hash unchanged. Two runs use the **same candidate and already migrated fixture schema**: this is bounded process/configuration interruption acceptance, not old-runtime ABI compatibility, a repeated29-step migration, full production cutover, fresh backup or genuine independent restore.

Independent verified read-only synthetic SQL finds exactly2sale rows/2sale stock movements: revenue24, received40, change16, netcash24, stock98. No extra financial/stock effect from retries. runtime-persistence-result.json records controls only. Synthetic API processes shut down in finally, exact cluster stop exit0; all data retained. Browser-local/native device queues and actual open shifts remain uninspected, no maintenance clearance claimed.

Remaining: organization-owned recovery/access/emergency/isolated restore proof, actual production service/config/media/credential-mount/other-grantee/migration fence bindings and engine support disposition, legacy cached-owner revocation/reload qualification with actual retained queues, final protected freeze and operator-confirmed write pause plus fresh backup. Super Admin closed; no optional expansion, real providers/messages/payouts or APK publication.
