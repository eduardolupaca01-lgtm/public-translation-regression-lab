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

The UI's preparation action installs an owned sidecar in the same game folder:
SIGLUS IA.exe and siglus-live-hook.dll sit beside the original executable,
while the worker, SceneScript utility and OPUS models live under
IA Traductora/SIGLUS/engine. A receipt records hashes and the selected engine.
The restore action removes only those owned files and leaves the game EXE,
Scene*.pck files, saves and SQLite translation memory untouched.

When the user opens the game, the UI reads the original Scene*.pck files into a
temporary workspace under IA Traductora/SIGLUS/.local, extracts DAT maps and
translates eligible text into the game-scoped SQLite memory. This preparation
has a 25-second budget. It uses extraction and map-export operations only: it
does not apply maps, repack PCK files, replace the original game executable,
or create a second game folder. Completed batches remain in memory if the
25-second budget expires.

The native worker loads the existing memory snapshot before the game resumes;
OPUS models are lazy-loaded on the worker thread only when a cache miss needs
translation. The game thread never waits for model initialization or named-pipe
I/O. A cache hit is substituted immediately. A cache miss is shown in its
original language on the first occurrence, translated in the background, and
substituted on later occurrences.

Runtime files and the LIVE session snapshot are stored in the game's
IA Traductora/SIGLUS sidecar. SQLite memory is stored in the game's
IA Traductora/.local/SiglusBeta namespace and is preserved by restore.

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

The server package contains:
- siglus-live/SIGLUS-LIVE-PROBE.exe (installed as SIGLUS IA.exe beside the game);
- siglus-live/siglus-live-hook.dll (installed beside the game);
- siglus/IATraductoraSiglus.exe and siglus/siglus-ssu.exe (installed in the
  sidecar engine folder);
- the notices and Japanese/English OPUS models.

The normal SIGLUS UI installs the sidecar, prewarms the original Scene*.pck
text for up to 25 seconds, and starts the original game through SIGLUS IA.exe.
Use the server's ABRIR JUEGO CON IA action after installation: it passes the
selected original engine, verified worker and game-scoped cache path to the
sidecar launcher. Direct double-click without arguments is not enabled in
this beta yet. For a manual diagnostic run before sidecar installation, place
the probe and hook together and pass the worker and game-root cache path:

    .\SIGLUS-LIVE-PROBE.exe "C:\Games\Example\SiglusEngine_SteamEN.exe" --worker "C:\Games\Example\IA Traductora\SIGLUS\engine\IATraductoraSiglus.exe" --cache-root "C:\Games\Example"

The launcher reports whether injection, hook installation and worker startup
succeeded. The server returns control only after the hook is installed and the
private worker pipe has connected and checked its cache snapshot. A worker
process that was merely created but has not connected is not reported as an
active translation session. In that case the suspended game process is
terminated instead of opening an untranslated game by mistake. The OPUS models
remain lazy-loaded on the sidecar thread; a cache miss is queued without
blocking the game thread. A background monitor reports when the game closes.
Its diagnostic JSONL is written under %TEMP%; it contains structural status
and call-site information, not raw dialogue text.

## Safety boundary

The native hook calls the original engine function with the original
arguments whenever the signature is unknown, the worker is unavailable, a
translation is rejected, or no cache hit exists. The adapter does not patch
the original game executable, modify Scene*.pck, rewrite Gameexe*.dat, change
saves, or publish a translated copy. It adds only the owned SIGLUS IA.exe,
siglus-live-hook.dll and IA Traductora/SIGLUS sidecar files. A synthetic test passing is not a claim that
every SiglusEngine build is compatible; the complete game still needs an
authorized end-to-end test.
