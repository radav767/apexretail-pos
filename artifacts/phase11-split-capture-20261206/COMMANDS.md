# FIN03 original C10 bounded split capture — prepared, not accepted

Dedicated worktree `/tmp/apexpos-phase11-programme-split-ui`; initial base6adefc7.
Only new files are owned here. Coordinator owns native command/router/model and
checkout wiring. Existing financial/security writers and their legacy fingerprints
remain authoritative. No provider, card/mobile/offline mode or production switch.

Prepared: strict review/capture/cancel schemas; existing SalesService and original
SplitRepository/CurrencyService/planner reused for nonpersisting projection; cloned
stock/lot rows and existing FEFO allocation hook with transient allocation evidence;
full original wrapper/native/outcome immutable proof; proposed AV after actual AU;
same native sale mutex and cross-route cancellation fence. Capture uses the existing
native writer in the wrapper transaction, not `split.create`'s premature outer
commit. Original result bytes persist atomically. Review is neither a reservation
nor manager authorization. Captured accounting is not actual provider payment.

`python3 artifacts/phase11-split-capture-20261206/qualify-pure.py` executed by root
with inspected sealed interpreter/explicit invalid localhost:1 DSN and disabled
modes:5casesPASS0.189s. No DB connection/provider/migration.

`env -i PATH=/usr/bin:/bin HOME=/tmp /usr/bin/node pos-web/tests/splitCapture.test.mjs`:
7controller casesPASS (lost response/exact original retry, wrong total/change/tender,
identity/offline/cart fences, committed-wins cancellation, no durable-store fallback).
Initial `node --test` reported only a file-level case; direct native node invocation
shows all7 named cases, archived in `controller-pure-tests.log`. These use an in-memory
CAS stand-in and do NOT prove IndexedDB concurrency or real-shell acceptance.

`env -i PATH=/usr/bin:/bin HOME=/tmp /usr/bin/node artifacts/phase11-split-capture-20261206/typecheck.mjs`:
4dedicated POS sources strict-typecheckPASS, locked existing TS6.0.3 dependency seed
read-only, no npm installation/shared writes. Typecheck is not a production build.

Prepared, UNEXECUTED until root inspection:

- `python3 artifacts/phase11-split-capture-20261206/qualify-api.py prepare|inspect|migrate|tests|stop`.
  Uses only exact reserved synthetic integrations UTF8/C/C cluster55450 and fixed
  disposable dbname. Verifies runtime SHA/state/DSN/current head/owners/no competing
  connections. Copies current root backend including finalAU WIP, exact frozen
  AU3d131865… and dedicated AV; no reset/stamp/restore/ownership/privilege change.
  Applies genuine AT→AU→AV and compares all original table/function controls.
  Root reviews source patches; all modes disabled except explicit fixture patch.
  Retains cluster/data/logs. Stops only a cluster actually started by this runner.
- Actual API4cases: review stock-neutral; atomic sale/tenders/debt/full wrapper;
  byte-exact recovery after mode/subscription/expiry changes; complete wrapper
  mismatch; cancellation immutable and legacy/v2 fence; original committed-wins;
  same-total source/catalog changes; native post-flush failure rollback; current
  tenant/register/role checks and no adoption of unrelated native proofs.
- `node artifacts/phase11-split-capture-20261206/idb-browser.mjs chromium|firefox`:
  serves only an ephemeral loopback fixture,2real IndexedDB tabs, competing CAS
  one winner, delayed old ACK cannot delete a newer body, credential result rejected.
  No app authentication or provider network; this is storage-primitive acceptance.

Still required: actual AV/SQL/source/API qualification; independently connected
stock/credit/close/cancel races and authority waits; native0–4 and original tier/
variant/discount/tax/name/lot parity; actual POS/Backoffice/receipt/refund/shift and
logout/old-tab/lost-response journeys; current mode/permissions/lease/offline queue
preservation; exact final production-supported profile/operator/release acceptance.
Incomplete paths remain unavailable. Card/mobile/provider and physical hardware
acceptance remain distinct original gaps. No tests or preview manufacture release.

