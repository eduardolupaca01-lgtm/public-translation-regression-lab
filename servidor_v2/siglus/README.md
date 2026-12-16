# Siglus experimental beta

The Siglus beta is a separate engine workflow in IA Traductora. It uses the existing local OPUS models, a dedicated console-mode JSONL worker for reliable stdin/stdout IPC, and the pinned SiglusSceneScriptUtility 0.5.10 CLI.

## Engine and scene-package detection

- Detects SiglusEngine executables, including names such as SiglusEngine_SteamEN.exe.
- Discovers every root-level Scene*.pck package, including Scene.pck and SceneEN.pck.
- Processes each scene package independently and preserves its original filename.
- Uses the engine executable as the encryption-key source for extraction and text-map operations.
- Offers automatic constant-profile detection when the scene PCK embeds original source data. If those sources are absent, the user selects a profile from 0 to 11. The upstream reference table identifies profile 4 for original Rewrite and profile 8 for Rewrite Trial; Rewrite+ still needs confirmation against its actual SceneEN.pck.

## Required input completeness

The selected, closed game folder must contain the Siglus engine executable and at least one root-level `Scene*.pck` scene archive. The supplied Rewrite+ Salvation Project README describes an overlay/mod applied to an existing game installation and instructs users to back up `SceneEN.pck` and `GameexeEN.dat` before extracting it. A patch-only folder without a root-level `Scene*.pck` cannot be used for dialogue translation. Apply the mod to the full Rewrite+ installation first, then select that complete game folder. If the selected folder contains mod resources but no scene archive, the beta identifies it as an overlay and stops with a clear message.

## Automatic translation

- Japanese text is routed to OPUS Japanese-to-Spanish.
- English text is routed to OPUS English-to-Spanish.
- Mixed-language dialogue is classified per chunk, so Japanese and English fragments can use their respective models.
- The text-map reader accepts kinds 1 (dialogue), 2 (speaker name), and 3 (other script/UI text) for cache preparation. In SIGLUS LIVE, kind-3 choices are extracted read-only in a background task with `patch_scene_pcks=False`; renderer hooks also capture visible option text through the Rewrite internal glyph-text renderer, `TextRender`, GDI, Uniscribe, and D3DX paths. `GetCharacterPlacementW/A` are diagnostic counters only.
- Format placeholders, escape sequences, tags, line breaks and variables are protected and restored after translation.

## Limits and long games

- The 100,000-character guard is per individual extracted DAT string, not for the whole game.
- Each long DAT string is split into chunks of up to 160 characters, preferring sentence and word boundaries.
- OPUS receives batches of at most six chunks.
- The Go coordinator processes one CSV map file at a time instead of loading all scene maps into memory.
- Translation memory is stored in the user's local cache outside the game, keyed by the original engine and Scene*.pck hashes. If a run is interrupted, a retry can reuse completed translations.
- There is no fixed total-character or total-scene limit in the Siglus translation loop. Disk space, the six-hour safety timeout, per-file CSV size, and the 32 GiB copy safety cap remain operational limits.

## Safety and output

- The source game folder is read-only throughout the workflow.
- The beta creates a complete sibling copy named <Game>-Siglus-ES-Beta.
- Every translated Scene*.pck is rebuilt and then re-extracted. The re-extracted DAT count must match the source extraction before the package is accepted.
- The original package is preserved inside the translated copy as Scene*.pck.siglus-original.
- A report records profile, translation/rejection totals, DAT counts, and SHA256 hashes.
- The beta does not patch the game executable or inject code into the game.

## Mod overlays and base game

A mod/overlay folder containing only SiglusEngine, Gameexe*.dat and loose g00/bmp assets is not a complete dialogue source. The beta explicitly rejects it until the base game folder with Scene*.pck is selected. Overlay resources are copied with the game, but the beta does not invent missing script archives or treat graphics as dialogue.

## Current beta scope

The current LIVE beta translates dialogue through the native `msg::add_msg` route and visible UI/choice text through the Rewrite internal glyph-text renderer, `TextRender`, GDI, Uniscribe, and D3DX renderer hooks. `GetCharacterPlacementW/A` are counted for diagnostics; the source replacement occurs earlier at the renderer entry because Rewrite rebuilds its glyph buffer from the original string after GCP. Scene choices are extracted from `Scene*.pck` read-only in the background and sent through the same OPUS worker and SQLite memory; if an option appears before it is cached, the first draw remains original and the next normal repaint shows the accepted translation. The hook replaces only the drawn string and does not change the choice index or event action. The launcher does not wait for this background task and does not patch scene packages. G00/BMP images, audio, video, and UI paths not covered by the installed hooks are not declared translated. The beta still requires confirmation in the user's real game.

## Build and attribution

The Windows workflow builds the pinned CLI using Python 3.12 and PyInstaller, packages it with its upstream license and notice, and verifies the package manifest hashes. No game files are bundled.

Upstream: https://github.com/Jirehlov/SiglusSceneScriptUtility

Pinned upstream commit: 3aaf4ae98c9e269cc4bcf04d8b3860c425a06bdf.


## Rewrite Steam option renderer

For the verified Rewrite Steam x86 executable, `GetCharacterPlacementW/A` computes glyph ordering, but the engine rebuilds its draw buffer from the original source pointer afterward. Those hooks are diagnostic counters only; they do not replace text.

The actual substitution hook is installed at Rewrite's internal glyph-text renderer entry, located by a unique PE signature. It receives the source pointer and character count before glyph composition, then calls the original renderer with a temporary translated pointer and length. The game's stored option string, selection index, and action remain unchanged. F10 reports separate `GCP` and `RENDER` call counts.
