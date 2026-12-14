# FIN03 original C10 receipt/availability contract —7December2026

Frozen proposed dependency boundary before source changes; coordinator review
required for integration. Distinct first-party capture endpoint only. Native
`/sales/v2/split`, legacy DTO/fingerprint, all original AV/AH/X/Y/Z functions and
historical origins/results/documents/queues remain untouched. No new credentials,
provider action, financial writer or recovery framework. Default disabled/test-only
policy remains; actual production-qualified profile is FIN02, separately gated.

## New captured result: additive immutable original receipt

Only NEW successful capture responses add `capture_receipt` to the existing saved
native-shaped result. Nested contract_version `capture-receipt-v1`,
provider_confirmed false, scope `original captured sale; not current refund budget`.
The existing top-level split-v2 sale/tenders/release_enabled false fields retain
native values. Native v2 endpoint responses stay unchanged. The distinct capture's
whole response_json/SHA remains atomic with one original native sale/tenders/debt/
stock/command proof. No extra settlement or stock owner.

Snapshot comes from existing frozen Sale/SaleItem rows and the existing
split-receipt-v2 snapshot helper while capture still owns its native proof and
transaction locks. Populate from persisted original rows, not submitted cart,
current catalog, current customer tier, current exchange quote, current debt or
later refund budget. Item names/variant/unit/quantity/prices/discount/tax snapshots,
header totals/tax mode/customer/cashier/shop/register/branch/currency/date/footer
and native tender/change/rates/precisions are frozen. Existing tenant company name
and receipt header (where absent from native sale) are captured once as display
metadata in this transaction. No SYSTEM logo becomes a receipt logo. No current
catalog/media/template lookup is used to reconstruct historical outputs later.

Receipt is a bounded explicit public field schema, not generic ORM dumping: no
unit_cost/line_cost/cost availability/profit/internal stock/lot/source-cost payload,
login token, device key or manager/offline authority for any role. Do not expose
mutable refundable quantities as a current budget. Do not compute a new tender,
rounding, revenue or tax allocation. All money and native precision use saved
Decimal strings. Source identity agrees with exact original result sale and all
original item/tender rows; totals and tax sum reconcile to existing persisted
proofs. Explicit size/item/tender bounds apply. Snapshot does not confirm fiscal,
provider, email or physical printer acceptance.

Add genuine **AW after AV**, separately named new constraint/validation function
on INSERT of NEW captured origins. It requires/binds this nested snapshot to saved
sale/items/tenders and rejects missing/null, false source, extra private fields,
wrong amounts/rates/native change, rehashed forgery and partial mutation. It never
replaces old AV/AH/X/Y/Z functions or revalidates/backfills existing origins. AV's
original append-only guard/digests/cancellation fence remain in force. Cancellation
rows do not acquire receipts or financial effects. No downgrade/old restore.

Exact replay/cancel-committed returns original saved full response bytes before
mutable mode/subscription/expiry after current actor/company/branch/register/
revocation checks. An OLD captured prototype result with no capture_receipt stays
byte-exact and is explicitly `original receipt unavailable` in the new UI: no
backfill, fake snapshot, current-cart/name fallback, extra permission or second sale.
The current original-frame archive/recovery stays authoritative.

## Scoped nonpersisting availability

Add a dedicated read-only availability function/route under the capture namespace,
requiring the current opaque POS actor and exact company/branch/device/revision.
Refresh current authority, branch, sales permission and active shift; inspect
existing license/configuration/currency/precision and enabled payment methods.
No trial/bootstrap, row creation, commit, reservation or manager authorization.
Wrong scope/current revoked identity denies normally; mode/license/configuration
restrictions report posting unavailable with a bounded reason. Reads/recovery
must not require an active subscription after original commit.

Response identifies its version, posting_available, release_enabled false,
receipt_contract `capture-receipt-v1`, supported online cash and at most one
base-credit leg, and explicit unsupported card/mobile/offline/recipes/repeated/
saved-conversion/non-two-decimal-base cases. Credit availability must independently
respect configured method and current credit permission/customer policy. No client
flag, cached capability, APP_ENV change or removed test guard enables posting;
actual capture/review always recheck current server-side policy. Future qualified
production support stays FIN02, not implemented by this route.

