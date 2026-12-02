# Unity E1 — alcance y contrato de integración

Unity E1 is a clean implementation of the Unity adapter for the public server. It follows the same local-engine protocol used by the server's other adapters: detect and inspect the game, install a verified adapter, start the local OPUS worker, persist translations in SQLite, show preparation progress, and restore the game safely.

## Non-negotiable compatibility requirement

**Unity E1 must recognize Unity games across the full range of Unity engine versions, not only a short list of recent LTS releases.**

Do not hard-code a whitelist such as Unity 2021.3 / 2022.3 / 6000.0 as the overall detection scope.

Detection must report, whenever the game contains enough evidence:

- Exact Unity editor/player version, including older and current releases.
- Runtime backend: Mono or IL2CPP.
- Executable architecture: x86, x64, or ARM64 where applicable.
- Player layout and data directory.
- Available loader/runtime markers (BepInEx, MelonLoader, IPA, UnityInjector, ReiPatcher, or none).
- Evidence used and confidence; ambiguous or incomplete layouts must be reported as unknown, not guessed.

Detection coverage and certified runtime support are different things. The detector must read and classify all identifiable versions. The installer must select a version/backend-specific integration profile. A profile is marked **supported** only after its loader, worker startup, text capture, UI presentation, restore, and real-game acceptance tests pass. If a particular historical runtime cannot safely load the adapter, E1 must still identify it and explain the exact blocker; it must never claim compatibility merely because detection succeeded.

## Compatibility matrix

The matrix is data-driven and must not reject an otherwise identifiable game solely because its Unity version is outside a hard-coded recent-version list.

| Dimension | Required coverage | Acceptance rule |
|---|---|---|
| Unity version | All identifiable versions, old through current | Exact version reported or explicit unknown with evidence |
| Mono | All detected versions, grouped by runtime/API/architecture | Each integration profile passes its own tests |
| IL2CPP | All detected versions, including historical runtimes | Version/backend reported; support only after compatible interop and loader tests |
| Architecture | x86, x64, ARM64 where the game/runtime supports it | Correct binaries selected; no cross-architecture injection |
| Loader | Existing supported loader, or a separately validated E1 bootstrap | Never overwrite or double-install another loader |
| Text frameworks | uGUI, TextMeshPro, TextMesh, NGUI, IMGUI and other explicitly verified adapters | Capture and presentation demonstrated per framework |

The current XUnity AutoTranslator project is a technical reference for Unity runtime and loader diversity, not a substitute for E1's own tests. Its documented IL2CPP limitations and its dropped pre-2017 IL2CPP support in the 5.3 line must be reflected in compatibility diagnostics rather than hidden.

## Integration protocol

1. Detect the game without executing it.
2. Read Unity version, backend, architecture, player/data layout, and loader evidence.
3. Select a matching, versioned E1 profile; stop safely if the profile is not certified.
4. Install only E1-owned files in a dedicated sidecar. Do not replace game executables, assemblies, save files, or original assets.
5. Start the existing local worker using the server's normal worker protocol and local OPUS models.
6. Use SQLite as persistent translation memory and preparation queue.
7. Present translated text in the game's verified text frameworks; unknown or unprepared text remains original.
8. Verify installation and provide an exact restore operation.

## Preparation contract

- The first 48 eligible catalog entries receive priority 0.
- Remaining eligible entries receive priority 2 and continue in the background.
- The initial preparation gate is limited to 25 seconds.
- The player can choose **Jugar ahora** at any time.
- Completed translations and pending work persist in SQLite across close/reopen.
- Timeout or **Jugar ahora** releases the current launch but does not falsely mark preparation as settled.
- Once all initial jobs are terminal (translated or explicitly rejected), the completion marker is bound to the game identity, catalog plan, and model identity. A settled preparation must not show the initial gate again.
- No inference is started for text absent from the approved preparation catalog. This is prepared-first translation, not unrestricted live translation.

## Text catalog and owner integration

The game owner may provide a catalog for text that cannot be extracted safely from a build. Catalog entries must have stable IDs, context, source language, and original text. The owner manifest binds the game executable, assemblies, Unity version, backend, architecture, and catalog hashes.

The E1 adapter must support verified text frameworks through separate integration profiles. It must not require every game developer to rebuild their game merely to install a player-side adapter. If a game requires an owner-provided catalog or a special framework hook, the diagnostic must say so explicitly; do not silently classify it as universal.

## Tests and release gates

Unity E1 is not complete until all of these gates pass:

1. Version detection corpus: old, intermediate, LTS, and current Unity builds; Mono and IL2CPP; malformed and ambiguous layouts.
2. Backend and architecture selection: Mono/IL2CPP and x86/x64/ARM64 evidence, with mismatch rejection.
3. Loader selection: existing loader detected, absent loader, conflicting loader, already-installed E1, and unknown loader.
4. Install safety: closed game required, sidecar ownership, hashes, no writes to original EXE/assemblies/saves, interrupted install.
5. Restore and reinstall: exact restore, interrupted restore, repeated install, upgrade, foreign-file protection.
6. Worker protocol: startup, parent-process lifetime, authenticated loopback, shutdown, and diagnostics.
7. Real OPUS: actual local model load and inference through the E1 worker, not a stub.
8. SQLite: create, persist, reopen, deduplicate, interrupted transaction, and model/catalog identity changes.
9. Preparation policy: 48 priority entries, background remainder, 25-second limit, **Jugar ahora**, terminal/rejected items, and no unprepared live inference.
10. Resume policy: close during preparation, relaunch, progress recovery, settled marker, and no repeated initial gate.
11. Text presentation: uGUI, TextMeshPro, TextMesh, NGUI, IMGUI and any additional framework only when its profile is explicitly tested; verify rich text, placeholders, fonts, layout, and original fallback.
12. Real-game acceptance: at least one real Mono game and one real IL2CPP game for each claimed supported profile; menus, dialogue, options, notifications, scene changes, save/load, and performance.
13. Build and package: Windows GUI build, embedded worker and OPUS assets, manifest hashes, install/restore smoke test, and reproducible CI receipts.

Synthetic fixtures are useful for unit tests but do not replace a real game acceptance run. CI green alone is not the final certification.

## First release boundary

Unity E1 must not advertise a narrow recent-version-only product. It must detect and classify the full Unity version range and expose a transparent compatibility matrix. The first downloadable release may mark only the profiles that have passed the gates above as supported; all other detected versions must receive an accurate diagnostic and must not be modified.
