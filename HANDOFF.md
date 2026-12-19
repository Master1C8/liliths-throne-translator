## Offline panel regressions, 2026-12-19

Local source after Lilith’s Throne 0.3.6 (f01b9be), targeting Windows. The shared panel follows CoC2 at 7795dff. The existing locale catalog and game adapter are unchanged. Diagnostic JS bundle SHA-256 `658766bd87047b3173759c25a4ccdfabb3a54446c4bdff710cce38956cd14e5a`.

The CoC2 repository's `tests/panel-interactions.cjs` accepts this game's generated JS bundle as an argument. Run it with Node, Playwright and an isolated Chromium executable in `VNREVIVAL_CHROME`. A fresh page intercepts helper requests. No provider credentials or live responses are required.

- PASS — Hold model discovery, change selection and release the reply. The displayed, persisted and requested models agree. Other settings remain enabled. Changing endpoint or provider discards stale responses.
- PASS — Invalid custom addresses with credentials, query strings, fragments, remote HTTP and traversal leave the prior valid address in storage. The editor shortcut is ignored and the same shortcut outside it sends the selected model.
- PASS — In a second isolated run, switched through all presets, submitted a masked dummy key once, checked local storage, reopened saved Unicode prompt and glossary settings, and restored an out-of-bounds legacy position. A legacy address containing a query was cleared on reload.
- PASS — Help dispatch remains available during refresh. Dragging the expanded panel and resizing from 1280×720 to 680×460 and 640×480 keeps the panel reachable. Collapse and reopen work.

All 13 Python tests passed with src and vendor/coc2/src on PYTHONPATH. The JavaFX drawer keeps its own prompt proxy. Native drawer input, links and layout are unverified.

No public archive was created or replaced. Full native launcher and gameplay verification on each target, live providers, real vaults, visual inspection and final external navigation remain open.
