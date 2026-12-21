# FIN02 protected activation reader proposal —17 December 2026 UTC

Prepared only. No main/shared source, runtime settings, modes, routes, financial guards, providers, database, Git or services were changed. Python source compilation passed without importing application settings. Tests below are prepared, not executed by this agent.

Coordinator command (after source/hash review):

```sh
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/apexpos-financial-activation-20261217/backend python3 -m unittest discover -s /tmp/apexpos-financial-activation-20261217/tests -p test_financial_activation.py -v
```

Nine pure/filesystem cases: exact descriptor, strict JSON/resource/schema, independent target/config/plan/review/runtime/profile drift, unsupported capability, isolated/production mismatch, root-owned read-only file, writable ancestors/file/symlinks, FIFO/hardlink/directory/oversize, invalid paths/missing/production tmp denial, wrong-owner and concurrent file mutation. Filesystem positive fixtures explicitly skip when not coordinator root; a skip must not be reported as ownership acceptance. Public synthetic files only, no keys/credentials/customer data. The tuple field `qualified_features` is declaration evidence only, not writer permission.

Existing financial_profile.py is copied unchanged solely as a pinned pure dependency. Parent integrates dedicated new module/tests only after review/execution; do not overwrite the main dependency. `read_activation` uses root-owned read-only file custody, pinned directory descriptors/O_NOFOLLOW/O_NONBLOCK and before/after fstat checks. Root-owned sticky /tmp exception applies only to explicit isolated production qualification; every descendant remains protected. Exact canonical activation bytes bind separately verified profile/target/config/plan/full-scope-review identities and an independent content pin. Expected facts must come from verified deployment/protected plan, never the file itself.

`activation_projection` is deterministic projection, not review attestation. Existing protected workflow still must verify genuine full-scope/recovery/clearance. `QualifiedPolicy` is immutable internal evidence; authoritative_admission_v2 must derive admission-required only from a separately qualified capability. No getSettings/mode/main wiring or standalone enablement is supplied. Current compiled writers and proof versions remain test-only until separately implemented and release-qualified.
