# Ordinary application batch checks — 22 December 2026

Baseline confirmed before edits: `/tmp/apexpos-phase11`, `phase11/baseline-reconciliation`, `fcb604694001296b58e27dd59eb1a7b3872a7f4f`.

Only ordinary frontend components were changed. Frontend src/public/build configuration and already installed dependencies were copied to `/tmp/phase11-ordinary-ui-19ov5u9a`; no complete checkout was copied. Original checkouts, divergent worktrees and both pre-existing untracked Phase11 artifact directories were preserved. No backend, database, live queues or provider were used. No restricted admission/security qualification was retried, reproduced or repackaged.

Reproduce using the existing installed dependencies:

1. Run `python3 artifacts/phase11-ordinary-application-20261222/prepare-fixture.py` from the repository. The returned directory contains isolated frontend inputs and dependency copies.
2. In its `backoffice` directory run `node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5197 --strictPort`.
3. From the repository run `node artifacts/phase11-ordinary-application-20261222/browser-checks.mjs`. The fixture API adapter forbids HTTP mutations; browser routing blocks external hosts and compose is intercepted. No real share/message is performed.
4. In each isolated frontend run `node node_modules/typescript/bin/tsc -b`. In isolated Backoffice run `node node_modules/vite/bin/vite.js build`.

Executed checks:

- Both frontend TypeScript checks: exit 0.
- Backoffice bundle: exit 0. Initial and final-source bundle checks passed; final asset `index-B1S6Mi24.js`, 253 modules. Existing chunk-size warning, no deployment.
- Initial browser run: Chromium catalogue cases passed; the settings case stopped on an incomplete synthetic subscription response. This was a fixture defect, corrected by supplying its billing/current projection. Failure retained in `attempt-1-fixture-subscription-failure.json`.
- Corrected browser run with `PHASE11_UI_SKIP_CATALOGUE=1`: exit 0, six remaining Chromium cases and all eight Firefox cases passed. The two unchanged passed Chromium catalogue cases were skipped. Exact pass labels are retained in `corrected-browser-run.log`.
- Final workflow-only run: exit 0, both browsers passed after the final navigation cleanup. `browser-results.json` retains those timings. Future runs use timestamped result filenames.
- POS full production bundle was not qualified. An attempted command in the limited copy stopped because the normal build script was omitted; the source checkout's required public build keyring file is absent as well. No fake key/configuration or prerequisite bypass was supplied. POS source typechecking passed; a full POS bundle still needs its established build inputs.

The local fixture server and browsers required sandbox permission to bind/launch. Git staging/commits required permission because linked-worktree metadata resides in the root checkout's read-only `.git/worktrees` directory. Those operations changed only this branch's Git metadata and explicitly staged files.

Original acceptance statuses remain unchanged. Unresolved admission/security release impact remains recorded in the programme backlog; no advancement is claimed here. The exact integrated full-scope candidate remains unqualified, no deployment was made and Super Admin stays closed. The existing single consolidated external-input table in `docs/PHASE11-PROGRAMME-BACKLOG.md` remains authoritative.
