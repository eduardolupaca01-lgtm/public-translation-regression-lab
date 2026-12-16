# Visual Novel Maker adapter — discovery and integration plan

Status: **Stage 1 — source-profile detection only.** No game files are installed or changed by this stage.

## Evidence from the supplied Windows game

The six-volume archive was inspected read-only. The selected game's root contains:

- `index.html`, which loads `data/ENGINE.js`, `data/lib/boot.js`, and `data/SCRIPTS.js`.
- `data/ENGINE.js`, which exposes `window.Renderer` and `window.Renderer_Canvas`.
- `data/SCRIPTS.js`, generated from CoffeeScript 1.12.7, with the `com.degica.vnm.default` domain.
- `Component_MessageTextRenderer`, `Component_MessageBehavior.prototype.showMessage`, `Component_CommandInterpreter.commandShowChoice`, and `commandShowChoices`.
- `data/lib/live2d.min.js`, `nw.dll`, and `node.dll`.

This is a **Degica Visual Novel Maker** runtime hosted by **NW.js**. It is not RPG Maker MV/MZ and it is not SIGLUS. NW.js is the desktop host, not the actual game engine identity.

## Candidate runtime integration points (not yet hooked)

The game script evidence identifies separate paths for:

1. Dialogue: `Component_MessageBehavior.prototype.showMessage`, which adds message text to the message object.
2. Choices: `Component_CommandInterpreter.prototype.commandShowChoice`, which stages each choice's `text`, action, enabled state, default state, and index before `commandShowChoices` presents them.
3. Text rendering: `Component_MessageTextRenderer` / `Component_TextRenderer`, which render formatted text and VNM text codes.

The future adapter must translate only the text payloads. It must preserve VNM formatting codes, placeholders, variables, speaker identity, choice order, enabled/default state, action objects, and command pointers. The exact asynchronous replacement point is still under investigation; do not patch a renderer or replay a message until a runtime fixture proves that it does not duplicate text or advance an event twice.

## Integration design

- Keep a dedicated Visual Novel Maker profile and sidecar/runtime namespace; do not route it through SIGLUS hooks.
- Reuse the Eduardo server's existing local OPUS worker, quality gate, SQLite memory, request queue, packaging manifest, and installer/restore conventions.
- Use a VNM-specific JavaScript bridge loaded by a verified sidecar entry point. The bridge should call only the existing local translation service; no cloud provider or second translator is introduced.
- Keep original game files intact by default. If an overlay/sidecar is used, install it transactionally with a receipt, hashes, rollback, and explicit ownership checks.
- F10/status should be VNM-oriented: game profile, bridge state, dialogue requests, choice requests, translated/displayed counts, pending requests, and bounded errors. Avoid exposing internal hook addresses or verbose engine internals to players.

## Reference study — TenshiXGame

The Panda repository `tenshixgame-tx` is a CI validation mirror; its README points to the Camacho source repository. The Camacho TenshiXGame PR #7 documents a general extract → translate → reinsert transaction, placeholder validation, SQLite staging, acceptance checks, and rollback concepts. Those materials were consulted as **design guidance only**. No TenshiXGame source, code, tests, package, or branch was copied, merged, updated, or used as an implementation base.

The Camacho material also explicitly separates synthetic tests from actual game/runtime acceptance. This project will keep the same distinction: detector tests are not proof that VNM dialogue or choices translate in the running game.

## Stage gates

- Stage 1: strict read-only VNM detector and menu entry. **Implemented in this branch.**
- Stage 2: extract representative dialogue/choice records from the supplied game's script/resource data; document formatting and placeholder grammar.
- Stage 3: build a test-only bridge harness that exercises dialogue and choice interception, including asynchronous replies and duplicate-call prevention.
- Stage 4: implement the sidecar bridge and transactional install/restore, preserving game actions and saves.
- Stage 5: package the adapter and run Windows x64 acceptance in the actual game. Require both dialogue and choices to translate visibly before calling the engine supported.