## First-party integration/recovery invariant

The distinct immutable receipt supplies completion, receipt archive/UI and the
existing print/output pipeline with original names/amounts/tenders/bytes. No generic
history permission is granted to a sales-only actor to make checkout work. Current
auth/register scope fences apply before/after every async display/print operation;
old ACK never clears another cart or a later identity. A missing old receipt is
unavailable, never fabricated from current cart. Physical output remains pending.

An actor/company shared browser checkout lock must wrap BOTH new capture's first
durable acquire/POST and legacy final pending-check→existing checkout operation.
Any retained original capture for that actor/company, including older register
revision, blocks different-UUID checkout until exact authorized recovery or proven
permanent cancellation. Existing offline queues are never migrated/deleted or used
for split capture. No automatic replay/new ID after uncertainty. Original copies
remain across logout/register changes; other actors/tenants are not exposed.

## Targeted acceptance required

New-receipt positive actual endpoint/independent rollback/deferred SQL forgery,
AW upgrade preserving populated old native-style responses and all old guards,
exact new and old response recovery, current revoke/role/register/scope/permission,
no-cost disclosure, original catalog/currency changes, source rounding/precision
and receipt/print payload parity. Then real compiled POS/Backoffice journeys with
sales-only and restricted roles, newer cart/identity during lost responses,
concurrent tabs/legacy entry, older pending register discovery, retained queues,
original saved output/PDF bytes. Software preview/virtual sinks do not prove
physical printers, fiscal/provider execution or production readiness.

### Exact nested wire shape proposed for coordinator freeze

`capture_receipt` has exactly `contract_version`, `provider_confirmed`, `scope`,
`snapshot`. Snapshot is compatible with the existing ReceiptSnapshot formatter:
exact keys `id`, `receipt_number`, `company_id`, `device_id`, `shop_id`, `shop_name`,
`shop_address`, `branch_id`, `branch_name`, `business_name`, `pos_name`, `pos_number`,
`receipt_header`, `receipt_footer`, `created_at`, `shift_id`, `cashier_name`,
`customer_name`, `customer_code`, `subtotal_amount`, `discount_amount`,
`sale_discount_amount`, `tax_name`, `tax_rate`, `tax_amount`, `tax_inclusive`,
`total_amount`, `amount_received`, `change_due`, `payment_method`, `split_accounting`,
`base_currency_code`, `payment_currency_code`, `exchange_rate_id`,
`exchange_rate_snapshot`, `payment_amount_original`, `tendered_amount_original`,
`change_amount_original`, `status`, `items`. Nullable native single-payment fields
stay null for split; status is original completed, not a later refund projection.
No current credit balance or current refundable budget is asserted.

Each item has exactly `product_id`, `variant_id`, `product_name`, `variant_name`,
`name`, `quantity`, `selling_unit`, `unit_price`, `line_total`,
`line_discount_amount`, `tax_rate_snapshot`, `tax_amount`, `tax_exempt_snapshot`,
`price_level_name_snapshot`. Name follows existing original print-job convention
`product_name` plus ` (variant_name)` when present; raw names remain separately
bound to original rows. Amount/rate/quantity strings retain persisted precision;
UUID/date/string/bool/null fields have explicit types/bounds. split_accounting is
exact existing split-receipt-v2; no recomputation/current rate. Maximum100items,
20tenders and512KiB nested snapshot including strings. Exact constraints may
reject unsupported malformed historical proof; never infer or fabricate a source.

Availability route proposed `GET /sales/v2/split/capture/availability/{company_id}`
with exact current `branch_id`, `device_id`, `assignment_revision` query. Version
`split-capture-availability-v1`; response keys `contract_version`, `company_id`,
`branch_id`, `device_id`, `assignment_revision`, `posting_available`,
`release_enabled`, `receipt_contract`, `credit_available`, `reason`,
`financial_precision`. `reason` is null when available, otherwise bounded user-safe
text. No secret config, provider token or test key. Receipt contract is present only
when assembled genuine AW source/schema is qualified; reading availability never
asserts deployment acceptance or enables a production mode.
