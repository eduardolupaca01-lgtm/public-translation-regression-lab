# CONSTRUCT 28 V0.2 (Classic profile)
The established Construct 3 runtime V0.1 remains embedded byte-for-byte.
Classic detection is opt-in by exact SHA-256 of the investigated x86 executable
and requires the original system data and Python 2.6 runtime. The launcher
stores a separate receipt and uses only its own cache directory. No game
data, images, executable, DLLs on disk or saves are replaced.

The read-only catalogue parses known display fields and explicitly numbered
UI/news/hint sections; it preserves proper character names, controls and
encoding. A bounded initial gate is used once per verified launch; OPUS runs in
a background process with urgent native-visible requests. It saves memory
between sessions. A 32-bit helper starts only the selected original process
and loads the bridge into that child.

The bridge verifies the exact Text.csx timestamp, PE image, checksum, export
RVA, native Draw method SHA-256 and vtable entries before atomically replacing
a single vtable slot. For each visible string it calls the original draw method
with a read-only shadow of the original object, leaving logic/typewriter state
untouched. The renderer receives the available cache text, with a proportional
typewriter prefix. No translation overlay, no game restart, no synchronous
translation in the renderer. F10 toggles stats in the existing window title.

Limitations: the SpriteFont plugin is detected but does not use this draw
slot; it constructs glyph objects and must be verified separately. Image-baked
labels are untouched. No universal Classic profile or claim of full game
coverage. Native fixture tests verify shadow-object rendering, live cache
refresh and original state, but the actual game must be played under Windows
to confirm its runtime coverage. The full proprietary game is not included.
