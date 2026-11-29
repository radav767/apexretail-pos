# Approved system branding — 29 November 2026

Input: user transferred `/tmp/ApexPOS-approved-system-logo.jpg`, explicitly approved as SYSTEM logo, not customer receipt logo. Verified `sha256sum` exactly `b664e2e915be6c8e9c4f6cf295341a9a0cbf853627e9a820757cfd323a0d88bd`. Unchanged original retained in `branding/system/apexpos-approved-original.jpg`; no source crop, background removal, recoloring, AI replacement or redraw.

## Reproduction

Run from the isolated development checkout:

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-guard-payload-_jbxgmaq/venv/bin/python tools/branding/derive_system_assets.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-guard-payload-_jbxgmaq/venv/bin/python artifacts/phase11-system-branding-20261129/check-assets.py
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 artifacts/phase11-system-branding-20261129/build.py
```

Pillow13.0.0 derives full-image bounded sizes; every output hash and content rectangle is in the checked-in source manifest. Asset verification compares every content rectangle's decoded pixels with a full-original LANCZOS resize, checks actual dimensions, adaptive/maskable/round corner containment, transparent foreground, and original package/manifest/Capacitor/strings/build/signing file hashes against HEAD and the retained before-map. Contact sheet on light/dark/green backgrounds inspected visually: silhouette remains identifiable, fine detail softens at16px. Original blue background and white facet preserved. White/green frame/text measured contrast is in asset-result.json; artwork itself is not claimed to meet text contrast. Android source sizes/splash bounds prepared without any APK build/publication/install.

Build helper checks Node20.20.2/npm10.8.2 and matching lockfiles, copies current source plus owned non-symlink dependency roots into a new disposable copy, uses production `/api` and Backoffice origins and the effective public-keyring digest `fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf`. No npm install, shared dependency mutation or synthetic build keyring. Both builds pass; existing >500kB chunk warnings remain. build-result.json hashes exact built outputs.

## Real first-party browser/API acceptance

`run-shell.py` was inspected before execution. It starts only the unprivileged synthetic API on127.0.0.1:18137 with an explicit empty environment, synthetic database on UNIX port55445 and providers/email/delivery/split/saved-pricing disabled; no production dotenv, application DB or provider workers. Uses real register/login/PIN, products/sale persistence, separate tenants, restricted employee and actual subscription command endpoints, serving the actual isolated compiled POS/BO bundles at intercepted production origins.

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 artifacts/phase11-system-branding-20261129/run-shell.py chromium
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp python3 artifacts/phase11-system-branding-20261129/run-shell.py firefox
```

Final Chromium153.0.8010.12 and Firefox159.0 runs PASS. Retained per-browser result/log files distinguish actual results. Both verify actual login and navigation logo decoding/proportions, manifest/SVG/PNG icons, script-unavailable initial loading, original policy-request retry/cancellation, restricted tenant/role scopes, stale response after disconnect/reconnect and cross-tab revocation with original pending request retained. Original sale/item/stock/user fingerprints remain unchanged. POS opens a new synthetic zero-float shift before the desktop navigation check; no real drawer/shift clearance is inferred. Initial attempts exposed a harness limitation: browser fetch of `/favicon.ico` failed in intercepted Chromium traffic; no product failure was inferred or hidden. Further harness corrections exercised the actual mandatory initial shift screen and initially expanded desktop menu; original failed attempt logs are retained. ICO bytes/embedded sizes are verified locally; browser checks use actual linked SVG and PNG favicon/icon decoding and manifest references. Deliberately blocked JS requests exercise the initial branded loading fallback and are expected failures. A separate interrupted save is intentional for exact recovery.

The test does not commission an installed PWA/offline service worker, Android device/upgrade/signing acceptance, screen reader, public marketing site, customer receipt artwork or physical printer. Super Admin remains closed/deferred. Existing receipt-generation sources, saved document/output bytes, permissions, deep links, session and queue schemas are not edited. No production deployment/data/credential changes or real messages/payments/payouts.

Retained text logs have trailing whitespace/empty end lines normalized for repository hygiene; result and error content is preserved.
