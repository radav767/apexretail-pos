# Approved ApexPOS system identity

On 29 November 2026 the user approved the supplied ApexPOS image as the **SYSTEM logo**, then transferred `/tmp/ApexPOS-approved-system-logo.jpg` and supplied its SHA256. The transferred file was verified and preserved byte-for-byte as [apexpos-approved-original.jpg](apexpos-approved-original.jpg).

SHA256: `b664e2e915be6c8e9c4f6cf295341a9a0cbf853627e9a820757cfd323a0d88bd`.

The original is a 752×719 progressive JPEG, including its photographic blue background. Approval covers platform branding, not tenant/customer receipt logos. No replacement artwork, background removal, recoloring, tracing or crop is approved or performed. The original remains unchanged; derivatives resize the whole image with containment and padding.

Reproduce with Python/Pillow 13.0.0: `python tools/branding/derive_system_assets.py`. The generator checks the approved digest before writing public copies, bounded web icons/manifests and Android launcher/splash resources. [derived-assets.json](derived-assets.json) records every output digest, dimensions and content rectangle. Maskable/adaptive images keep the complete source inside the documented safe circle.

The shared web component is platform-only and has meaningful alternative text, explicit proportions and a white frame. No tenant media, merchant name, document template, historical output, print payload or receipt-logo setting is changed. No service worker/cache/storage migration is introduced. Web manifests prepare installation metadata; they do not prove installed PWA/offline acceptance.

Android package `cloud.apexpos.pos`, manifest, Capacitor identity, strings, build/signing configuration and existing queues are unchanged. Only source image resources are prepared; no APK is built, published or installed by this increment. Installed launcher/splash/upgrade and physical printer acceptance remain pending.

[Checks and limitations](../../artifacts/phase11-system-branding-20261129/COMMANDS.md) include small-icon contact sheets: the green silhouette survives at 16px but fine strokes and the light facet lose detail. The supplied image is preserved rather than inventing a special small-size redesign. The frame/text green `#07583b` on white has measured contrast above 4.5:1; no blanket contrast claim is made for the photographic artwork itself.
