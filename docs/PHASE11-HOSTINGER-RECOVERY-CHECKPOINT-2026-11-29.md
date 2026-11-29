# Hostinger recovery evidence and live-data boundary

User confirms Hostinger hosts the current POS and it can record **real sales**. Treat all existing data as live. No reset, replacement database, reinstall, live restore, queue clearing or destructive downgrade is authorized. Limited POS/Backoffice deployment remains conditional on the existing P0 gates; Super Admin closed. Windows key ceremony remains paused.

## Server evidence versus hosting-panel evidence

Read-only server backup review refreshed29 November: existing02:00UTC timer active, latest job reports success. Its inspected script invokes pg_dump but has no encryption/off-server transfer; OnFailure empty. Configured Drive credential presence is not proof of current provider access, organization ownership, shared custody or restore. Historical encrypted manifests still have restore_verified=false. No backup/schedule/service/key/configuration was changed or provider contacted. [Sanitized evidence](../artifacts/phase11-hostinger-runtime-20261129/server-backup-review.json).

Hostinger hosting is an operator-reported fact. QEMU server metadata does not prove the hPanel plan, enabled backups, retained dates, storage independence or restore capability. No authenticated hPanel access is available in this session; no credentials requested.

Hostinger's [current VPS backup guide](https://www.hostinger.com/support/1583232-how-to-back-up-or-restore-a-vps-at-hostinger/) identifies VPS → Manage → Backups & Monitoring → Snapshots & Backups. It distinguishes separately stored automatic backups from temporary snapshots; snapshots last one day. It says backups/snapshots are not encrypted at rest, direct download is unsupported, and restoring overwrites the VPS. These are provider documentation, not evidence of this server's settings or a completed restore. No live restore or disk-encryption change is proposed.

## One operator check at a time

**Current check1, pending:** open the above page for the actual live POS server and report only the newest **automatic backup** entry's date/time/status, or none. Inspect only. Do not click Restore, Create Snapshot, change schedule, delete or reinstall. Do not send credentials/customer data. This single check does not establish organization ownership or recoverability.

After that answer, progress through these evidence items individually; they are not simultaneous user requests:

| Evidence item | What it must establish | Current status |
|---|---|---|
| Automatic entry existence | Actual retained date/time/status for correct VPS | First check pending |
| Schedule and retained coverage | Actual configured frequency, retained entries, next backup/action state; distinguish automatic backup from snapshot | Unverified; no change authorized by inspection |
| Storage/failure-domain and protection | Where actual backup resides, access/protection boundaries and expiry; provider claims cannot establish application consistency | Unverified |
| Organization control | Organization's account/control recovery, independent authorized maintainers, shared vault and protected emergency access/copy | Unverified; no sole laptop/person |
| Restore away from live VPS | Verified supported extraction/restore destination and procedure that cannot overwrite live POS; if panel cannot do it, use organization-controlled logical backup path with existing tools | Unverified; no assumption cross-VPS restore/export is supported |
| Genuine full recovery proof | Fresh consistent DB plus required config/media, off-server retrieval/integrity, independent isolated restore, finance/stock/revocation/immutable/retained evidence checks | Open; synthetic restore is not this proof |
| Ongoing operation | One coordinated job, retention/capacity, checked failures and maintainer visibility, replacement-machine restore | Existing timer retained; current success alone insufficient |

The simplest adequate path can combine verified provider recovery with an organization-controlled consistent PostgreSQL/config/media recovery copy using existing tools. Do not build a new framework or insist on a particular laptop, key ceremony or vendor. Resolve actual destination/custody and independent restore constraints before choosing. Provider snapshots alone do not prove current transaction consistency, separate emergency custody or a nondestructive recovery destination.

## Before cutover

Inventory actual active/last-seen devices and register assignments, affected original pending/conflicted/quarantined offline frames on each device, and open shifts/cash ownership. Server inventory alone cannot see every locally pending offline sale. Bind inventory to a short confirmed operator write pause and the exact candidate/queue protocol; do not invent zero counts or close shifts/delete queues to satisfy a gate. Establish a fresh consistent backup before protected migrations and switch. Pause must include late browser tabs/native writers; retain original request identity/proofs and all revocations.

Use forward recovery after failure, preserving every newer sale, revocation and immutable document. A VPS restore over newer live data is not an acceptable rollback. Real provider/messages/payout actions and APK publication remain excluded.
