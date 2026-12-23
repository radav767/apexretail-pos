# Phase11 practical operator test plan — 22 December 2026

**Original plan baseline:** `cff1b228063d81139165914f2bab89dd19982f43`; current E69 application source `9b252a859822a670af1f0bc2bd32c22c8d87bbae`, `phase11/baseline-reconciliation`. This is one plan for ordinary daily POS selling, customer display, counts, original saved documents and manual WhatsApp sharing. It reuses the [current requirement ledger](PHASE11-PROGRAMME-BACKLOG.md#current-requirement-ledger--reconciled-22-december-2026), existing modules and E61–E66 evidence. An implemented/unaccepted requirement is not a request to rebuild it.

**Current status:** the E69 private staging environment is running for ordinary operator acceptance. Its source/schema/runtime/assets are qualified for that bounded use; full-scope financial release and installed-device/operator acceptance remain unqualified. Restricted admission/security work remains unresolved. No deployment or Super Admin commissioning is part of this plan.

<a id="environment-readiness-for-actual-use--inspected-22-december-2026"></a>

## Environment readiness for actual use — started 23 December 2026

**E69 readiness: RUNNING for independent ordinary workflows.** The explicitly authorized disposable environment uses application commit `9b252a859822a670af1f0bc2bd32c22c8d87bbae`, without application edits. Full financial/release qualification remains unresolved. E68 was the earlier read-only inspection with no matching environment; its [immutable inspection evidence](../artifacts/phase11-operator-environment-20261222/INSPECTION.md) remains historical, superseded only for current environment availability.

| Access / identity | Exact current value |
|---|---|
| POS | **https://localhost:18443/pos/** after SSH tunnel and certificate setup below |
| Backoffice | **https://localhost:18443/** in the same dedicated browser profile |
| Environment root | `/tmp/apexpos-operator-20261223-8touiabi` |
| Configuration SHA256 | `ec931e93edb09203338746d843c948dd1ea9aa1facb63b624f8256820f7c464c` — [full manifest](../artifacts/phase11-private-operator-20261223/configuration.json) |
| Source | `9b252a859822a670af1f0bc2bd32c22c8d87bbae`; tree `ebebc83390996a1d0aeb167f2f4912bb97512896` |
| Schema / database | New `phase11_operator_synthetic`; genuine `alembic upgrade head` from empty DB to `p11ay_checkout_abandonment`, no stamp or guard removal;116tables/144triggers observed |
| Runtime | CPython3.11.18, PostgreSQL14.25; exact runtime/document-lock versions and interpreter hash in the manifest/qualification record |
| Routing | TLS gateway `127.0.0.1:18443`, fixed synthetic API `127.0.0.1:18445`; PostgreSQL only private Unix socket at root/private/socket, port55461, no TCP listener. `/api` and compiled Open Backoffice remain on this staging origin. No production fallback. |
| Build | Complete pinned build inputs; standard production-mode builds with staging-only origin/public ring; affected POS base rebuild for `/pos/`. [Every source/input/output hash](../artifacts/phase11-private-operator-20261223/build-result.json); [served-byte/runtime/schema audit](../artifacts/phase11-private-operator-20261223/qualification.json). E64/E66 production-origin assets remain unchanged. |
| Configuration / limits | `APP_ENV=production` describes runtime behavior, **not live production**. All listed unfinished financial/email/delivery/dispatch/accounting/print modes disabled; no provider workers. New staging-only signing identity, unchanged signature validation, no production key access/change. Non-superuser app role owns this disposable schema: this is ordinary fixture qualification, not a protected financial deployment profile. |

### Windows access and protected synthetic login

Use the existing authorized SSH account (commands show `root`). Keep this PowerShell window open; local port18443 is part of the exact origin and must remain18443:

```powershell
ssh -N -T -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 18443:127.0.0.1:18443 root@187.77.179.100
```

In a second PowerShell window, retrieve the public staging CA over SSH, verify its exact SHA256, then trust only that certificate for the current Windows user:

```powershell
$ca = Join-Path $env:TEMP 'apexpos-phase11-operator-ca.cer'
scp root@187.77.179.100:/tmp/apexpos-operator-20261223-8touiabi/staging-ca.cer $ca
$expected = '1a411ed1e23f3d223c80a678b5ab27b24f72c9d5667ed42635e420647b684cf4'
if ((Get-FileHash $ca -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'Staging CA digest mismatch' }
Import-Certificate -FilePath $ca -CertStoreLocation Cert:\CurrentUser\Root
```

Certificate expires **30December2026 07:03:14 UTC**. Use Edge/Chrome on Windows with the current-user trust store; do not bypass certificate errors. Use a fresh dedicated browser profile to preserve existing real POS storage/queues:

```powershell
$profile = Join-Path $env:LOCALAPPDATA 'ApexPOS-Phase11-Operator'
Start-Process msedge.exe -ArgumentList @("--user-data-dir=`"$profile`"", 'https://localhost:18443/pos/')
```

Open Backoffice in that same profile. A separate reviewer profile avoids normal shared-session replacement. Retrieve random synthetic owner/reviewer passwords and operator PIN through protected SSH only; the root-owned file is0600 and is neither served over HTTP nor committed:

```powershell
ssh root@187.77.179.100 "cat /tmp/apexpos-operator-20261223-8touiabi/private/operator-login.txt"
```

The owner is `operator@example.com`, reviewer `reviewer@example.com`. Log in normally; keep passwords/PIN out of chat, screenshots and Git. Register/select this browser's synthetic terminal through the existing normal flow; no terminal limit was changed. The observed capacity is one active terminal, with no configured allowance/available-slot value. If the actual browser hits a normal licensing/setup denial, record it and stop that dependent step; do not alter the allowance or guards.

### Supported steps and prepared records

S1/S2/S4, V1/V2, N1/N2/N3/N5, P1 and W1/W2 can proceed independently within their row requirements. Real device/OS/AT, scanner, customer screen and WhatsApp handoff remain operator acceptance. W1 cancel and W2 manual attach must stop before sending. **S3 cash posting, N4 movement/approval qualification and W3 real sends remain BLOCKED for this run.** Zero-float shift opening is allowed; payment/sale/refund/provider/financial writes are excluded by the gateway. Do not retry them through direct backend access. For N3, save measurements/reload/reviewer reads only; do not submit/approve/post stock effects. This deliberately limits the original row's full journey.

Three synthetic standard items cost12.00, zero tax,100each, barcodes `P11-OP-1`, `P11-OP-2`, `P11-OP-3`. Use fresh partial practice count `437f98b1-a4f4-4c28-ab46-013c1e4d48ae`. A saved A4 count sheet already has real HTML and rendered original PDF; [fixture IDs](../artifacts/phase11-private-operator-20261223/fixture-result.json) identify the template/count/document/output. Original PDF SHA256 is `745417c103c3a6fffc16082c5c6b40404305d75f2ab9c7d7e72ad047ba294a69`. Do not overwrite the original output. Three items suffice for ordinary practice; realistic >50-position/ambiguous-lot/physical scanner acceptance remains pending, not inferred from this seed.

New staging checks passed: actual Chromium normal BO managed-session login/count/PDF and POS login/PIN/zero-float shift/selling view; actual API reviewer read, scan, saved measurement with unchanged stock, saved HTML/PDF original bytes; exact source/runtime locks, genuine schema head, TLS chain/hostname, served assets and private listeners. No sale, count approval, real recipient or provider action was executed. [Evidence and limits](../artifacts/phase11-private-operator-20261223/COMMANDS.md). Unchanged E61–E68 evidence stays closed.

### Exact status, stop, restart and cleanup

These commands affect only this new environment; stopping retains its database, keys and synthetic records. Ctrl+C in the SSH-tunnel window disconnects your browser but does not stop VPS services.

```powershell
ssh root@187.77.179.100 "python3 /tmp/apexpos-operator-20261223-8touiabi/control.py status"
ssh root@187.77.179.100 "python3 /tmp/apexpos-operator-20261223-8touiabi/control.py stop"
ssh root@187.77.179.100 "python3 /tmp/apexpos-operator-20261223-8touiabi/control.py start"
```

After recording operator evidence and closing its dedicated browser, **cleanup permanently deletes only this disposable environment**, including its synthetic database/credentials/keys/build copy. It has not been run:

```powershell
ssh root@187.77.179.100 "python3 /tmp/apexpos-operator-20261223-8touiabi/control.py cleanup"
Remove-Item 'Cert:\CurrentUser\Root\E513B2DB264F24EF5C6969055A281EB0F44BBE81'
```

Retain the dedicated browser profile until any synthetic pending requests are recorded; do not clear real browser queues. No public exposure, production nginx/service/firewall edits, production data access or Super Admin commissioning occurred. Restricted work and full-scope release remain unresolved. The single consolidated programme input table still owns provider/product/device decisions, including existing successful Android58mm Bluetooth receipt evidence.

## Identify the candidate before an operator run

| Item | Recorded baseline / what to record at the run |
|---|---|
| POS web assets | Current operator assets: E69 staging build/hash manifest above. Retained E64 standard production-origin build from55bea65. Its POS source, local imports, scripts/configuration, lockfile and public assets match currentcff1b22. `artifacts/phase11-ordinary-production-build-20261222/build-result.json` records every output hash. |
| Backoffice assets | Current operator assets: E69 staging build/hash manifest above. Retained E66 standard production-origin build; its complete recorded frontend inputs and changed-source hashes matchcff1b22. `artifacts/phase11-count-operator-20261222/build-result.json` records every output hash. |
| Pair verification | [Read-only verification](../artifacts/phase11-operator-plan-20261222/build-pair-verification.json) identifies the exact existing dist directories and individual artifact hashes. No rebuild or activation is needed to establish this pairing. E69 performs that affected-scope assessment for staging-origin/public-input changes and records its own build pair. |
| Run record | Date; operator and reviewer; nonproduction candidate URL/build identity; browser/OS/app version; device model; actual branch/register; company/branch/device preference scope/version; supported currency/tax configuration; scanner/display/printer model and connection used. Record IDs and redacted observations, never credentials or customer content. |
| Environment | Use an authorized isolated business/branch and disposable test records on an existing supported ordinary configuration. Do not change optional posting modes or guards, reset live data, replay/clear existing queues, or substitute an older restore. Confirm that `/api` and the configured Backoffice target route only to the approved isolated candidate, never to live business data. Record APP_ENV and existing relevant runtime flags without changing them, plus the actual schema/runtime/configuration identity through the established environment handoff. E69 verifies these runtime facts only for the disposable staging identity above; it does not qualify a financial deployment profile. |

All external decisions remain in the **one [consolidated input table](PHASE11-PROGRAMME-BACKLOG.md#consolidated-external-inputs--single-programme-list)**. The “still needed” column below states the acceptance condition for each journey; it does not create another provider/product decision list.

Use three outcomes: **PASS** with observed evidence; **FAIL** with a reproducible ordinary defect; **BLOCKED** with the exact missing input/reference. A simulated OS share or fixture API response is software evidence, not an operator/provider/hardware pass. Reuse unchanged passed software evidence instead of rerunning it. Run the pending installed/operator conditions only on the identified candidate and configured environment.

## Run order and expected results

Use the supplied synthetic operator and Backoffice reviewer under existing permissions. In E69, practice cart preparation only; sale posting and stock approval remain blocked. For the simple cash example, prepare a disposable standard item at12.00, quantity1, zero tax, supported two-decimal base currency, and stock100. If the actual supported fixture uses tax/other precision, write its independently expected total before starting; do not alter live price/tax/currency settings to fit this example. Use synthetic customer/contact data and existing templates.

### 1. Daily selling and configured daily actions

| ID / requirement | Operator action | Expected result / evidence | Status and exact remaining acceptance |
|---|---|---|---|
| S1 — D06, C06 | Open ordinary POS, select the assigned branch/register and current shift. Add the test item; open customer selection or quick-create, cancel, then return to selling. | Item, quantity, current total and checkout progress remain. Customer cancellation creates no customer or sale. Secure Open Backoffice, Request recovery and ordinary selling remain reachable. | Existing software evidence retained E01/E04/E07. Still needed: this assembled journey on the actual supported business/device/app version; C06 cancel/failure coverage remains in the inventory. |
| S2 — D07/D08/D10 | In Backoffice: Settings → Appearance & Navigation → Presentation → Daily POS presentation. Use a disposable company/branch/device override: list view, stacked checkout, touch sizing, preferred colour scheme and reordered permitted daily actions. Save and refocus the existing POS tab. After its test cart is completed or safely handled through the existing workflow, reopen POS once to check preference persistence. | Saved effective settings appear for the intended scope; inheritance is deterministic. The existing cart remains. Changing appearance does not post a sale, change totals, lose a pending request or remove recovery/logout/Open Backoffice. Administration remains in Backoffice. | E34/E61/E64 retained; no customization rebuild. Still needed: exact installed/app/browser configuration, supported scope/assignment, operator navigation and device/accessibility witness. |
| S3 — D06, ordinary cash only — **BLOCKED in E69** | Where the established ordinary cash path is independently available, enter11.00 for the12.00 example, then correct to12.00 and confirm once. | Invalid tender gives an actionable correction and no sale. Correct tender produces one original sale/receipt, change0 and one stock reduction100→99. Record sale ID and displayed original receipt, using existing review tools. | E50 retained. Manual installed journey remains pending. If this candidate requires any unresolved admission/profile/financial prerequisite, mark **BLOCKED**; do not enable a mode, use a synthetic production profile or qualify the restricted boundary. No card/mobile/split/collected-credit test is included. |
| S4 — D06/D10/D11 | Open Sales activity/history and permitted stock lookup; return to the current cart. Use large text, narrow screen and keyboard/touch on the actual device. | Original history is discoverable; daily navigation preserves the active cart. Controls and labels remain operable without overlapping critical actions. | Existing bounded evidence retained. Still needed: actual supported browser/device/native AT and operator acceptance across the configured daily surfaces. |

### 2. Customer display

| ID / requirement | Operator action | Expected result / evidence | Status and exact remaining acceptance |
|---|---|---|---|
| V1 — D07/D09 | With a fresh confirmed preference of Customer display → Read-only cart window, use **Open customer display**. Place the viewer on the actual supported customer screen/window. | Only current item/quantity/amount, discount/subtotal/tax/total/currency appear. It opens by explicit action and does not become an administration/payment UI. If unsupported or popup-blocked, record that exact device/browser limitation. | E34/E62 retained. Still needed: assembled real POS cart→viewer journey and the actual display/window/OS/browser combination, same-origin BroadcastChannel support and allowed popup/windowing; browser-component output is not hardware acceptance. |
| V2 — D09/D11 | Add/remove an item, change its quantity, then complete the independently permitted ordinary cash journey or explicitly end the test cart. Leave the viewer alone briefly after closing its publisher. | Viewer follows the visible cart amounts without requiring a reload. An unchanged heartbeat does not repeatedly announce identical totals. A cleared cart shows none of its prior items. After the publisher closes, the viewer returns to its waiting state within the existing freshness timeout. | E34/E62 retained; do not repeat the unchanged component suite. Still needed: actual installed/touch/screen-reader/customer-display observation and readable large-text output. No authority/revocation/admission stress test is included. |

### 3. Counts and count sheets

Open Backoffice → Inventory → Purchasing, counts & documents → **counts**. Use an existing actual branch location; there is no new warehouse abstraction. Prepare a partial/category count first, then the supported larger scope with more than50positions, a known SKU/barcode and an ambiguous variant/lot label where applicable.

| ID / requirement | Operator action | Expected result / evidence | Status and exact remaining acceptance |
|---|---|---|---|
| N1 — B09/B12 | Choose the category/products, **Save count draft**, reopen/reload the saved count. | Saved scope and positions remain; a draft changes no stock. Retained requests stay discoverable. Unavailable physical positions remain explicit, not silently replaced. | E34/E66 retained. Still needed: realistic final-candidate scale/unavailable positions and witnessed installed full/partial/category resume. |
| N2 — B11/B12 | Scan a known code using the actual scanner/keyboard wedge, including a row on a later page. Scan it again; also scan the ambiguous lot label and an unknown code. | Known code selects/focuses the original position and clears accepted scan input. Repeating it works. Scanning changes no measurement. Ambiguous lots require a choice; unknown code reports no match and returns focus for correction. | E66 synthetic105-row journeys retained. Still needed: actual scanner model/transport/input mode, device/browser focus behavior and supported variant/lot/held/unassigned position witness. |
| N3 — B09/B10/B12 | Leave one position blank and enter an explicit0in another. Save measurements and reload. E69 stops at saved measurements and reviewer reads. In a separately qualified future run, submit only after every required position is explicitly counted. Reviewer reviews the variance and reason. | Blank remains uncounted;0is a saved physical count. No implicit zeroing or approval. Successful saves survive reload. Original request recovery uses the existing exact retained action. | E03/E34/E66 retained. Still needed: real final-configuration/operator review and supported locations/valuation. Do not manufacture lost responses on live queues. |
| N4 — B10/B11 — **BLOCKED in E69** | In the approved disposable fixture, make an ordinary stock movement after opening a count, then review that stale count. Use the existing review of any unconfirmed action, followed by an explicit reasoned recount. | Changed cutoff requires review/recount; no stale approval posts a variance. Recount obtains a fresh scope/cutoff and old measurement/sheet evidence remains. A final permitted approval owns one variance effect. | Domain/race evidence E03/E34 retained; E66 UI conflict is simulated. Still needed: actual final-config stock-movement/reviewer/operator acceptance. If the movement/approval path depends on the restricted boundary, mark BLOCKED and continue saved-sheet reads. |
| N5 — B12, I01/L01 | Select an existing count-sheet template; save a snapshot, prepare its PDF, reopen it from saved-sheet history and reload its bookmark. Later recount and reopen the older sheet. | Original count/document/PDF chain is discoverable. Download reuses the saved PDF. The older sheet remains its original snapshot after later measurements/recount; opening it never regenerates a document or changes stock. | E34 real PDF evidence and E65/E66 software recovery retained. Still needed: actual count-sheet rendering/physical output on the supported device/printer/paper, legible complete positions and native AT/operator witness. The existing template/font/script and pinned document-renderer profile must be available; unsupported text requires review, not an invented font substitute. The reported Android58mm receipt does not certify a count sheet. |

### 4. Saved documents and manual WhatsApp sharing

Open the **documents** tab in the same Backoffice workflow workspace. Use an existing synthetic original document and its saved PDF. Do not create a replacement financial source to obtain a shareable file.

| ID / requirement | Operator action | Expected result / evidence | Status and exact remaining acceptance |
|---|---|---|---|
| P1 — I01/L01 | Select a saved original HTML/PDF output, reload its bookmark, and use browser back/forward between two originals. Download the selected PDF. | Selection reopens the same original record/bytes; an older delayed read does not replace the newer selection. Navigation is read-only and does not resend a pending action or create a sale/document. | E63/E65/E66 retained. Still needed: installed supported browser/operator/layout/source-purpose coverage and physical output. |
| W1 — I03/I04 | Under **Share original document**, prepare the selected saved PDF and affirm permission for the intended recipient. Choose **Share verified original PDF**, select WhatsApp if offered, then cancel once. | Correct original file/name is handed to the system. Cancel remains unconfirmed and produces no automatic resend; a second attempt requires another explicit action. No new sale/document/payment is created. | E67 new assembled frontend check uses an intercepted OS share. Still needed: actual installed OS/WhatsApp file-share support, a supported secure app/web origin with File/Blob/digest APIs and explicit user activation, correct attachment/recipient and operator cancellation observation. No Business API account is required for this manual path. |
| W2 — I03 | If system file sharing is unavailable, choose **Download verified PDF for attachment**, then **Open WhatsApp compose — attach PDF manually**. Select the intended recipient and attach that downloaded file. Stop before Send unless named-message/recipient permission is recorded. | Downloaded bytes/name match the saved PDF. Compose alone neither attaches the PDF automatically nor confirms delivery. The operator deliberately attaches the original; the UI reports handoff/intent truthfully. | E67 new assembled fallback check intercepts compose and uses a synthetic PDF. Still needed: actual OS download location/WhatsApp attachment path, permitted compose popup/application opening and authorized recipient journey. No API/provider commissioning is needed for manual attachment. |
| W3 — I03/I04 | Only after the explicit named-test permission is recorded, the operator sends the one agreed original to the controlled recipient and obtains recipient confirmation. | The receiving application/recipient confirms the correct attachment. Record observed app/recipient status separately from ApexPOS handoff; never infer inbox delivery from a browser success message. | **Not executed by this task.** Actual recipient/message permission and installed WhatsApp/device are required. Until then mark BLOCKED; no real message or provider action is authorized merely by this plan. |

Configured email is a separate I02/I04 acceptance dependency: the provider is still unchosen. SMTP/API product, authenticated sender/domain, protected configuration/worker, controlled recipient and explicit real-test permission remain in the single consolidated input table. Manual WhatsApp tests do not satisfy email acceptance. Payment/fiscal/accounting integrations and marketing-site acceptance are outside this run.

## Record results and stop conditions

For each ID record: PASS/FAIL/BLOCKED; operator/date; candidate/app/browser/device identity; existing record/request/output ID; expected versus observed result; redacted screenshot/file digest where useful; exact blocker reference. For a failure, preserve the original pending body and evidence, stop its dependent step, and report a small reproducible ordinary defect. Do not clear/rewrite a queue, replace an immutable output, guess a provider outcome, or alter modes/permissions to get a pass. Unrelated read-only journeys may continue.

The user's successful receipt test from Android POS on an Android phone to a58mm Bluetooth printer is **current evidence for that setup**. Record its brand/model/app version when available; do not relabel it “no printer tested” or require another purchase just to repeat it. Binding that report to the current candidate, reconnect/retry/output/accessibility and count-sheet acceptance remains distinct.

Any step requiring unresolved admission/security, new split posting, original offline-queue upload/transfer qualification or full financial-profile activation is **ON HOLD**, with the inventory's release impact unchanged. Do not test, reproduce or repackage that work. The overall release remains unqualified even if every permitted step above passes. Super Admin remains closed.

## Software evidence used for this plan

E50 daily cash correction; E34 scoped preferences/customer display/count domain/real PDF; E61 ordinary management forms; E62 display accessibility/heartbeat; E63 mail/manual compose controls; E64 production-origin build; E65 saved HTML recovery; E66 scan/sheet/operator UI. These unchanged scopes stay closed and were not rerun for planning.

E67 adds only read-only current-source/build-pair verification and the previously unexecuted assembled saved-output → file-share/cancel/manual-fallback checks, with synthetic PDF/HTTP data and intercepted OS/application handoffs. See [commands/results/limits](../artifacts/phase11-operator-plan-20261222/COMMANDS.md). No production rebuild, runtime switch, live data/queue mutation, actual message, deployment or native acceptance is claimed.

E69 adds only the newly authorized staging build/runtime/schema/ordinary API/browser checks and private access handoff above. Prior E61–E68 tests/builds/evidence are preserved; only affected staging assets were rebuilt.
