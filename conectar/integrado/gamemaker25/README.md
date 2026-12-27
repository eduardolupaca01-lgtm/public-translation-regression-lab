# Motor 25 · GAME MAKER V0.1

Experimental adapter for Pixel Game Maker MV, specifically the x86 player
exporting `?getText@TextData@data@agtk@@QAEPBDPBD@Z`. Not RPG Maker MV or
GameMaker Studio. No copyrighted game assets, game texts, keys, or
executables are included in this source tree.

- Read-only typed textList scan, locale keys en_US / ja_JP, nested folders,
  legacy encrypted project resources decoded in memory with local project
  metadata. Plain JSON also supported. No resource writes to the game.
- Local verified OPUS and per-game memory. Queue immediately after
  installation; visible known rows can be promoted. Complete multiline
  replacements preserve control sequences. Original is returned if a
  complete translation is unavailable. The DLL never waits for OPUS.
- Native TextData bridge on the exact newly started game child. The
  engine retains control of fonts, positions, input, and rendering.
  F10 shows diagnostics only. Shift launches original without bridge.
- Text already rendered before the cache becomes ready may not change
  until the next native text lookup. Image glyphs, embedded image text,
  other engine variants, bitmap-font expansion, and script-generated
  strings outside TextData are not yet implemented. Game Maker V0.1
  does not promise full coverage or first-frame translation on cold cache.
- Source research: official PGMMV player MIT source
  (GGGweb-adm/PGMMV, AssetData.cpp and Gui.cpp), and blluv/pgmm_decrypt
  (MIT, license provided under catalog). MinHook 1.3.4 BSD, and
  Go x/crypto/twofish v0.31.0 BSD (licenses included in package).
- CI verifies a synthetic x86 exported TextData fixture against the real
  native bridge, late cache arrival, unknown string passthrough, neutral
  encrypted JSON vectors, the 25 Win32 controls, and exact preservation
  of the previous 243-file payload plus embedded launchers.

## V0.2 — typography and layout

The original game font may contain cmap entries whose TrueType glyph
outlines are empty. The adapter checks actual outlines, builds new local
Spanish glyphs from the base letters and accent shapes, and redirects the
exported FontData::getFontName call to a new, separately named TTF in the
game font directory. No original font or game resource is overwritten.
Word wrapping uses font advances, letter/line spacing, native messageShow
geometry when present, and a conservative logical-screen estimate for
unbounded plugin dialogues. Unknown layouts and bitmap fonts remain
experimental. Reflow may add native size tags only for confirmed native
messageShow boxes when necessary. Original control tokens are preserved.
V0.1 memory and original game files are retained; upgrade only after
verifying the previous launcher and exact receipt. The old IA entry is
backed up separately.
