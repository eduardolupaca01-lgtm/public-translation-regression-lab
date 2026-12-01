# Unity R37 — informe unificado y matriz de versiones

R37 is an isolated follow-up to the bounded R36 test delivery. It reorganizes
only the Unity section of the disposable Windows build. It does not alter the
other four engine implementations or the R36 base commit.

## User-facing flow

1. Select the EXE from a closed copy of the game.
2. The application automatically runs the read-only Unity diagnostic.
3. One unified report shows engine identity, runtime, architecture, candidate
   text surfaces, catalog status, profile eligibility, worker presence,
   game-side adapter state, legacy cache state, and exact blockers.
4. The single primary action is **INSTALAR IA TRADUCTORA**. It is enabled only
   for the already approved bounded R36 profiles. Unknown games stay diagnostic
   only.
5. **Restaurar Unity** is enabled only when the selected profile has a valid
   installation state/receipt. The shared copy-diagnostic action copies only
   the Unity report.

The embedded worker and the game-side adapter are deliberately reported as
separate things. An embedded worker does not mean that a game adapter has been
installed. The older R2 SQLite cache is labelled as historical; its absence is
not presented as proof that the R36 worker is missing.

## Version coverage

The read-only matrix exercises legacy, classic, transitional, modern and
preview version families, including Unity 6000.3.17f1, Mono/IL2CPP and x86/x64
fixtures. It checks that unknown and preview versions are classified or held,
not guessed.

This is **recognition coverage**, not install compatibility. R36 installation
remains limited to its exact pinned profiles. A Unity version is not installable
until its resource format, authorized adapter, OPUS path, native presentation,
restart behavior and exact restoration have independent evidence.

## Acceptance still required for each new version/profile

- identify exact Unity version, backend and architecture from original files
- read the supported text sources without guessing binary strings
- validate context, placeholders, variables, markup and numeric content
- test fresh OPUS inference for that game/profile
- prove first appearance and subsequent dialogue/menu presentation in the
  game's native UI
- test long text, font metrics, choices, notifications, dynamic strings,
  resolution changes and scene transitions
- close/reopen the game and verify local memory persistence
- restore and compare original SHA-256 values
- repeat on the real Windows versions intended for release

R37's CI uses a disposable staged build with a dummy embedded worker for UI
contract tests. It is not a distributable executable and does not certify a
real game installation.
