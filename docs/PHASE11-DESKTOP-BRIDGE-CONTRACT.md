# E03 secured desktop bridge contract —1December2026

This is the original requested Windows/Linux silent local-printer bridge, not browser OS-dialog substitution or hardware acceptance. Existing Android package/signer, USB/Bluetooth/LAN/kitchen/drawer transports, immutable job payloads and financial/offline queues remain unchanged. The user reports successful receipt printing with Android POS on an Android phone using a58mm Bluetooth printer; model and tested app version remain unknown. That bounded report does not qualify the desktop bridge or all transports. No actual spooler/printer/provider invocation is authorized in development tests.

Cloud access credentials remain exclusively between first-party POS/Backoffice and the existing HTTPS API. The loopback service never receives a reusable cloud bearer. A current authenticated client obtains a short-lived opaque one-attempt grant, bound to original actor/session/version/expiry, tenant/branch/target device/assignment, paired local installation, exact original job/claim/payload hash, output-byte hash/length, selected local queue and origin. The grant is not a new login, provider confirmation or financial authority. Original grant issue recovery preserves the same body/identity; no plaintext secret is persisted or logged. Its deterministic secret derives under a distinct purpose from the existing server secret without rotating any credential. Default-disabled cloud grant mode requires explicit protected configuration and full qualification.

The local bridge uses protected per-user configuration/state, a private origin/device-bound pairing secret and HTTPS bound only to127.0.0.1. A trusted local certificate and browser local-network permission must be commissioned through the workstation's approved process; never disable browser TLS/origin protections or silently install trust. Exact Host/Origin/pairing/scope checks precede decoding or cloud contact. Cloud redemption rechecks current original identity/session/permissions/device/assignment and immutable print job/claim, even for exact grant recovery. Expired, wrong-pair, changed-body or reused-for-another-attempt grants cannot authorize output.

One local durable attempt identity owns original output bytes/hash and claim. A second current cloud check occurs immediately before OS invocation after durable reservation. No offline authorization, automatic uncertain retry, new claim, source re-render or queue clearing occurs. Once submission starts, crash/timeout/ambiguous OS response is uncertain; restart never automatically resubmits it. Successful OS queue submission means submitted only, not paper printed, hardware readiness, fiscal confirmation or exactly-once physical output. Reconciliation must use actual OS/printer evidence under the existing explicit authorized retry policy. A revocation after the final server authorization/OS handoff cannot retroactively cancel paper; no instantaneous remote-revocation guarantee is invented.

The original station uses system transport with a dedicated desktop:<queue-id> address; old job printer metadata remains frozen and cannot silently redirect to a newly selected queue. Queues are locally approved and enumerated through actual Windows spooler/CUPS adapters. Unknown OS/device status remains unknown. Raw58/80mm ESC/POS bytes reuse the qualified first-party formatter; the bound output hash prevents changed retry bytes but does not cryptographically attest a client formatter or prove hardware output. Other formats/unsupported printers fail explicitly. No arbitrary remote URL, file path, shell command, cloud private key or current-rate financial calculation is accepted.

Reserved additive p11at_print_bridge_grants follows genuine p11as_document_mail. No fake predecessor or out-of-order apply. Cloud schema, issue/redeem adapter, local durable journal, origin/device/revocation/duplicate/crash/concurrency tests and reviewed install steps must qualify before software readiness; actual Windows/Linux/browser/printer/status/reconnect/permissions/output witnesses remain separate external acceptance. Real messages/provider/payment/fiscal actions and APK publication remain excluded. POS stays minimal; configuration belongs in Backoffice/minimal device settings.

The existing historical-read/committed-replay subscription policy applies to an
already committed immutable print source: subscription expiry alone must not
remove receipt access or exact recovery. These grants never create a sale,
refund, debt/stock/payment movement or bypass any new-business-command guard.
Identity/session expiry, revocation, role/permission, branch/register/assignment,
original job/claim/source and local pairing remain current checks, including
post-lock checks. This is existing output permission, not an entitlement grant.

Software status is deliberately scoped: local durable attempts report reserved,
not_submitted, submitting, submitted or uncertain from actual owned protocol
boundaries and retained OS submission references. Queue enumeration and unknown
physical status do not prove hardware readiness. Current status authority can
recover exact persisted bytes/hash without OS invocation; it cannot re-render,
reopen a terminal attempt or move it to another register/queue. No new claim may
change saved bytes/source/queue/assignment. Reassigned original profiles fail
closed and preserve their journal for reviewed recovery; automatic cross-device
journal rebinding is not implemented.
