# E03 first-party connection and retained delivery followup —2026-12-04

This coherent followup closes the original E03 code gaps left by b05365f:
explicit desktop queue delivery, authenticated local session unlock/configuration,
original-request retention and exact acknowledgement recovery. It does not enable
DESKTOP_PRINT_MODE, install a local service/driver/certificate, or accept an actual
printer/device. Super Admin, provider actions and APK publication are unchanged.

`queue.ts` selects this path only for an immutable job's `system` transport and
`desktop:<64-lowercase-hex>` address. Original formatter bytes are generated once,
then retained under a separate company/actor-type/device/assignment/job namespace
before the first original claim. Claim token, original grant request ID, source
hash and bytes survive lost responses/reload/logout. Login JWTs, local pairing
and short grant tokens are never written to that namespace. It is nonfinancial
sessionStorage; no offline sale, existing print intent, local journal or historic
document is cleared. `printerConfig.ts` refuses a desktop address reaching an
ordinary browser/native dialog; other original transports remain unchanged.

A lost claim is resolved using the SAME token and current readiness; conflicting
claims fail before local contact. A started local attempt is read using NEW
READ-ONLY current status authority and the exact original claim/output hash.
Confirmed original OS submission can acknowledge the original cloud request;
unknown/uncertain/missing evidence never causes a new print or fabricated success.
A lost cloud result retries the same result/token without a local invocation.
Explicit server-authorized retry requires the actual job to be pending with its
server attempt count advanced plus an explicit operator action; it archives the
whole old frame byte-for-byte before preparing another claim from SAME saved bytes.
Automatic delivery does not invoke that retry path. Existing backend retry,
permissions, subscription, revocation and current device guards still apply.

The additive exact source GET `/printing/desktop/jobs/{job_id}` uses the existing
original print service's tenant/branch/actor/permission/source-integrity checks
and fresh identity/session revalidation. It is default-mode gated and no-store.
It has no history-list page cap and no claim/output side effect; a job older than
the 100-row list can be recovered by exact original reference. No migration change.

Connection UI consumes only the bounded public local profile.json matching the
explicit authenticated branch/device/current revision and Origin, and keeps local
pairing in memory. Managers can enumerate/select already locally approved queues;
unknown physical status stays unknown. Daily cashiers unlock a preconfigured
workstation using a permitted ORIGINAL JOB STATUS grant, never enumeration/admin
powers or a retained manager bearer. The protected local pairing remains necessary.
Current permission removal/revocation/assignment changes still deny output.

Owned wrappers:
- BackofficeDesktopConnection uses only Backoffice managed-context generation,
  token/user/company snapshots and current authenticated `/devices/{company}`
  metadata. It never inherits stale POS identity. Existing device-management and
  commercial guards remain; unavailable metadata is a failure, not a default
  revision or bypass. This deliberately does not broaden device-list entitlements.
- PosDesktopConnection is a minimal device setting for an explicit authenticated
  employee/register with heartbeat assignment revision; it has no owner fallback,
  settings taxonomy or catalog administration. Managers may configure; ordinary
  permitted employees may unlock only against their authorized original job.

Shared mount instructions are an actual unified diff in
`desktop-settings-wiring.patch`, generated against lead source after aa4a5b3.
Lead owns/reviews SettingsPage and PrinterPanel mounts, permissions and actual
shell acceptance; these shared files were not edited in this worktree. Root's
printing/context assignment revision fence and managed-session fixes are required
and preserved. Existing leaf URLs/history/menu scopes stay unchanged.

Evidence for CHANGED scope only:

| Command/evidence | Result | Honest limit |
| --- | --- | --- |
| env-i Node22.23.2 `--experimental-strip-types pos-web/tests/desktopDelivery.test.mjs` | 6 passed | Original claim/local/result losses, byte/token retention, context/actor/permission boundaries, quota, conflicting claim and explicit archived retry; API/local fixtures |
| guarded `python3 artifacts/phase11-programme-integrations-20261130/qualify-desktop.py --source-only` | 2 passed,7 deselected,3 existing warnings | Real synthetic sale/queued receipt/source/grant persistence and cashier/revocation isolation; no OS/provider |
| env-i sealed Python unittest `-p test_phase11_desktop_bridge.py -k current_status -v` | 1 passed | Only changed journal status claim-hash/source read test; original local/cloud/AT suites not repeated |
| `compile-desktop.py`, then `refresh-desktop-types.py` | POS and Backoffice TypeScript pass, Node20.20.2/npm10.8.2 | Owned `/tmp/apex-phase11-desktop-build-rylmfo_b/source` with copies of exact matching locked dependencies; shared/symlinked node_modules untouched; no install/production build claimed |
| `PLAYWRIGHT_BROWSERS_PATH=/tmp/apex-phase11-browser-cache-20261129 node .../desktop-component.mjs chromium` and `firefox` | Chromium153.0.8010.12 / Firefox159.0 pass | Actual connection component + actual deliverJob desktop code; all API/OS seams synthetic, every browser URL intercepted; no real installed service/printer/full-shell acceptance |

Component checks include default-disabled failure without local contact,
public-profile rejection, no pairing/grant token in browser storage, current target
change/reset, delayed response after logout, restricted configuration, explicit
queue selection with unknown status, ordinary cashier STATUS-only unlock and
actual original pending job UI→queue→exact acknowledgement retry with one local
OS-boundary fixture call and zero legacy transport/dialog calls. Python original
source/cashier checks use actual application endpoints and persistence, including
synthetic sale/stock, own queued job, no enumeration privilege and current selling
permission removal. These are software scope evidence, not physical output or
real cash/provider transfer evidence. The first new Node fixture had a JavaScript property syntax typo, corrected before source checks; the first browser launch was sandbox-denied and rerun with approved browser permission. These were fixture/tool failures, not acceptance. Source and fixture artifacts are hashed in
`desktop-followup-manifest.json`; base prerequisite manifest remains historical.

Finite remaining E03/E04 acceptance:
1. Lead apply reviewed mount patch and qualify actual POS/Backoffice authenticated
   shells with the guarded API/local protocol and exact frozen release config,
   including both identity audiences, restricted roles, current target refresh,
   same-tab reload and pending request discovery. Cross-tab frames are separate
   sessionStorage namespaces; a different tab without the original body may inspect
   original status, never invent a claim/output. Do not describe source/component
   seams alone as installed first-party acceptance.
2. Explicitly commission protected profile/local TLS/browser-network permissions
   on real supported Windows/Linux workstations. Native Windows ACL/spooler APIs
   remain unexecuted on this Linux session; CUPS/Windows adapter fixtures are not
   actual OS output/status. No security/trust bypass or privileged service install.
3. Printers remain unpurchased. Obtain actual supported models/drivers/transports,
   witnessed physical58/80mm output, status, permission/reconnect, cut/drawer and
   original-byte recovery acceptance. Spool submission does not prove paper.
4. Keep server bridge mode disabled until the above software/operational/hardware
   acceptance and commissioning qualify. No test-mode/APP_ENV switch can substitute
   for those requirements. All vendor accounting/fiscal/provider gaps remain as
   recorded in the original area4 closeout; this followup does not reopen them.
