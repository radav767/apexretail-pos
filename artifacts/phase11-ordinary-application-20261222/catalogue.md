# D01/D03: existing management selector adoption

22 December 2026; starting HEAD fcb6046. Existing variant/price-level selector and management read contract were already integrated; no branch tips were merged. Units and barcode-label workspaces now reuse the same bounded branch/state/search/page selector with explicit clearing. Existing unit editing and the all-loaded-products label preview remain. Recipes/components remain outside this implemented subset.

Actual Chromium and Firefox synthetic component journeys passed page-two selection, exact SKU/barcode search, keyboard selection, existing unit-conversion edit navigation, inactive selection, retained selected ID outside a changed filter, single-label preview and explicit clear. No HTTP mutation or physical printing was performed. The adapter supplies 70 catalogue rows; this is neither realistic-scale nor installed-scanner/AT acceptance. See fixture.tsx and browser-checks.mjs in this directory.

Closed: the legacy-dropdown adoption gap for these two ordinary forms. Original D01/D03 remain U pending remaining required-form/business semantics and full operational acceptance.