No installer action is enabled until the runtime bridge and rollback stages pass.


## Additional confirmed choice flow

The supplied `SCRIPTS.js` shows the following VNM choice lifecycle:

- `Component_CommandInterpreter.commandShowChoice` appends a record to `SceneManager.scene.choices`.
- Each record carries `text`, `action`, `index`, `isSelected`, `isDefault`, `isEnabled`, and optional `dstRect`.
- `Component_CommandInterpreter.commandShowChoices` hands the prepared choices to `scene.behavior.showChoices`.
- `Component_GameSceneBehavior.showChoices` selects either `ui.ChoiceBox` or `ui.FreeChoiceBox`, then binds the original `selectionAccept` callback.

This confirms that translation must change only each choice's display text. The adapter must not reconstruct the choice object, reorder its array, change `action`, change the enabled/default flags, or replace the `selectionAccept` callback.

The dialogue path is similarly confirmed: `Component_MessageBehavior.showMessage` normalizes the incoming text through `lcsm`, appends it to the message state, stores the original message record, and calls `Component_TextRenderer.drawFormattedText`. The renderer supports VNM formatting codes and placeholders. A future bridge must account for this path and avoid inserting a translation twice into the accumulated `this.message` state.


## Source-level verification against the uploaded `SCRIPTS.js` (15 Dec 2026)

The uploaded game files were reopened directly. `package.json` identifies the app as "Goth Stepmom - Party Time!" with `main: index.html` and Chromium arguments. `index.html` loads the exact VNM runtime files `data/ENGINE.js`, `data/lib/boot.js`, and `data/SCRIPTS.js`.

The source begins by declaring `window.vn = {}`, and the message class is assigned to that namespace. The correct runtime path is therefore:
- `window.vn.Component_MessageBehavior.prototype.showMessage`
- `window.vn.Component_GameSceneBehavior.prototype.showChoices`

The choice list is read from `SceneManager.scene.choices` (also exposed through `GameTemp.accessors("choices")`). This replaces the earlier speculative instance-property lookup; the bridge and Node fixture now use the verified scene-level choice array.

`showMessage` appends `lcsm(params.message)` to the accumulated message state before adding the record. Translation must be applied to the incoming display payload exactly once; it must not replay `showMessage` or mutate an existing accumulated message. Choice records must be mutated only at `text`, preserving `action`, `index`, `isSelected`, `isDefault`, `isEnabled`, and `dstRect`.

### Blocking integration issue before packaging

The current bridge prototype uses synchronous XHR to preserve the synchronous VNM call path. This can block the NW.js render thread during OPUS inference and is **not acceptable as the production runtime**. The production bridge must use a bounded asynchronous request/response queue, preserve message/choice call ordering, and define safe timeout/fallback behavior without blocking the render thread. Node tests must cover queue ordering, duplicate suppression, timeout, cancellation on scene transition, and action preservation.

Accordingly, the prototype is not bundled or enabled by the installer. A production EXE build must wait for the asynchronous bridge, worker launch mode, transactional install/restore, packaging tests, and a real Windows game acceptance run.


## Next gate — asynchronous UI-safe bridge (in progress)

The next implementation gate is to replace the synchronous XHR prototype with an asynchronous request queue. The engine's `showMessage` and `showChoices` methods are synchronous and return values used by the command flow; waiting synchronously for OPUS would block the NW.js render thread. Therefore the current bridge must remain a test prototype and must not be bundled or enabled for users.

The queue design must be validated against the actual VNM call lifecycle before implementation:
- preserve message order and avoid appending the same message twice;
- defer or stage the UI presentation without blocking the renderer or advancing the command interpreter incorrectly;
- hold choice presentation until translated labels are ready, while preserving the exact callback and choice objects;
- enforce a finite timeout and fail open to the original Japanese/English text;
- discard stale results after scene changes and suppress duplicate requests;
- avoid altering save data, script resources, or the original game package.

