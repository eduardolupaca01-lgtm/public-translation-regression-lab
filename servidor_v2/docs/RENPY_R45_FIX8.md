# R45 Fix8: scoped Ren'Py regression follow-up

Base: 03ef520d7f58af8b55a0a3108bda47c22df3f951 (successful run 46163331891).

- Observed production startup diagnostic: IA_RENPY_BOOT_FALLO_CREAR_MODULO_TypeError on 7.4.4.1439. The hook was installed but did not activate. Native interpreter version, not an importable compatibility shim, now selects the builtins module. Boot and client integrity checks remain mandatory.
- F10: separate native Text rows in an explicit vertical MultiBox; compact indicator unchanged, expanded panel bounded and top-right, no game text sent to OPUS.
- Latency: promote the current statement before speculative successors and omit the 15 ms pacing delay while demand is queued. Preserve the existing shared 1.5 s/0.25 s fail-open wait and background OPUS.
- Add the official 7.4.4 ZIP (published SHA-256 pinned) to the SDK matrix. The native fixture exercises the actual boot loader, an importable Python 2 builtins shim, actual Text displayable and vertical offsets with deterministic cached text. It is not a real OPUS or commercial game acceptance.
- Existing installation verification, model files, game data, caches and other engine integrations are unchanged. An existing old hook must follow the supported restore/reinstall path; do not overwrite owned manifests manually.
- No new executable is certified by this change alone. Preflight must pass, then the existing real OPUS packaging gate and a controlled Windows game test.

## Native 7.4.4 follow-up
Run 46172664948: seven of eight jobs passed; the native HUD crashed with `TypeError: Argument 's' has incorrect type (expected unicode, got HudText)` after successful production boot and cached text checks. Ren'Py 7.4.4 uses a typed Cython tokenizer and its Text.per_interact() can re-enter set_text with text_parameter. Replace the string subclass throughout the modern client with exact native text and per-displayable ownership. Both the HUD and existing late text projection bypass the translation hook only for their own instances; normal game text is still eligible. Native F10 layout assertions are retained and now also require exact native Unicode on both compact and expanded rows. Regression also covers repeated setters and exception cleanup.
