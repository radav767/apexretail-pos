# Hostinger recovery evidence and live-data boundary

**Superseded recovery scope:** [Accepted one-VPS release scope and actual same-host restore](PHASE11-ONE-VPS-RELEASE-2026-11-29.md). Additional infrastructure/off-server custody/independent restore are deferred, not release prerequisites. Preserve remaining technical/security/maintenance gates. Earlier contrary requirements below are historical.

User confirms Hostinger hosts the current POS and it can record **real sales**. Treat all existing data as live. No reset, replacement database, reinstall, live restore, queue clearing or destructive downgrade is authorized. Limited POS/Backoffice deployment remains conditional on the existing P0 gates; Super Admin closed. Windows key ceremony remains paused.

**Update:** [Provider availability received and minimum remaining proof](PHASE11-HOSTINGER-RECOVERY-ASSESSMENT-2026-11-29.md). Weekly entries26November07:45/54.96GB and19November07:32/53.84GB reported; timezone unknown. Check1 complete, no restore acceptance.

## Server evidence versus hosting-panel evidence

Read-only server backup review refreshed29 November: existing02:00UTC timer active, latest job reports success. Its inspected script invokes pg_dump but has no encryption/off-server transfer; OnFailure empty. Configured Drive credential presence is not proof of current provider access, organization ownership, shared custody or restore. Historical encrypted manifests still have restore_verified=false. No backup/schedule/service/key/configuration was changed or provider contacted. [Sanitized evidence](../artifacts/phase11-hostinger-runtime-20261129/server-backup-review.json).

Hostinger hosting is an operator-reported fact. QEMU server metadata does not prove the hPanel plan, enabled backups, retained dates, storage independence or restore capability. No authenticated hPanel access is available in this session; no credentials requested.

Hostinger's [current VPS backup guide](https://www.hostinger.com/support/1583232-how-to-back-up-or-restore-a-vps-at-hostinger/) identifies VPS → Manage → Backups & Monitoring → Snapshots & Backups. It distinguishes separately stored automatic backups from temporary snapshots; snapshots last one day. It says backups/snapshots are not encrypted at rest, direct download is unsupported, and restoring overwrites the VPS. These are provider documentation, not evidence of this server's settings or a completed restore. No live restore or disk-encryption change is proposed.

## One operator check at a time

**Check1 complete:** operator reports the two automatic weekly backups above, France/Ubuntu22.04LTS/estimated2h2m each. Do not request those dates again. No restore, fresh predeployment copy or measured duration claimed. Current single check asks whether an existing separate organization-accessible server/restore environment exists; no resources/keys/settings changed.

Progress through the remaining evidence items individually; they are not simultaneous user requests:

| Evidence item | What it must establish | Current status |
|---|---|---|
| Automatic entry existence | Actual retained date/time/status for correct VPS | Operator-reported availability; complete |
| Schedule and retained coverage | Actual configured frequency, retained entries, next backup/action state; distinguish automatic backup from snapshot | Weekly automatic retention/replacement reported; timezone unknown; no change authorized |
| Storage/failure-domain and protection | Where actual backup resides, access/protection boundaries and expiry; provider claims cannot establish application consistency | Unverified |
| Organization control | Organization's account/control recovery, independent authorized maintainers, shared vault and protected emergency access/copy | Unverified; no sole laptop/person |
| Restore away from live VPS | Verified supported extraction/restore destination and procedure that cannot overwrite live POS; if panel cannot do it, use organization-controlled logical backup path with existing tools | Unverified; no assumption cross-VPS restore/export is supported |
| Genuine full recovery proof | Fresh consistent DB plus required config/media, off-server retrieval/integrity, independent isolated restore, finance/stock/revocation/immutable/retained evidence checks | Open; synthetic restore is not this proof |
| Ongoing operation | One coordinated job, retention/capacity, checked failures and maintainer visibility, replacement-machine restore | Existing timer retained; current success alone insufficient |

The simplest adequate path can combine verified provider recovery with an organization-controlled consistent PostgreSQL/config/media recovery copy using existing tools. Do not build a new framework or insist on a particular laptop, key ceremony or vendor. Resolve actual destination/custody and independent restore constraints before choosing. Provider snapshots alone do not prove current transaction consistency, separate emergency custody or a nondestructive recovery destination.

## Before cutover

Inventory actual active/last-seen devices and register assignments, affected original pending/conflicted/quarantined offline frames on each device, and open shifts/cash ownership. Server inventory alone cannot see every locally pending offline sale. Bind inventory to a short confirmed operator write pause and the exact candidate/queue protocol; do not invent zero counts or close shifts/delete queues to satisfy a gate. Establish a fresh consistent backup before protected migrations and switch. Pause must include late browser tabs/native writers; retain original request identity/proofs and all revocations.

Use forward recovery after failure, preserving every newer sale, revocation and immutable document. A VPS restore over newer live data is not an acceptable rollback. Real provider/messages/payout actions and APK publication remain excluded.
