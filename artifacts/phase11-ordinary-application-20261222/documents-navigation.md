# D04/D05/I01–I04/L01: original document and navigation UI

22 December 2026; starting HEAD fcb6046. The existing settings taxonomy, share/mail components, purpose API and workflow retention were already integrated. No divergent branch tip or complete checkout was imported.

Closed bounded ordinary UI gaps:

- Units and barcode forms use the existing management selector (E61).
- Workflow selection records an opaque `workflow_record` ID in the existing URL, preserving unrelated keys. Reload/back/forward performs existing record/history GETs. Tab changes clear the read view; retained command storage and resend/review actions keep their original behavior. Pending request method/path/ID are visible without exposing its body.
- Existing `document_output` history has a branch-filtered picker and older-page control. Existing original-PDF share/mail components receive the selected original again after reload.
- Customer invoice uses the existing original sale field; credit note uses an explicitly labelled separate committed-refund ID. Both use the unchanged purpose API.
- Native email-input validity prevents malformed recipient drafts from reaching the existing retained-command path. Existing per-job event history is visible, including attempts/state/reason. Unknown outcomes retain the existing no-linked-resend behavior.
- Existing WhatsApp original-PDF preparation/permission/manual compose path is exercised; no replacement provider adapter or actual message is introduced.

Actual Chromium and Firefox synthetic frontend checks passed the ten settings sections and existing unit link/bookmark, selected-output reload/back, original retained body equality with GET-only navigation, distinct sale/refund callback bodies, invalid/valid recipient controls, original-output enqueue callback, event-history read and unknown-outcome UI, and verified-original preparation/manual compose intent. The final history cleanup was checked only against the changed workflow case in both browsers. Backoffice tsc/build passed; existing large-chunk warning retained. See validation.json for the fixture correction, build limitations and evidence limits.

These checks invoke the actual frontend components with a synthetic adapter and callback recorder; they do not test real backend commands, document rendering, messages, revocation races, provider outcomes, output hardware or the full integrated application. Original requirements remain U; the remaining source/operational/native/provider acceptance is recorded in both authoritative inventory representations.
