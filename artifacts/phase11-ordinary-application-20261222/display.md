# D09/D11: read-only customer display accessibility

22 December 2026; starting HEAD fcb6046. The actual POS shell already calls the implemented display hook, so no replacement display or transaction adapter was added.

The receiving view now preserves its rendered cart for unchanged heartbeats, exposes one atomic accessible item-count/total status, names quantity and line-amount values, and resets view sequencing on a display-token change. Existing heartbeat freshness and clear behavior remain. No cart amounts, queue bodies or financial posting behavior change.

Actual Chromium and Firefox component checks passed initial waiting/cart/changed-total/clear states, named quantity access, zero DOM mutations for an unchanged heartbeat and 320px reflow with a long item name. POS TypeScript checking passed. These are synthetic component checks; assembled installed POS, actual customer display hardware and native AT acceptance remain. D09/D11 remain U.
