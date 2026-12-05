# Servidor — SRPG Studio RA01 experimental (seventh independent module)

## Reference-only research

Read-only historical evidence: Panda TX353–TX354 catalog (SRPG JSON; runtime/import pending), Camacho TX205 static probes (two synthetic SRPG tests; explicitly no gameplay), TX310–TX313 adapter matrix (JSON/cache-only; real visible acceptance pending), TX328 lifecycle analysis (own process lifetime). No historical source or plugin was imported. New code is original to Servidor.

Official references:
- https://www.srpgstudio.com/english/help/file.html — native project and release files.
- https://www.srpgstudio.com/lecture/localize.html — JSON export and official localization.dat generation in the editor.
- https://srpgstudio.com/english/api/manager.html — MaterialManager.getText and GraphicsManager.getTextWidth.
- https://www.srpgstudio.com/developer/architecture.html — Script/host boundary.

## RA01 implemented route

Independent SRPG menu, read-only candidate detection, explicit loose Script/Plugin/Material and a single identifiable Localization source export, verified worker and OPUS assets, own plugin file, owner receipt, local SQLite memory, exact text cache, optional 25 s preparation and immediate launch. The original executable, data.dts, runtime.rts, game scripts, localization source and saves are not edited. Restoration disables only the owned plugin, preserving the inactive models/cache and memory. An incomplete shutdown retains the lock rather than allowing a racing restoration. Use closed copies.

The ES3-compatible plugin delegates to an existing TextRenderer.drawText method, matches complete source strings only, preserves its other arguments and returns, checks explicit width limits, and falls back to the original on a missing/invalid result. It does not modify stored game values. Cache snapshots are atomic and read at a limited cadence. Text fields are selected from explicitly named JSON fields; paths, scripts, identifiers, control codes and unknown structures are not rewritten. The local OPUS implementation is shared as in the other six motors, but the SRPG installer, state, translation policy, and adapter are new. F10 in the Servidor SRPG screen refreshes diagnostics; an in-game F10 panel is not implemented.

## Honest limits and gates

RA01 is a **cache-based experimental route**, not a universal live runtime hook. A game with packed/encrypted Script/Plugin or no explicit source JSON is detected but installation is blocked. It does not decrypt data.dts or fabricate localization.dat. A real release may not reload Material or invoke the selected TextRenderer hook; that must be proven in actual SRPG Studio. Unseen runtime dialogue, native message analyzers, all choices, custom plugins, image text, fonts and in-game F10 need actual host coverage. A 25-second preparation limit is not a guarantee of complete translation; unfinished work continues while the game remains open. The JSON field allowlist and per-source language detection need real exports. Only game-specific visual acceptance can establish coverage.

Gates: independent Go ownership/restore/negative fixtures; Python candidate, control-code and cold/warm memory tests; JS host API contract; actual frozen OPUS English and Japanese cache production in a synthetic layout; all six existing engine regression and package gates. None is presented as commercial gameplay certification. No changes to historical repositories. No changes to the six existing engines' adapter code or OPUS models. The shared executable assembly adds only SRPG dispatch, worker entry and navigation.

## RA01 Fix1 — Windows paths and mandatory gates

The first delivery failed in SRPG Go detection (`SRPG_EXE_INVALID`) before packaging; the Windows contract step had returned the final Python command status despite earlier Go failures. Lexical equality after path resolution is a likely cause; ordinary Windows path spellings must be accepted without admitting actual redirection. Fix1 validates each ancestor for links and native reparse attributes, confirms file identity, separates path and PE errors, and adds Unicode, native alias, junction, missing/invalid PE and exact corrupted-asset tests. Each test group is a separate required gate. No engine adapter or OPUS model outside SRPG is changed. Actual SRPG gameplay remains unverified.
