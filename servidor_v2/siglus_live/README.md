# SIGLUS LIVE RA01 — read-only runtime probe

This is the first native stage for the live SIGLUS path. It is deliberately
separate from the existing PCK translator.

## What this stage does

- Starts the selected 32-bit SiglusEngine.exe suspended.
- Injects a small x86 DLL before the game's main thread resumes.
- Locates msg::add_msg using structural byte checks, not fixed virtual
  addresses.
- Installs a MinHook detour only when the signature is unique and the expected
  glyph-count, pen-advance and mwnd.print caller invariants all agree.
- Captures the UTF-16 text passed to the engine and the caller RVA.
- Writes local JSONL diagnostics to %TEMP%\IA-SIGLUS-LIVE-<pid>.jsonl.
- Calls the original engine function with the original arguments unchanged.

The current capture path covers dialogue, names embedded in a message and
backlog text. The standalone speaker-name window and choice items use separate
glyph-layout paths; those are not captured by this first hook and must be
added before a complete in-game translation claim.

The hook is observational. It does not replace text, hide glyphs, modify
Scene*.pck, write into the game directory, or alter save data. If the
executable is not recognized, the DLL stays passive and the game still starts.

## Build

Use a Visual Studio x86 developer environment and CMake:

    cmake -S servidor_v2/siglus_live -B build/siglus-live -A Win32
    cmake --build build/siglus-live --config Release

Place SIGLUS-LIVE-PROBE.exe and siglus-live-hook.dll in the same directory.
Run:

    .\SIGLUS-LIVE-PROBE.exe "C:\Games\Example\SiglusEngine.exe"

The probe waits for the game's process to exit, then prints the diagnostic
log path. The DLL and launcher are x86-only because the known SiglusEngine
samples used for this first signature family are 32-bit.

## Structural contract

The locator requires all of the following:

1. Exactly one bracket-handling signature in an executable image section.
2. The nearest matching function prologue within the bounded look-back window.
3. A glyph-count sequence with a self-consistent vector-offset relation.
4. A pen-advance sequence in the same function body.
5. At least one direct mwnd.print call site that resolves back to the
   discovered function.

Ambiguous, incomplete or unknown builds fail closed. The call-site inventory
also records recognized line, inline-name and backlog callers; unclassified
callers remain other.

The matcher is an independent implementation based on public structural
reverse-engineering facts about SiglusEngine's message layout. It does not
copy third-party hook implementation code. MinHook is fetched at pinned
commit c3fcafdc10146beb5919319d0683e44e3c30d537 under its BSD-style license.

## Current limits — not yet live translation

RA01 proves the runtime text-entry point and produces a capture stream. It is
not yet the completed option-2 translator:

- no OPUS request/response bridge is connected to the native hook;
- no Spanish overlay or in-place translated rendering is enabled;
- the 25-second preparation gate is not implemented yet;
- the standalone speaker-name window and choice glyphs are not captured yet;
- no real game executable has been supplied to this branch's CI, so only the
  synthetic signature contract and Windows x86 build can be certified here.

The next stage is the bounded local IPC bridge: warm the first visible lines
for up to 25 seconds, then deliver cached translations without blocking the
game's script thread. The rendering adapter must remain opt-in and must return
to the original engine drawing whenever geometry or text identity is uncertain.

## Acceptance boundary

A passing synthetic test is not a real-game compatibility claim. Before
enabling this in the SIGLUS UI, run it against an authorized, closed game
installation and verify that the capture log contains the expected dialogue,
inline-name and backlog events without missing, duplicated or corrupted text.
Standalone speaker names and choices require their own verified capture path.
Only then should the translator and overlay be connected.
