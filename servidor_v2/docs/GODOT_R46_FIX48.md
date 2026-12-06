# Godot Fix4.8 — MediaVideo feature selectors

Base: approved FLASH RA09 Fix1 seven-engine assembly (5b13dae7b2800b9be99e9220a13c985fbe177c8b).

The prior Godot 4.7 inspector rejected a MediaVideo descriptor declaring the x64 release DLL under `windows.x86_64` rather than `windows.release.x86_64`; single-platform macOS/iOS declarations were also rejected. The documented GDExtension feature selector syntax allows both kinds.

This scoped overlay recognizes only the original MediaVideo library and initializer for the added selector variant, requires Godot 4.3+, rejects competing matching Windows selectors, validates the original AMD64 PE export, checks PCK metadata and binds the original DLL SHA-256 through the existing ownership checks. Unknown extensions and unsafe paths remain blocked. No native library is executed or modified by the inspector.

Tests use authored structural fixtures, not game files. The approved RA09 overlay and other engines remain unchanged. The packaging workflow gates the seven-engine build on the new Godot tests and preserves encrypted delivery. No real-game rendering or OPUS translation inside that specific game is certified by this descriptor fix.

Reference: https://docs.godotengine.org/en/stable/engine_details/engine_api/gdextension/gdextension_file.html
