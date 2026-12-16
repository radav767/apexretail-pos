# E53 first-party original capture recovery —16 December 2026 UTC

Named C10/A03/M04 boundaries. Reviewed recovery-only App composition and twelve pinned dedicated modules were imported with `python3 artifacts/phase11-pos-recovery-integration-20261216/import-reviewed.py`. Original proposal/source/handoff remain unchanged in reviewed-proposal. New split posting remains hard-disabled independently of server test mode. Ordinary cash/offline checkout does not depend on the unfinished split admission/IndexedDB/WebLock mechanism. Original cart/identity generations prevent an old acknowledgement or queued React reset from clearing a newer cart; original receipt display/archive is independent of cart clearing.

Actual build commands:

```sh
python3 artifacts/phase11-pos-recovery-integration-20261216/build-owned.py
python3 artifacts/phase11-pos-recovery-integration-20261216/build-owned.py --attempt retry
python3 artifacts/phase11-pos-recovery-integration-20261216/build-final-pos.py --attempt final
```

Node20.20.2/npm10.8.2/TypeScript6.0.3, matching lockfiles, copied owned dependencies with internal-symlink checks, clean build environment, production origins and effective PUBLIC ring SHA256 `fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf`. No installs or shared dependency mutation. Both applications' source/dependencies are copied because existing cross-app imports require them. Original copies/builds are retained.

Initial POS build exposed TS1294: the archive store's parameter property conflicts with the real erasableSyntaxOnly compiler option omitted from the proposal's narrower typecheck. Only its declaration changed to an explicit private field/constructor assignment. Initial Backoffice build passed. Fresh retry **both builds PASS**, receipt SHA256 `84388f1d5ad83623f792004a2fcc989423c7449a24989d515e12c0c8ab6d5241`.

Actual first-party recovery then exposed a separate adapter defect: native split sales deliberately retain payment_currency_code=null, but the adapter required a string. It now preserves original null, never infers a scalar currency from tender legs, and still rejects invalid types/omission/private fields. Coordinator clean-environment five pure cases **PASS23.579786ms**; exact command/source are in nullable-currency-correction/root-execution.json. Changed POS rebuilt in a fresh owned copy, including the qualified E54 backend source: **PASS**, final receipt `/tmp/phase11-pos-recovery-build-final-20261216.json`, SHA256 **b9cb86bed589c27b8c0283d4e2ee69f7994e00fcf284d48c7e736a5f272f43b3**. The previous Backoffice build remains separately bound; it was not rerun or relabelled as a new final build.

Actual complete shell commands:

```sh
python3 artifacts/phase11-pos-capture-read-shell-20261216/run-shell.py chromium --build-receipt /tmp/phase11-pos-recovery-build-final-20261216.json --build-receipt-sha256 b9cb86bed589c27b8c0283d4e2ee69f7994e00fcf284d48c7e736a5f272f43b3 --expected-head p11aw_split_capture_receipt
python3 artifacts/phase11-pos-capture-read-shell-20261216/run-shell.py firefox --build-receipt /tmp/phase11-pos-recovery-build-final-20261216.json --build-receipt-sha256 b9cb86bed589c27b8c0283d4e2ee69f7994e00fcf284d48c7e736a5f272f43b3 --expected-head p11aw_split_capture_receipt
```

**PASS Chromium153 run541693b888d5 and Firefox159 runcba420fddaa2.** Exact current backend, sealed runtime, existing PostgreSQL14.25 Unix-only synthetic55450/AW and zero competing fixture clients were checked before execution. Main loopback API18241 keeps all optional modes disabled; separate18242 enables only test-only API capture seeding. Existing synthetic FILE runtime identity is not a build keyring. No auth storage/token injection, new keys, migrations, restarts, production environment inheritance or real provider/output actions.

Actual email/PIN/shift/device navigation, reload and genuine new PIN login establish the same original actor/register. Genuine API capture plus an explicit credential-free original IndexedDB fixture supplies a lost-response recovery scenario; this is **not new-sale UI creation acceptance**. First replay response is actually lost; original body remains pending. Explicit second replay sends byte-identical body and recovers byte-identical saved response with no second stock/payment effect. Changed catalog/name/header and a newer99-valued cart cannot replace the original12-valued receipt or erase the newer cart. Rendered ordered native disclosure labels/values equal the saved split_accounting.rows exactly, rather than comparing differently formatted raw decimal precision. Archived receipt opening is GET-only, returns original bytes and never clears cart or prints. Other-tenant retained metadata is excluded.

A legitimate200 saved GET is held after fetch, actual logout retires both opaque POS and initial owner credentials, and its delayed response cannot reinstall a receipt. Original retained evidence is unchanged. After genuine new email/PIN login, a separate actual outgoing archive GET is held before transport; owner permission change commits, then that real request receives401 and POS retires to PIN. Independent exact original GET and shift requests also reject the revoked token. No fabricated response, credential revival or generalized cancellation/error exception. Original inventory and movement history remain exact; stock99 belongs solely to the original captured sale. Both browsers report zero unexpected origins/page/route errors. Service workers blocked.

Preserved failed attempts, never counted as acceptance:

- 2964d26e425d: harness omitted required PIN unlock after reload.
- e207f475360b: genuine nullable scalar adapter defect; fixed as described above.
- 3f162dcecf90: harness compared raw tender precision with formatted disclosure.
- b5f468b79a76: harness included the newly opened recovery panel in whole-cart text; corrected exact cart snapshot excludes only that non-cart subtree and retains all other text/input/select values.
- 71034a4ae03d: unscoped logout locator matched both existing menu/topbar controls; specific existing menu button selected.
- 0f890c79faa3: harness reused the correctly revoked initial owner login; now captures genuine fresh email-login response in memory and independently verifies old-token401.
- 569dd09ff034/3a63b7bbcbf1: permission-change timing made the UI retire before a click, while a periodic401 was not deterministic; final controlled outgoing GET tests the actual denial directly.

Every failed source/unique log/text/screenshot and later narrowly reviewed correction is retained in the shell artifacts. The initial HANDOFF remains labelled prepared-only; actual unique execution/result records provide acceptance. Do not rewrite historical manifests to erase failed evidence.

The production public-ring build intentionally does not trust the separate synthetic FILE runtime identity; the observed fixture authorization-key warning is not suppressed. These historical/current-authority journeys do not qualify the final production entitlement or offline lease configuration.

After qualification only trailing whitespace in App was normalized for git diff --check. `node artifacts/phase11-pos-recovery-integration-20261216/normalize-trivia.mjs` verifies the complete TypeScript6.0.3-emitted JavaScript is byte-identical. TRIVIA-NORMALIZATION.json binds original tested App3f7b691f… and normalized main3386c778…; original build/source/browser receipts were not rewritten or relabelled. The separately qualified, unregistered E55 backend foundation was integrated afterward; these shell builds are not final AX/full-release artifacts.

Remaining: authoritative legacy/admission/abandonment/native-writer and order/offline ingress proof before new split posting; full Backoffice/final profile/configuration/installed queue/device/native output/operator acceptance; actual card/mobile/provider contracts. No PWA/offline installed upgrade, physical printer, real payout, provider delivery or full-scope release acceptance is inferred. Existing queue/lease/revocation/immutable evidence safeguards remain. Production and Super Admin stay closed.
