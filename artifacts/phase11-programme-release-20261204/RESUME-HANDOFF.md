# Retained strict-peer AR state —2026-12-06 root execution handoff

No child privileged execution. Root's actual first run passed strict owner/app
peer principal checks and protected AR migration/interruption (exit75). Newer
application fixture then failed before its seed commit: PosSession has no
assignment_revision constructor field. Exact cluster was stopped in finally;
original dump, failed logs, AR state and generated private test keys were retained.
No final rehearsal success/result is claimed.

Corrections in newer-services.py remove only the invalid fixture keyword, reuse
and locally verify the existing private RSA key/public ring without printing or
rewriting them, and add an explicit check that the original session remains
revoked while fresh PIN login creates a DIFFERENT session ID. No application or
shared ops source is changed by this worktree. Initial original-row SQL comparison
is still required before claiming that the failed seed rolled back.

Root reviews/runs these separately, from `/tmp/apexpos-phase11-programme-release`:

```text
/usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 python3 artifacts/phase11-programme-release-20261204/resume.py inspect
```

This checks the retained pointer/payload/plan pins, strict peer config, stopped
state, absence of ids/newer completion, and existing private key/ring agreement.
It does not start a server, migrate, restore or write business rows.

```text
/usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 python3 artifacts/phase11-programme-release-20261204/resume.py start-inspect
```

This starts ONLY the exact retained cluster. A read-only owner transaction verifies
database/user/data-directory/UTF8/no TCP listener/no other clients, compares every
original column/row/numeric/ownership/guard control to the original failed attempt,
and verifies AR preparation tables are empty. The original run explicitly granted
only app CONNECT before its failed bootstrap; that known window is verified
(`connect=true`, `schema_create=false`), while every original business control is
compared unchanged. No silent role/data comparison exemption. Counts come from
actual metadata, not an assumed table count. Failure stops the exact cluster;
success intentionally leaves it running for the next separately reviewed step.

```text
/usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 python3 artifacts/phase11-programme-release-20261204/resume.py continue
```

This rechecks the exact inspected snapshot, executes the corrected actual service
fixture as OSnobody/DBapex_user using retained private test configuration, fences
CONNECT/DDL again, and invokes the pinned protected worker/guard with NEW current
synthetic inventory/clearance to resume ONLY AS→AT. It then verifies newer finance/
stock/refund/debt/shift/revocation/immutable output/retained queue state, genuine
fresh PIN authentication and exact original-request replay without extra effects.
It re-fences and stops ONLY the retained cluster in finally. It never provisions,
restores AQ again, resets a schema, downgrades or clears a queue. New failure logs
are exclusive files; partial newer business evidence blocks blind reseeding.

If operator review pauses after successful start-inspect, the bounded stop is:

```text
/usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 python3 artifacts/phase11-programme-release-20261204/resume.py stop
```

All aggregate controls/raw logs/tokens/key material stay in the existing private
/tmp paths. Repository outputs are sanitized booleans/counts/hashes only. Current
interim source5187aee plus the exact reviewed owner-worker overlay is not the final
full-scope frozen candidate; no live maintenance/device/queue/open-shift clearance,
provider/hardware acceptance or production deployment is asserted.
