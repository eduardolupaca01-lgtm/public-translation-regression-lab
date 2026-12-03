# RA08 Fix2 — reported Unity 6 Mono x64 games

Base: 7fa750daa80ebbf91fce1e14b7d58f2ab1d0147b. Owner diagnostics reported 6000.0.85f2 and 6000.3.17f1, both candidate-detected Mono x64, then PROFILE_NOT_AVAILABLE. The previous experimental policy accepted only 2019.4/2020.3/2021.3/2022.3 final releases, so neither game reached installation.

## Scoped installation change
The two exact reported versions are now trial candidates for the existing generated ra08-mono-x64 package. Detection, Mono backend, x64 ABI, Unity 6 family, compiled build catalog, archive SHA, managed plugin checks, closed-game guard and restoration ownership remain mandatory. No runtime certificate is created. Other Unity 6 revisions, x86 Unity 6 and IL2CPP are not enabled by this change. The ordinary source catalog remains empty; the installer still requires the genuine CI-built package. Loader and plugin dependencies are unchanged. BepInEx 5.4.23.5 already contains a Unity 6 log-writer fix, but that does not establish compatibility with these games: https://github.com/BepInEx/BepInEx/releases/tag/v5.4.23.5.

## Separate inventory fixes
- Recognize the standard UnityFS 0x200 data-alignment flag for unambiguous Unity 6 final revision strings. Align data to 16 bytes with metadata at the start or end. Keep all range, expansion, path and count limits. Old/stripped versions with ambiguous flags, encryption, unknown flags and LZMA remain rejected. Format reference, not copied implementation: https://github.com/Perfare/AssetStudio/blob/master/AssetStudio/BundleFile.cs.
- Charge requested bounded directory reads against the existing 128 MiB total budget instead of reserving up to 16 MiB for every bundle before parsing. No increase to resource limits.
- Preserve the generic incomplete-directory counter and add a fixed, sanitized parser reason. No file paths or game texts enter diagnostics.
- Explain that an empty/partial static inventory alone is not the installation gate. Dynamic text still needs a working native adapter and an actual game trial.

The owner's log does not reveal the exact flags or compression of the failing bundles. Supporting alignment and improving the reader does not prove that every reported bundle is now readable. The next diagnostic can distinguish unsupported compression, invalid range, flags, padding and read-budget exhaustion.

## Tests and delivery
New synthetic tests cover both version profiles and negative backend/ABI/state/catalog cases, 24 padded UnityFS combinations (two versions, formats 7/8, table at either end, uncompressed/LZ4/LZ4HC), nodes spanning two blocks, malformed data, unsafe virtual paths, metadata-only budget accounting over 49 large sparse files and error redaction. Synthetic tests are not real-game acceptance.

The existing encrypted full-EXE delivery workflow and established owner password are unchanged. No other engine logic, OPUS model, game file or save is modified by this patch.