## Coordinator-requested pre-execution corrections

Dedicated raw-envelope validator rejects unknown original native item keys before
legacy DTO normalization; original legacy SaleItemCreate remains untouched. New
strict regression covers unknown item/tender/native/review-item/wrapper fields.
Review unit validation now occurs inside get_product, after the existing native
service begins sale/tender locking; no product preload can invert tender→product.
Only2new cases are selected by `qualify-pure.py changed` (coordinator execution).

Only the NEW proposed AV canonicalizer now preserves Decimal negative zero as
`-0`, matching original commands.fingerprint; no old fingerprint/SQL guard changes.
`qualify-pure.py negative-zero` selects1new no-DB contract case (coordinator
execution). Prepared actual-DB5th API case compares the real SQL canonicalizer to
original native fingerprint for -0.00/-0E-4/0.00/0.0000, including nested discounts,
without posting a sale. This SQL case remains unexecuted until actual AV applies.

Standalone POS now shows semantic named customer/subtotal/tax/sale total/base/
cash tender value/change value; separate credit allocations say unpaid customer
debt. No raw summary JSON or hidden source IDs in the totals. Original Decimal
strings render verbatim, never Number arithmetic. Native SSR2casesPASS25.912ms,
including values above JS safe integer, escaping, missing evidence and unsafe
numeric input kept unavailable (`summary-tests.log`). All5dedicated POS sources
strict-typecheckPASS (`summary-typecheck.log`) using read-only locked TS6.0.3 seed;
previous4source typecheck log retained. No first-party shell/build/physical/provider
acceptance inferred. No AV or actual API/IDB execution by the child agent.

## Independent review: required outcome-proof nullability

Before any AV execution, review found PostgreSQL CHECK nullable truth values
could permit absent captured result_sha256 or cancelled cancellation_sha256/reason.
Only NEW proposed AV now requires these fields explicitly with IS NOT NULL in
the discriminated outcome CHECK. Its dedicated deferred guard independently
requires nonnull exact digest equality as well. Existing guard functions untouched.

Prepared6th actual API/SQL fixture uses a real native sale (no existing capture PK)
and distinct unposted cancellation identity, then direct INSERT under savepoints:
missing/null/wrong captured digest, forged total with matching new result hash,
missing/null cancellation digest/reason, wrong digest, rehashed wrong reason and
rehashed wrong original wrapper. It asserts the exact new CHECK or deferred-source
failure and unchanged stock/sale/tender/debt/origin counts. This is NOT executed
SQL acceptance; root must apply genuine AV then run it. No static SQL-string test
or duplicate pure implementation was added to misrepresent PostgreSQL3VL proof.

## Actual initial AV/primitive acceptance and NEW races —7December2026

Coordinator executed pinned hardened `qualify-api.py prepare`, `inspect`, `migrate`,
`tests` against reserved55450. It was ALREADY RUNNING at genuineAT with zero other
clients; no startup/restart/stop performed. Genuine AT→AU→AV8a7774… PASS preserves
110original populated tables and103original functions (`AV-result.json`). Initial
6actual API cases plus15subtestsPASS12.14s (`api-tests.log`). No requirement-level
production/provider/full-shell acceptance inferred. OSpostgres/DSN/runtime binding
and current guards remained enforced.

Coordinator actual Chromium/Firefox IndexedDB2-tab CAS primitive checksPASS:
`chromium-idb.json`, `firefox-idb.json`. Firefox needed env-i cache configured BEFORE
module import. Its first wrong-cache launch failed and is retained in tool stdout,
not a fabricated repository log. These checks do not authenticate the POS or post
business transactions. Initial pure5 + targeted strict2 + negative-zero1 passed.

