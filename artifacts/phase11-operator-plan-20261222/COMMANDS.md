# E67: one current operator plan and independent ordinary software checks

Code baseline confirmed before work: `/tmp/apexpos-phase11`, `phase11/baseline-reconciliation`, `cff1b228063d81139165914f2bab89dd19982f43`. The operator plan is `docs/PHASE11-OPERATOR-TEST-PLAN-2026-12-22.md`. No application code changed and no defect was demonstrated by these new checks.

## Retained scopes and exact build pairing

`python3 artifacts/phase11-operator-plan-20261222/verify_build_pair.py` passed. It verifies current POS relative imports and POS scripts/config/locks/public assets against E64, all recorded current frontend inputs against E66, every existing POS/Backoffice dist file, and the shared previously verified PUBLIC build input. It records the exact source identity, import/input/artifact hashes and dist directories in build-pair-verification.json. The canonical artifact-manifest digests use sorted compact JSON. No production build, dependency install, runtime switch, key generation or validation change occurred.

POS is the retained E64 build of55bea65 with unchanged current POS/local-import/build inputs; Backoffice is the retained E66 build matching currentcff1b22 frontend inputs. These are ordinary frontend build-pair facts, not an installed APK identity, current backend/runtime/schema acceptance or full-scope release freeze. Source/backend/runtime/configuration input still has to be bound at the actual operator run. Restricted release impact is unchanged.

E50 and E61–E66 passed unchanged scopes remain closed. Prior sources/builds/logs/check artifacts were not edited, and their functional suites were not rerun. The existing actual58mm Bluetooth Android receipt report remains current evidence for that setup.

## New permitted functional scope: I01/I03/I04 assembled sharing

E63 exercised a directly supplied sharing component and compose intent, not the assembled StockWorkflowPanel saved-output→file-share/cancel/unsupported-file-share paths. These three previously unexecuted software journeys were checked in each actual Chromium/Firefox browser against the unchanged current components:

1. Choose an existing saved output in the actual document workspace, prepare its PDF, affirm recipient permission and request a system file share. The intercepted OS call receives the exact synthetic original bytes, PDF MIME type and original-output filename. UI states handoff only; all HTTP requests are GETs.
2. Cancel the intercepted OS share: UI says cancelled/unconfirmed, no automatic resend. A second successful handoff requires another explicit operator click and reuses the original output bytes.
3. Simulate unavailable file sharing: no OS share occurs. The fallback downloads the same original bytes, then the explicit manual WhatsApp compose control opens an intercepted intent that still requires manual attachment and makes no delivery claim.

All six journeys passed. browser-results.json records cases and browsers. No actual WhatsApp application, recipient message, provider, permission attack, financial post, stock effect or admission/security workflow was invoked. The synthetic file is only a bounded PDF-header fixture, so this is not PDF renderer/native application/physical output acceptance. Existing E34 renderer and E63 controls evidence remains separate.

`prepare.py` copies current hash-matching frontend inputs and complete matching pinned dependencies to a fresh disposable workspace, recorded in environment.json. It does not overwrite an original/dirty checkout or prior fixture/build. To reproduce only this new scope: prepare the fixture; start its Backoffice Vite on127.0.0.1:5200; run `node artifacts/phase11-operator-plan-20261222/browser-checks.mjs`. External HTTP hosts are blocked, the fixture adapter rejects API mutations, and OS/compose handoffs are intercepted. Local browser/server launch needed normal sandbox permission. The server was stopped after checks.

## Plan validation and requirement-level result

The single plan gives ordered ordinary selling/customization, display, counts, original-document and manual sharing steps, expected results, existing evidence and exact remaining device/provider/runtime/configuration/operator acceptance. It identifies the exact build pair rather than claiming an unverified installed or integrated runtime. External decisions remain in the existing single consolidated programme table. No new input request, provider subscription, purchase or second operator plan was created.

New functional evidence advances I01/I03/I04 assembled handoff/cancel/fallback acceptance only; those requirements remain U for real configured/installed/provider/operator acceptance. D06–D11/B09–B12/L01 gain an executable operator plan and reuse existing software evidence; they receive no new functional-pass claim. Planning/build verification is not completion of a requirement. Acceptance counts remain A1/U80/M5/B7.

Plan steps that need unresolved admission/security, new split/offline-queue ingress or protected profile activation are ON HOLD. Existing live queues/pending requests and immutable source/document/output evidence remain untouched. No deployment or Super Admin commissioning.
