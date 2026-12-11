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
- Calls the original engine function after capture; with the RA02 worker
  configured, its first string argument is replaced only when a validated
  Spanish translation is ready. Otherwise the original string is passed through.

The current capture path covers dialogue, names embedded in a message and
backlog text. The standalone speaker-name window and choice items use separate
glyph-layout paths; those are not captured by this first hook and must be
added before a complete in-game translation claim.

In capture-only mode the hook is observational. With the RA02 worker configured
it performs a bounded replacement of recognized msg::add_msg strings; it does
not rewrite Scene*.pck, write into the game directory, or alter save data. If
the executable is not recognized, the DLL stays passive and the game still starts.

## Build

Use a Visual Studio x86 developer environment and CMake:

    cmake -S servidor_v2/siglus_live -B build/siglus-live -A Win32
    cmake --build build/siglus-live --config Release

Place SIGLUS-LIVE-PROBE.exe and siglus-live-hook.dll in the same directory.
For capture-only validation, run:

    .\SIGLUS-LIVE-PROBE.exe "C:\Games\Example\SiglusEngine.exe"

For the RA02 OPUS bridge, also pass the packaged 32-bit worker and the cache
directory created for that game's engine and Scene*.pck hashes:

    .\SIGLUS-LIVE-PROBE.exe "C:\Games\Example\SiglusEngine.exe" --worker "C:\IA\Siglus\engine\IATraductoraSiglus.exe" --cache-root "C:\Users\User\AppData\Local\IA Traductora\SiglusBeta\<game-hash>"

The launcher passes these two paths to the injected DLL through its child
environment. The DLL creates a private named pipe and starts the worker. The
worker uses the existing OPUS Japanese/English models and the SiglusBeta
translation-memory namespace. The binary protocol is length-prefixed UTF-8;
it does not depend on console text encoding.

The first eligible dialogue, inline-name or backlog message waits up to 25
seconds for its OPUS result. Later messages wait up to 1.2 seconds; if a
translation is not ready, the original string is passed through and the
worker can populate memory for a later occurrence. This is an experimental
first-message gate, not yet the final countdown overlay: the opening message
can appear paused while the model loads. Do not treat it as a finished user
experience.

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

## Current limits — RA02 live dialogue bridge, not full-game coverage

RA02 now connects the native hook to the dedicated OPUS worker through a local
named pipe and can replace the string passed to the original msg::add_msg
function when a validated translation is ready. The original function is
still called with its normal arguments; the PCK files, game executable and
save data remain untouched.

Current scope and limits:

- dialogue, inline names and backlog messages that pass through msg::add_msg;
- Japanese and English OPUS-to-Spanish worker path with persistent SiglusBeta
  translation memory;
- first eligible message waits up to 25 seconds; later messages wait up to
  1.2 seconds and fall back to the original text if no result is ready;
- no countdown overlay is displayed yet, so the first message can look paused;
- standalone speaker-name window and choice glyphs use separate engine paths
  and are not translated yet;
- no real game executable has been supplied to CI, so only the synthetic
  signature/protocol contracts and Windows x86 build can be certified here.

This is not yet the completed option-2 integration. The next native work is
capturing and rendering the standalone speaker-name and choice glyph paths,
then adding a proper preparation HUD and testing the result against an
authorized real game build. Geometry, wrapping and glyph fit must be verified
before any broader replacement is enabled.

## Acceptance boundary

A passing synthetic test is not a real-game compatibility claim. Before
enabling this in the SIGLUS UI, run it against an authorized, closed game
installation and verify that the capture log contains the expected dialogue,
inline-name and backlog events without missing, duplicated or corrupted text.
Standalone speaker names and choices require their own verified capture path.
Only then should the translator and overlay be connected.