Accepted feature SOURCE97588680… and runtime are FROZEN. New independent fixture
`test_phase11_split_capture_concurrency.py` and `CONCURRENCY-SOURCE.json` are separate
so accepted ownership/source hashes do not get silently rewritten. Prepared6new
cases ONLY: duplicate capture byte agreement; capture versus permanent cancellation;
three-way cancellation/native-v2/legacy same identity; review actually blocked by
the existing stock writer then reads committed source and rejects old reviewed
capture; revoked opaque credential and changed register after actual shift row
wait. Seeds genuinely commit; contenders have separate AsyncSessions/backend PIDs;
row waits must be observed via pg_blocking_pids, not timing. The stock owner uses
existing save_tenders with a scheduling barrier, no substitute financial writer.

ROOT-ONLY unexecuted: `python3 artifacts/phase11-split-capture-20261206/qualify-concurrency.py all`
(or commands/stock/authority). It reuses ONLY the hash-pinned reviewed qualifier's
read-only preamble, verifies actual retainedAV and all accepted guards, copies only
the NEW fixture, selects no old six API cases, runs app-role synthetic env-i with
provider modes disabled, retains genuine seeds, and checks guard functions again.
No migration/start/stop/restore/reset/stamp/source-feature edit. New race results
remain pending until coordinator execution; source parsing is not race acceptance.

## Observed restricted-role review disclosure — prepared correction

Read-only inspection found public items used generic SaleItem ORM column dumping,
including unit_cost/line_cost/cost_snapshot_available for a sales-authorized cashier
without product_costs_view. This is a concrete security defect before real use.
The separately pinned privacy overlay changes ONLY the public return projection:
unchanged SaleItemOut receipt allowlist; the3saved cost fields are added only via
existing can_view_product_cost. No profit field is computed/exposed; profits_view
alone cannot grant product cost visibility. Public summary/native/input/tenders
contain only explicit transaction/customer/pricing/FX fields, not the internal
stock/lot/cost/outstanding source dict. Internal source hash keeps original costs;
redaction never changes original native DTO, wrapper, request fingerprint or replay.

Accepted SOURCE97588680… remains immutable historical evidence. New
`PRIVACY-SOURCE.json` and `privacy-review.patch` bind the one changed source and
new1case fixture. ROOT ONLY `qualify-privacy.py baseline|refresh|tests|inspect`
is prepared, NOT executed by this agent. The baseline optionally diagnoses only
the new restricted-role case against old runtime and requires the specific cost
leak assertion; refresh permits only the helper/public-call AST difference, backs
up the exact old isolated file and preserves source owner/group/mode and private
state; tests runs ONLY new privacy case. It checks actualAV/all guard functions
before/after, no migration/old six rerun/start/stop/restore/reset/ownership change.

Prepared test covers restricted/cost-only/profit-only/both/revoked-cost disclosure;
identical internal hash/native/full input across permissions; hidden price-identical
cost change rejecting old source without stock effects; explicit permanent cancel;
fresh sale and exact response recovery retaining the new original cost internally.
All privacy result/first-party acceptance remains pending coordinator execution.
The NEW6race fixture remains byte-identical6e6ba8e2…; its runtime binding must
explicitly accept this separately qualified privacy overlay before execution,
without rewriting accepted SOURCE or silently bypassing drift checks.

## Current7December→14December qualification handoff (UNEXECUTED receipt/AW)

Approved/frozen receipt/availability contracta60ce854… is unchanged. Dedicated
capture source now adds only NEW cost-free original capture_receipt-v1 snapshots
inside existing native transaction; scoped nonpersisting availability/current
method/license/base/shift/credit policy; additive INSERT-onlyAW,3new helper/guard
functions, no old AV/AH/X/Y/Z replacement or old origin/backfill. Whole result uses
existing512KiB canonical bound as well as nested bound; native v2 remains unchanged.
Original bodies and old native-style replay bytes remain exact; old missing receipt
is unavailable, never reconstructed. Availability never enables production mode.

