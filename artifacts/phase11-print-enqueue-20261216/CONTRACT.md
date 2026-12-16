# E04/C10 enqueue authority and captured-source contract —16December2026

Scope: observed station-wait authority gap and missing immutable captured-receipt source. No new printer/provider protocol, schema, posting mode, hardware claim or transport is proposed. Root owns shared service edits and actual execution.

The current router's dependency constructs PrintingService from canonical get_auth_actor/get_db. It has no post-wait or finalization wrapper. enqueue locks the station before checking entry-time actor.permissions; legacy cash does not execute its split-only current_context calls. It then flushes/audits/commits without a final current-session/role/register check. The prepared test must first prove that specific path rather than treating source inspection as execution evidence.

## One independently blocked baseline

`test_phase11_print_enqueue_boundary.py` uses the existing guarded synthetic receipt fixture, real legacy cash sale and opaque POS authentication. It switches the HTTP get_db override to independent sessions before the concurrent request. One session holds the actual receipt station FOR UPDATE; the reader is observed blocked through pg_blocking_pids; a third session commits revocation of its exact PosSession before releasing the holder. The test requires401/403 and no new job. A baseline200/one-job outcome is an observed failure, never accepted behavior. Stock remains99 from only the original sale; no printer transport runs. UUIDs/pids/counts are synthetic metadata, no credential is printed.

Coordinator-only sequence, from this directory:

```
python3 qualify-baseline.py prepare
python3 qualify-baseline.py baseline
```

The qualifier verifies reviewed helper/runtime/source hashes and the exact running Unix-only synthetic integrations55450/AW database. It copies only the sealed existing foreign-candidate source and adds this one fixture to a fresh source; relevant printing/auth/service boundaries must still match current main. It never starts/stops/migrates/restores a database, changes permissions, or inherits production settings. Explicit synthetic env-i, existing private FILE runtime signer and disabled external modes come from the reviewed helper. One expected pytest assertion failure is classified as reproduction only when its unique evidence marker proves200, one new job and distinct holder/reader/writer pids with genuine blocking. Startup/fixture failures do not qualify. Attempts/source/logs stay retained. The child has parsed source only; no DB/test execution is claimed.

## Narrow correction after reproduction

Capture a current authority/context proof before waiting for the station, refresh it immediately after the station wait and every relevant approval/source wait, then immediately before committing or returning an existing job. Use canonical session validation and current entity/company/branch/register membership. Re-resolve effective custom-role policy after shared WorkflowService.current_context (which normalizes preset permissions); do not introduce another authentication resolver or change session-touch/revocation behavior. Compare original/current context so a register assignment change while waiting cannot be silently rebound.

Repeat the existing operation's permission decision against those fresh permissions. Original receipt/test/kitchen permission sets, requested-employee ownership, manager-approved reprint/claim rules and station identity remain intact. Manager grants may be consumed only once in the same transaction; finalization must preserve the already validated grant and reject changed authority without consuming it again. Existing PrintJob response/payload/hash/status/attempt/claim bytes remain exact on retry; no regeneration of cached jobs. New denial must roll back new job/audit/approval effects. Current identity checks also apply to historical/replay reads; no mutable subscription gate may replace legitimate committed recovery. No broad rewriting of other printing flows is implied without their own observed defect or changed-boundary evidence.

Root qualification after a fix must cover the reproduced station wait plus custom-role/register/owner retirement, final precommit retirement, unchanged exact job recovery and rollback. Existing reprint/manager contracts require affected tests, not a new authorization scheme. Broader claim/result/ready concerns discovered during review must be recorded separately, not silently assumed solved by enqueue changes.

## Separate immutable captured-receipt source adapter

A new dedicated helper may supply payload only when a matching immutable SplitCaptureOrigin exists for an original split sale. No origin means the existing legacy source path remains unchanged. A captured origin without its original capture_receipt (old prototype), malformed/corrupt/mismatched command/native/result/source evidence or unknown contract must fail closed; never substitute current Company/settings/catalog data. Cancellation cannot become a printable sale.

Validate original sale/client/company/branch/device/employee identity, complete wrapper/native/result hashes and native command linkage. Return a deep copy of the saved cost-free capture_receipt.snapshot verbatim, with its frozen business/header/footer/names/units/prices/tax/rates/native allocations and original status. Current refund/catalog/display changes must not rewrite it. Reuse original financial proof/guard semantics; add no calculator or settlement/provider/fiscal assertion. Any explicit print metadata such as duplicate indication belongs to the new job envelope, preserving the nested original snapshot; printer configuration is independently frozen by the existing station/job owner.

The adapter must be invoked only for a NEW receipt job after fresh normal printing authority. Existing jobs return their exact saved payload first. Original cashier printing and owner/authorized reprint remain subject to existing policy; a read-only saved-receipt endpoint's opaque-only scope must not accidentally forbid otherwise authorized Backoffice printing, or grant generic history/reprint permission. New source/helper tests must verify original HTML/raw/native disclosure parity, source mutation immunity, old missing-snapshot denial and unchanged legacy jobs. They do not establish physical printer acceptance.
