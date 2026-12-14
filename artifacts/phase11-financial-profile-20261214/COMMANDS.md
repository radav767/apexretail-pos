# FIN02 declaration validation prerequisite —14December2026 UTC

Named scope: FIN02 in `docs/PHASE11-FINANCE-PRODUCTION-CLOSEOUT-2026-12-05.md`, under `docs/PHASE11-QUALIFIED-FINANCIAL-PROFILE-CONTRACT.md`. This is strict declaration/independent-identity validation only. It does not enable a financial mode, provide activation, commission a feature, qualify production posting or satisfy original requirement acceptance.

New dedicated source `backend/app/core/financial_profile.py` imports only the standard library and has no settings/environment/filesystem/database/provider reads. Exact `financial-profile-v1` schema requires the documented identity fields, the five exact mode names under `modes`, and the same five exact names under `capability_contract_sha256`. Each feature has a contract SHA256 even while disabled. No path, credential, activation or acceptance-review field is accepted. Trusted file custody/ownership and full-scope review remain separate responsibilities of the existing protected release workflow.

`parse_profile(raw_bytes)` bounds input to16KiB, rejects duplicate keys at every depth, nonstandard JSON constants/numbers, invalid UTF8/deep invalid JSON, unknown/missing fields, non-lowercase/full-length hashes, non-full commit identities and invalid schema/environment/mode versions. It returns frozen identities/tuples and the SHA256 of the exact original bytes; equivalent reordered JSON does not substitute for those bytes. Error messages never echo supplied values.

`validate_for_target` additionally requires independently supplied exact target identity, effective five-mode configuration, reviewed contract digests and an explicit supported-qualified-feature set. Isolated-production-qualification and production are distinct exact identities. An all-disabled profile validates with zero qualified features and conveys no authority. An unsupported qualified feature fails closed. No arbitrary cross-feature dependency was invented: separately qualifying historical returns need not enable new capture. No supplied profile can enlarge the caller's capability boundary.

Pure test command executed in a clean environment with no production imports/settings:

```sh
env -i PATH=/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/apexpos-phase11/backend /usr/bin/python3 -m unittest discover -s backend/tests -p test_financial_profile.py -v
```

Result:10 cases PASS,0.016s. Evidence covers disabled/no-activation semantics; each feature's supported-boundary denial; every target identity field drift; both directions of isolated/production mismatch; effective configuration and reviewed-contract disagreement; duplicate nested/top keys; secret/path/unknown/missing field denial without echo; invalid hash/commit/schema/env/mode values; bounded bytes, bad encoding, deep JSON and forbidden numeric constants; exact raw-byte identity; immutable parsed state; and invalid trusted-input denial. These are source/parser tests, not application/API/DB/concurrency/first-party/release tests.

Coordinator reviewed the complete validator and fixture, then independently ran the same clean-environment unittest command:10 cases PASS,0.012s. No existing accepted application tests were repeated and no profile was activated.

`git diff --check -- backend/app/core/financial_profile.py backend/tests/test_financial_profile.py` returned0, but both files were new/untracked at that time; this check alone does not inspect their eventual staged patch. Coordinator must perform the normal integration check.

Source SHA256:

- `backend/app/core/financial_profile.py`: `2cc455b9c927c0659c02246949833619417f470c9c54e0c36e47187a7da5a886`
- `backend/tests/test_financial_profile.py`: `47c1eb414745480b0229638e44fe8c1b220b4681ffd185966dcafaf6be696b57`

Remaining FIN02 work is unchanged: existing protected-plan/profile/activation integration; actual deployed identity/config/schema/keyring custody; separately versioned production-proof/result wiring preserving old replay and guards; exact isolated production-configuration API/service/UI/ledger/queue/concurrency qualification; then genuine applicable operator/provider/physical acceptance and all full-scope release/security/recovery/maintenance gates. No shared source/config/ops/mode/writer file was changed. No Git write, privileged command, provider/production action or dependency install was performed by this worker. Super Admin remains closed; one-VPS recovery scope is preserved.