Static review found shared context preset normalization could erase current custom
role-id policy, including cost restrictions. New OWNED current() refreshes the role
row and existing EmployeeService.effective_permissions; project uses it at both
boundaries; availability recomputes credit after current context. No shared Workflow
or permission grant/credential edits. One extra targeted custom-role deny/cost/
grant/inactive case joins6new receipt cases. Original qualified API/privacy/race/
IDB source/results remain historical; no unchanged old six run is selected.

Root-only `qualify-receipt.py seed → prepare → pre-schema → inspect → migrate → tests`
remains UNEXECUTED by this agent. Seed runs accepted OLD AV source first, saves one
genuine original native-style result/body/opaque credential/PIN-device fixture only
in protected0600 temporary custody, never Git/stdout. New tests use real fresh PIN
login/logout/relogin so elapsed credential expiry is not bypassed or assumed; old
revoked token remains denied, original result unchanged. Fresh isolated source then
copies current root backend and approved owned overlay, metadata tests before AW,
genuine AV→AW migration with all CURRENT row/function controls, then ONLY7new cases.
No database restore/reset/stamp/provisioning/start/stop, role/HBA/ownership/service
change or provider action. Existing running reserved55450 only; conflicting clients
or mismatched scope/version refuse. No old guarded source is rewritten.

14December environment finding (coordinator): old retained PG14.24 process and newly
installed14.25 plpgsql library can disagree. This is NOT source/AW acceptance/failure.
Runner now checks read-only server_version against installed postgres --version,
plus exact Unix socket/runtime options and no reserved workers/clients, failing
closed before tests/migrations. Fixture maintenance/restart is centrally reviewed
and outside this runner; no implicit restart or child DB/server call occurred.
Actual seed/receipt/AW/7new test acceptance is pending coordinator execution after
that environment qualification. Production/Super Admin remain closed.

## Frontend cart defect and root-owned wiring preparation

Pure new regression first FAILED: successful old review was posted after cart
changed, proving old body could acquire newer cart_key. Original code/failedlog
retained. Controller now binds successful review to original cart/input/response
bytes, checks before/inside shared checkout callback and after durable acquire.
4targeted casesPASS26.47ms. Original7affected fixtures now actually perform review
before post andPASS93.41ms; prior source/logs preserved. New synchronous cart nonce/
revision/reset reservation3casesPASS17.55ms; affected bridge7casesPASS27.69ms;
8dedicated sources strict-typecheckPASS. CART-BINDING-SOURCE records overlay, not
rewritten historical SOURCE. Protocol/store/financial guards unchanged by this fix.
Shared App is unedited. Actor-wide pending reader, controller gate injection,
credit-availability control, receipt callback independent of cart clearing and
minimal App legacy/new-checkout interlock remain root-owned proposal/integration;
actual compiled-shell acceptance still required before claiming a working C10UI.

### 14 December: actual receipt/AW qualification and bounded correction

Coordinator reported genuine old AV seed PASS7.09s, new source pre-AW schema availability PASS5.15s, actual AV→AW preserving113 original tables/111 original functions. Actual seven-case receipt batch:3 passed and4 failed14.42s; original `receipt-tests.log` and all source manifests remain retained. These totals do not imply feature acceptance.

Observed failures were the NEW AW disclosure JSON constant missing its closing quote and the NEW fixture using FX0–4 against the unchanged native alphabet-only currency contract. The corrected candidate changes only that literal and fixture codes FXA–FXE; no DTO expansion. `RECEIPT-CORRECTION.json` binds the two-file overlay, historical source manifest and root-only `repair-receipt-disclosure.py`. Original malformed source/fixture retained in `before-AW-disclosure-json.py.txt` / `before-receipt-currency-fixture.py.txt`. Local static check parsed all3 SQL JSON constants and Python AST; first diagnostic had an incorrect expected constant count2, corrected to3, no database execution.

