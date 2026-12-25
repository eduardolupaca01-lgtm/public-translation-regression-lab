# Servidor 20 — Unity R17 integrado

Base source: WOLF V35.1 commit 0d09de8709de18fef3ddf78ebeda4694c00612bd.
Base delivery: successful run 51681808833, artifact Servidor-20-WOLF-V35.1-x64.
The workflow checks the exact encrypted archive hash before opening it with
the established distribution secret. It does not use V95 or a 17-engine
package. All existing payload members, local model weights, licenses, and
three quality workers retain their per-member SHA-256. The same current
integrated source (including WOLF V35.1, Bakin and JavaScript) builds the
20-button host and its embedded native launcher/worker.

The new 11th Unity profile, ra08-il2cpp-x64-r17, uses the genuine 1.5.3
runtime compiled from the pinned upstream source with the tested Fix12 guard
for Unity 2023.2. Other supported IL2CPP versions keep upstream enum-hook
behavior, and all previous ten Unity profiles, including Mono R16, remain
available with their original archive hashes. The purple F10 HUD is in the
new IL2CPP adapter. The original IL2CPP profile still matches old
installations for restore; new installs prefer R17. In upgrades, only
verified owned links are restored; old stage, loader and generated IL2CPP
directories are backed up, not deleted. Foreign files outside known loader
generated paths block the upgrade before changes. Existing SQLite memory
migration remains in place. Other engine source is unchanged.

This is an experimental adapter, not a game-specific runtime certificate.
The original WOLF V35.1 artifact is available until 2027-01-14; a future
integration must pin a verified newer 20-engine artifact, not fall back to
a stale build. The current workflow preserves encrypted delivery and
runs existing source, WOLF neutral, other engine and menu regressions.

Build and corresponding LGPL source recipe: build_unity_ra12_interop.py
(same scoped guard as RA08 Fix12, used by the integrated R17 profile).

CI correction: the former OPUS preview fixture hardcoded the previous 17-engine
EXE hash (VERSION_SERVIDOR). Both the archive and extracted WOLF V35.1 EXE
now have independent fixed SHA-256 pins. The CI-only wrapper retargets the
existing OPUS sample to the validated 20-engine EXE, retaining the preview
hash check and all existing sample assertions; no production preview change.

Second CI correction: the Windows WOLF neutral test also had the old
17-engine pin in v30_windows_local_opus. The same verified wrapper now
runs a temporary copy of the full WOLF test with only that exact expected
hash changed; the test still checks actual model input and all original
assertions. A source-pin inventory runs in the base job to catch unexpected
old baseline references before native compilation. No WOLF sources changed.

Third CI correction: HTTP 503 Backend.max_conn reached interrupted the
raw GitHub delivery of compile-only UnityEngine.CoreModule.dll after the
guarded runtime compiled. The official Git blob API, raw URL, and a
pinned-commit Git fallback (BepInEx only) now retrieve the exact original
blob, enforcing both Git object identity and existing SHA-256 pins. All
four source references/notices are verified before the native build;
longer backoff is used for transient upstream failures. No dependency
version or existing engine payload is changed.
