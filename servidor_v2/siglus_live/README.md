# SIGLUS LIVE — experimental in-place adapter

SIGLUS LIVE is an experimental runtime translator for 32-bit SiglusEngine
games. It follows the same separation used by the FLASH/SRPG live adapters:
a small native engine hook, a separate OPUS worker, a bounded priority queue,
a game-scoped persistent translation memory and a local IPC protocol.

## Runtime architecture

- The selected original SiglusEngine*.exe is started suspended by
  SIGLUS-LIVE-PROBE.exe.
- The launcher validates that the game is an x86 PE and injects the x86
  siglus-live-hook.dll. The separate OPUS worker may be x64; it runs as a
  normal child process and communicates over a private local named pipe.
- The hook locates msg::add_msg from structural signatures. It enables the
  detour only when the bracket check is unique, the function prologue and
  glyph/pen layout agree, and the call-site inventory includes a recognized
  dialogue-line caller.
- The game thread only checks the in-memory translation cache and submits
  misses to a bounded queue. OPUS inference and named-pipe I/O run on a
  background thread. Queue priority is dialogue line, inline speaker name,
  then backlog.
- A cache hit is substituted immediately. A cache miss is shown in its
  original language on its first occurrence, translated in the background,
  and substituted on later occurrences.
- Japanese-to-Spanish and English-to-Spanish use the existing OPUS models.
  SQLite memory is isolated by the SHA-256 identity of the engine and all
  Scene*.pck files. A nonce-bound snapshot is loaded into the native cache.

## Preparation and source preservation

The Go preparation step has a 25-second budget. It reads the original
Scene*.pck files into a disposable user-cache workspace, extracts DAT maps,
and translates eligible text into the existing SQLite memory. It uses
extraction and map-export operations only: it does not apply maps, repack PCK
files, write into the game folder, or create a second game folder.

When the game is opened, the native worker loads the Japanese model and
publishes a bounded snapshot before the launcher releases the game's main
thread. This second model/cache startup gate also waits for up to 25 seconds.
If it expires, the game still starts with the hook installed when the engine
signature is recognized; cache misses remain queued while the worker warms.
Therefore total first-run preparation can exceed 25 seconds.

All original game files and save data remain in place. The runtime, models and
SQLite memory are stored outside the game under the user's cache directory.

## Current coverage and limits

Covered by the first adapter:
- dialogue lines that pass through the recognized msg::add_msg path;
- inline speaker names passed through that same function;
- backlog text passed through that same function;
- Japanese and English OPUS translation, quality checks, placeholders and
  persistent memory.

Not yet covered:
- standalone speaker-name windows that use a separate engine path;
- choice glyphs and choice-window layout;
- repainting a message that was already displayed before its translation
  completed. The first uncached occurrence remains original; later repeats
  can use the cache;
- a visible in-game 25-second countdown overlay.

The x86 signature matcher was checked against a supplied 32-bit
SiglusEngine_SteamEN.exe sample without adding that game executable to this
public repository. The sample's ModRM register choices differ from the
original synthetic fixture; the matcher now validates paired disp32 operands
rather than assuming one register encoding. The portable CI fixture includes
both the original and alternate register encodings and fails closed on
mismatched pairs.

CI does not contain the user's game installation. A real in-game acceptance
run still requires a complete authorized installation with its original
Scene*.pck files. A mod/resource overlay containing GameexeEN.dat and
graphics but no Scene*.pck is not sufficient for the live preparation step.

## Build and manual probe

Use Visual Studio x86 developer tools and CMake:

    cmake -S servidor_v2/siglus_live -B build/siglus-live -A Win32
    cmake --build build/siglus-live --config Release
    ctest --test-dir build/siglus-live -C Release --output-on-failure

The package contains:
- siglus-live/SIGLUS-LIVE-PROBE.exe
- siglus-live/siglus-live-hook.dll
- siglus/IATraductoraSiglus.exe
- the pinned siglus-ssu.exe, notices and OPUS models.

The normal SIGLUS UI prepares the game's cache and launches the original game
through the native probe. For a manual diagnostic run, place the launcher and
hook DLL together and pass the worker and game-specific cache root:

    .\SIGLUS-LIVE-PROBE.exe "C:\Games\Example\SiglusEngine_SteamEN.exe" --worker "C:\IA\Siglus\engine\IATraductoraSiglus.exe" --cache-root "C:\Users\User\AppData\Local\IA Traductora\SiglusBeta\<game-hash>"

The launcher reports whether injection, hook installation and worker warm-up
succeeded. Its diagnostic JSONL is written under %TEMP%; it contains
structural status and call-site information, not raw dialogue text.

## Safety boundary

The native hook calls the original engine function with the original
arguments whenever the signature is unknown, the worker is unavailable, a
translation is rejected, or no cache hit exists. The adapter does not patch
the game executable, modify Scene*.pck, rewrite Gameexe*.dat, change saves,
or publish a translated copy. A synthetic test passing is not a claim that
every SiglusEngine build is compatible; the complete game still needs an
authorized end-to-end test.
