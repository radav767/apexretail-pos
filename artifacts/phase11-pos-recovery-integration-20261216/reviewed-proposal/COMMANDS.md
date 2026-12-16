# C10 recovery-only App proposal — 2026-12-16

Supersedes only the proposed App integration, preserving the original 20261214 proposal unchanged. Root App remains untouched. New split POST is explicitly disabled.

The previous unconditional `splitCheckoutGate.legacy` wrapper introduced a new IndexedDB/WebLocks/online policy dependency into ordinary legacy sales without a qualified authoritative legacy admission protocol. This revision removes that wrapper, preserves existing legacy server/offline queue admission and keeps synchronous original cart/identity validation, deferred ACK reset guards and frozen receipt recovery/archive. No pending requests are cleared or rewritten.

The legacy unknown-outcome versus new split UUID admission/cancellation problem remains a finite code blocker. Side-by-side recovery does not solve it; metadata, 404 lookup or client feature flags do not establish terminal outcome. This proposal does not enable any new posting path or establish first-party acceptance.

Pure checks: `node artifacts/phase11-pos-capture-readonly-proposal-20261216/proposal-behavior.test.mjs`; `node artifacts/phase11-pos-capture-readonly-proposal-20261216/typecheck.mjs`. No build, browser, database, server, privilege or provider execution.