Root-only sequence: `python3 artifacts/phase11-split-capture-20261206/repair-receipt-disclosure.py repair`, then `refresh`, then `tests`. The driver verifies genuine existing AW, exact synthetic runtime/old function source, zero other clients, all row hashes/function owners, changes only the NEW disclosure function, and preserves historical source/control evidence. Only the four failing tests are selected. Prepared, not executed by child. A clean ordered final-AW migration rehearsal and genuine first-party shell acceptance remain separate gates.

Dedicated panel/store integration proposal is separate and unapplied in `integration-proposal/`, bound by `PANEL-PROPOSAL.json`. Virtual overlay strict typecheck passed Node20.20.2/TS6.0.3. Root shared App/legacy checkout wiring, real-browser new readonly actor/register discovery, original receipt UI/print callback and the archived-outcome crash-window entry point remain unaccepted. No source/backend proof or posting mode was changed by the proposal. No production, services, providers, DB execution or child privileged actions occurred.

### 14 December: corrected AW actual results; final fixture-only qualification

Coordinator actually ran the bounded new-function repair:113 tables and113 OTHER functions/owners preserved. Fresh corrected runtime `/tmp/apex-phase11-capture-receipt-correction-source-ydd3kpv1` prepared without changing original candidate bytes. Four selected tests DID execute:3 passed,1 failed,9 subtests passed in13.75s (`receipt-corrected-four.log`). The runner then raised NameError while writing resultJSON because globals namespace rebinding targeted the nested helper namespace; no corresponding resultJSON was produced. Do not reinterpret this bookkeeping failure as tests not running or rerun the three accepted cases.

The remaining failure is solely the fixture reading expired ORM currency attributes after review rollback: all five precision0–4 captures, native/change/disclosure assertions and stock95 passed before that failure. The fixture now awaits `self.db.refresh(currency)` before reading/mutating the current currency row. Prior fixture retained as `before-receipt-currency-refresh-fixture.py.txt`; previous sources/manifests/logs remain unchanged.

Root-only `qualify-receipt-foreign.py prepare` then `tests` creates a third isolated sealed source from the corrected runtime, overlays ONLY the fixture, and selects ONLY `native_foreign_places`. Its explicit `target_test.__globals__.update(...)` sets state/result binding in the actual helper function namespace. No SQL, source feature or migration changes. Bound by `RECEIPT-FOREIGN-SOURCE.json`; prepared/unexecuted by child. Root's unrelated e77313c milestone does not replace the frozen e06 source basis or trigger unchanged receipt/role case repetition. Clean ordered final AW rehearsal and first-party integration remain outstanding.

### 14 December: receipt backend bounded qualification complete; UI remains incomplete

Coordinator's final fixture-only test passed7.46s,6 deselected, with SQL function digest comparison unchanged (`receipt-foreign-only-result.json`, source `/tmp/apex-phase11-capture-receipt-foreign-source-gzv5ckto`). All7 new receipt/availability/custom-role/legacy-proof cases now have bounded passing executions across initial3, corrected3 (+9 subtests,13.75s) and finalforeign1. The corrected-four log is authoritative for that execution; its resultJSON is absent because of the runner bookkeeping NameError. No passed case was rerun merely to repair the result file. This is backend synthetic acceptance, not first-party feature/release/hardware acceptance.

`FINAL-BACKEND-INTEGRATION.patch` is a concrete unapplied diff against current root e77313c shared files, with original shared-file hashes in `FINAL-BACKEND-ROOT-BASE.json`. It adds only the model/router registrations and native new-command fence after original committed replay under its existing mutex. It changes no DTO, old guard or configuration. Root owns review/application. The final import manifest binds source/evidence while keeping all historical source manifests and actual test logs intact. Clean ordered AQ→AW rehearsal remains independently required. Archived original receipt READONLY recovery contract is a separate unimplemented overlay.
