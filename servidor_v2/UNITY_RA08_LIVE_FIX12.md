# Unity RA08 Fix12 — experimental

## Scope
Unity only. Composes the tested Fix11 source first, preserves OPUS local,
the native presentation hooks, deployment ownership and the previous engine
regression gates. Does not edit WOLF or NEXUS.

## Observed fault
In a Unity 2023.2.4f1 x64 IL2CPP session, BepInEx 6 build 793 generated
interop for metadata 29.1, started the RA plugin, and the worker connected.
A subsequent fatal AccessViolationException was reported in
Il2CppInterop.Runtime.Injection.Hooks.Class_GetFieldDefaultValue_Hook.Hook.
The 1.5.3 runtime has an upstream report of a similar native-signature
resolution issue: https://github.com/BepInEx/Il2CppInterop/issues/284 .
This identifies the failing hook, not a proven diagnosis of its native target
in every game.

## Change
Build the single LGPL-3.0-only runtime assembly from the pinned upstream
commit dbda1cb353b0f4253345dc45136d170b9e50a5a0 with exact-source anchors.
On Unity 2023.2 only, skip installation of the optional enum-default hook
during ordinary class injection. Explicit injected enum registration and
extension fail before native mutation in this family; neither is needed by
the RA plugin. All other Unity versions retain upstream behavior.
Use the same original loader archive checksum and compile-only references.
The modified assembly and package are hashed by the existing packaging chain.
The source transformation and corresponding build recipe are in
tools/build_unity_ra12_interop.py. Include the upstream license and source
notice in the package. No new user-side API or model is required.

The Mono and IL2CPP status-only F10 panels use a dark purple panel with a
purple accent, a compact Unity badge and the existing diagnostic/locale
controls. Restore the game's GUI state after each draw. No external dialogue
box is introduced.

## Acceptance
The workflow tests the composed, hash-verified source twice, exercises the
existing Python/Go/C# contracts, builds genuine Windows adapters, audits the
package and tests packaged OPUS. A game-specific Windows run is still
necessary: open the original game through Unity IA.exe, survive the
splash/title screen, confirm F10, and check nonzero native observed/applied
counts in menus and dialogue. Other native errors remain possible.

## Packaging recovery (2026-12-24)
The original V95 Actions artifact is no longer present (`no valid artifacts found`). The native Fix12 build and both platform contract jobs passed; packaging stopped at source retrieval. Use the verified reference 17 artifact (run 50458357554, encrypted archive hash e894c74a0c2530e71ec41c77563ef9b5ea7de9ca53a3b758740e90e40de8a1af, decrypted Servidor.exe hash 371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8), also used by the successful WOLF V35.1 assembly. Extract only 16 allowlisted OPUS files including both licenses without executing the previous EXE; check the executable, appended ZIP footer, manifest and per-member SHA-256. Acquire the source before expensive native compilation. Retry transient HTTP/transport failures without changing the pinned download integrity checks. The reference artifact expires on 2027-03-19; renew the pin with an authenticated same-model reference before that date. No changes to other branches or model weights.
