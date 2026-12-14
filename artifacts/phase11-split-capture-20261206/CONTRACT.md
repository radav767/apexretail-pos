# FIN03 / original C10 bounded first-party split capture contract

Proposed frozen implementation boundary,6December2026. Source6adefc7. This closes
missing online cash/base-credit entry/review/recovery code; it does not complete
original required card/mobile/provider, installed-device or production acceptance.
Existing split policy, tender/FX/shift accounting and full release gates govern.
No mode enablement, second financial writer or legacy DTO mutation. A dedicated
AV immutable capture-origin/outcome proof follows genuine AU; it is not a claim
that either migration or the final assembled graph has been qualified.

Supported: one original sale and global client_sale_id;2–20 stable identified legs,
at least one configured cash leg and at most one base-credit leg;1–100 unique
effective product/variant positions; two-place base and configured cash native0–4.
Current authoritative existing ordinary sale unit/pricing/discount/tax/customer
credit logic applies. Foreign cash tender/change remains native with frozen current
rate ID/value/config version. Credit is unpaid debt, not received money. Card,
mobile, offline capture, recipes/bundles, repeated effective positions, saved
quotation pricing/unit-conversion combinations and non-two-place base remain
unavailable. No current unit factor/rate is invented or silently applied to a
saved command. Ordinary base-unit positions only; unsupported custom conversion
cannot be relabelled as supported split-unit acceptance.

## Additive server contracts

New dedicated review schema/files, separate from SplitSaleCreate and legacy v2
fingerprints. Review input holds actual current company/branch/device/revision,
original client_sale_id, currency config version, selected customer/cart/discount
fields and stable cash/credit tender IDs + requested applied/tendered native
Decimal strings. It contains no login/JWT, offline proof, manager authorization
or caller-supplied output/base allocations/rate success. Existing directly
permitted ordinary discounts/overrides may be reviewed; a review never consumes
a single-use manager authorization. A required approval is unavailable until the
existing approved workflow separately qualifies it.

Review will call EXISTING SalesService and unmodified SplitRepository/CurrencyService/
accounting.planning.tenders through a dedicated nonpersisting projection adapter:
- Normal reads/row locks/current identity/subscription/mode/shift checks remain.
- Product/variant/balance objects which SalesService mutates are column snapshots
  in memory. No original tracked stock object is changed. Stock-total sync is
  memory-only. Missing stock/config evidence rejects rather than creating rows.
- A DB facade permits existing SELECTs/refreshes but rejects SQL DML/DDL, flush,
  commit and persisted adds; transient discount AuditEvents are retained in memory
  only. No role/default/settings bootstrap is allowed during review.
- Existing CurrencyService.resolve_snapshot supplies actual native precision,
  acceptance and frozen rates; existing planner allocates exact base cents. The
  resulting full SplitSaleCreate is passed through UNMODIFIED prepare_split again.
- Existing SalesService reconciles item/header tax and customer credit limit.
  Native record/save hooks are intercepted before persistence; no sale/tender,
  receivable, movement, batch allocation or request proof is inserted/reserved.
- Review returns authoritative item/name/unit/tax/discount/credit/stock snapshots,
  rates/precision/cash change, canonical FULL legacy v2 post body, source SHA256
  and bounded server expiry. Fresh identity is checked again after waits. Locks
  are released by rollback; review is NOT a reservation or payment authority.

A new strict capture envelope wraps that unchanged original v2 body plus exact
original review input/source hash/expiry. Capture first follows original global
sale-command/tender lock order through SplitRepository.begin_command. Exact
committed native recovery returns original response BEFORE mutable price/mode/
expiry checks, AFTER current identity/role/register/revocation enforcement.
For a new command, recompute the SAME nonpersisting review while locks remain
held, reject changed full source/line/credit/rate/stock evidence (including
same-grand-total catalogue changes), then invoke ONLY the existing SalesService(SplitRepository).create_sale writer
inside this same transaction. Calling the existing split.create outer commit
would break atomic origin/result ownership, so its boundary is not reused.
No second stock/payment writer or alternative financial calculator. Original
full v2 body/fingerprint/proof and historical release_enabled:false response remain
unchanged; the new review envelope is not a new entitlement/provider receipt.

A dedicated immutable capture-origin/outcome row is keyed by original global
client_sale_id, with canonical FULL envelope JSON/hash, unchanged native v2
JSON/fingerprint, company/branch/actor/register/revision, and outcome captured or
cancelled. Captured proof, native sale/tenders/command receipt and stock commit
atomically; cancelled proof is stock-neutral and stores exact cancellation hash
and reason. Both use the SAME native sale-ID mutex. Complete wrapper equality is
required on every wrapper retry; unrelated legacy proofs are never retroactively
adopted. Valid committed native recovery wins before mutable expiry/mode checks,
with current identity/role/register/revocation still enforced.

Root integrates one narrow native new-command adoption check AFTER valid committed
replay. Cancelled identities cannot be posted through legacy or direct v2 routes;
only server-internal verified capture context may adopt a new captured identity.
No caller flag grants that context. SQL deferred guards bind captured origin to
native fingerprint/scope and reject native sale/command inserts against cancelled
origin. This DOES NOT reuse WorkflowCancellation, mutate legacy request bodies,
weaken native replay proofs, or cancel a committed sale. Cancellation retries bind
the exact full original wrapper and exact first reason. Unknown outcomes stay
retained; timeout alone cannot authorize erasure or replacement.

## First-party state

Dedicated POS component and IndexedDB namespace (no shared offline sale queue):
cart/customer context remains owned by checkout. Edits invalidate only an unposted
review; delayed responses publish only if original cart/customer/current actor/
branch/device/revision/lease context still matches. No JavaScript floating-point
money conversion or client credit-limit decision. Server review shows each leg,
actual rate/precision/base allocation/change and debt separately, then explicit
confirmation posts one sale. Modes remain disabled/test-only; UI cannot enable
APP_ENV or remove gates. Unavailable modes still allow current-authorized exact
committed recovery.

Before first POST, durably compare-and-set the complete original capture envelope
under company/actor-type/id/branch/device/revision. Competing tabs cannot replace
an unresolved command with another ID/body. No login bearer, private key, pairing
secret or offline sale goes in this namespace. Same frame is reused for lost
responses, logout/relogin and current authorized recovery. Changing identity never
deletes or rebinds it. Unknown/mismatched ACK retains the frame and cart. Only
validated original ACK/archive or server-confirmed permanent cancellation permits
a fresh command. No automatic retry/review refresh/new UUID/claim after uncertainty.
Cart clears only via parent callback when the currently displayed cart still
matches the original; a newer cart is never cleared by an old response.

## Acceptance, not test totals

Pure fixtures: decimal/precision boundaries, immutable IDs/envelope, stale responses,
cart/customer/identity/revision/offline fences, IDB atomic competing-tab ownership,
exact loss/recovery and ACK validation. Authoritative API/service acceptance (root
executes): unchanged legacy fingerprints, no review business writes, exact pricing/
tier/variant/discount/inclusive-exclusive-exempt tax agreement; native0–4 rates,
change/residuals/credit limits, rollback, current mode/subscription/revocation,
changed source including same-total swaps, and independent double-submit/credit/
stock/shift-close/cancel races. Actual POS/Backoffice/receipt/refund/shift journeys
must use one persisted sale with multiple legs; separate sales do not count.
Mocks/plans/source tests are not posted/provider/hardware/production acceptance.