The next test suite will exercise out-of-order worker replies, queue backpressure, scene-transition cancellation, timeout/fail-open, repeated render calls, and choice-action identity. Only after those pass will the worker gain a dedicated VNM mode and a transactional sidecar installer/restore path.

Workflow #24 (`49443876687`) passed its current scope: static profile detector, Node bridge prototype tests, and Windows GUI host build. This is not evidence of a packaged runtime or in-game translation.


## Stage 3 — choice queue ordering and duplicate suppression

Added a serialized promise queue for VNM choice translations. Only one choice batch is translated at a time; duplicate calls for the same live choice-array are suppressed while the first request is pending. Replies are accepted only if the scene and choice-array identities still match, and each label is updated only if its original text has not changed. This prevents stale/out-of-order replies from rewriting a later scene or script-updated choice.

Regression coverage now includes repeated `showChoices` calls against the same pending array. The existing async request timeout and fail-open path remain in force.

Dialogue remains intentionally pass-through at this stage. The verified VNM `showMessage` method appends to message history and immediately calls `addMessage`, which drives the animated `Component_MessageTextRenderer`. A safe dialogue translator must coordinate with the renderer's `start/drawNext/continue` lifecycle and must not block the render thread or replay a message. Do not label dialogue translation complete until that renderer lifecycle is implemented and tested.

The targeted CI gate is being rerun for the new queue/duplicate-suppression regression. No packaged worker, VNM installer, or release EXE is produced in this stage.


## Stage 4 — transactional installation primitives (not yet an enabled installer)

Added pure loader transformation and filesystem safety primitives:
- Injects exactly one VNM bridge script tag immediately before the unique closing `</body>`, only if the loader contains the expected VNM engine/script references.
- Rejects ambiguous loaders and already-injected loaders.
- Resolves paths under the selected game root while rejecting traversal and symlink components.
- Uses exclusive file creation to prevent overwriting existing game-owned files.
- Includes SHA-256 helper and tests for preservation, duplicate injection, traversal, symlinks, and overwrite prevention.

The current change is deliberately **not an installer yet**. No game file is written by these functions unless a future installer explicitly calls them. The complete transaction still needs an authenticated package asset reader, exclusive game lock, exact original loader backup, receipt with original/installed hashes, atomic replacement, idempotent status, rollback validation, and UI wiring. The NW.js bridge currently expects `data/IATraductora/bridge.json`; the worker launcher must publish the authenticated session descriptor there before the bridge can translate. Do not enable an Install button or publish a beta until those pieces and real worker/rollback tests pass.


## Stage 5 — dedicated OPUS worker mode

Added a distinct `--visual-novel-root` worker entry:
- Validates the selected VNM game root and its NW.js/VNM marker files.
- Requires the isolated model/runtime directory at `IA Traductora/.local/VisualNovel/engine`.
- Uses the existing NeuralOPUS inference engine, quality gate, authenticated localhost HTTP server, tokenized bridge descriptor, and shared batch endpoint.
- Uses an isolated SQLite namespace `VisualNovel`, separate from RPG and SIGLUS.
- Publishes `data/IATraductora/bridge.json` using the existing authenticated session publisher; the sidecar bridge can then authenticate against the local worker.
- Requires a parent PID and Windows runtime so the worker is tied to the game session and shuts down with it.

CI now checks Python syntax for the actual packaged worker source. This is a worker-mode implementation, not yet wired to the Visual Novel UI installer or process launcher. The installer currently creates a placeholder bridge descriptor which the worker replaces only when launched. The remaining UI wiring must copy verified OPUS model assets to the isolated engine directory, start the worker with the correct root and parent PID, monitor its startup diagnostic, and terminate/restore safely. Until then, the new worker mode must not be exposed as a working install button.
