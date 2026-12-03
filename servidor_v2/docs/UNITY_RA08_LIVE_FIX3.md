# RA08 Fix3 — native presentation, preparation and in-game diagnostics

Basis: owner reports for Unity 6000.0.85f2 and 6000.3.17f1. Both installed 24/24 files. The first inventory had 5474 candidates but all were omitted; the report did not distinguish the cause. The second worker accepted 304 results and had 71 cache hits, but the last native report had 5 observations, 0 applications and 1028 exclusions. A stopped worker report after closing a game is not proof of a crash. The supplied video and screenshots are behavioral references for the indicator, preparation banner and F10 panel.

Confirmed implementation defects: auto locale rejected English absent from the static index; every ready live result was delayed behind a preparation gate; the plugin had no graphical indicator or diagnostic panel, only an optional F10 log call disabled in the real build; scanner exceptions could appear as zero observations with no reported capture error. The exact surface type and duration of either game session are not established by these logs.

## Fixes
- Conservative English menu/phrase detection and kana for undetermined static text and live captions. Explicit source selection remains available. Unknown proper names, unsupported languages and ambiguous Han are not automatically labeled English/Japanese. No claim that all 5474 candidates become eligible.
- Apply each verified live result immediately; the 25-second preparation indicator is not a rendering lock. No timeScale change or full-game input freeze. Pending items keep their original text.
- Native OnGUI status button, F10 panel, preparation counter, continue-without-waiting, Auto/English/Japanese selector, sanitized copy diagnostics. Display translated/prepared counts separately from actual native applications. Language choice is saved in the plugin configuration.
- Persistent plugin lifecycle, live worker counters and more frequent native reports, scanner/locale/privacy exclusion counters. This does not add unsupported game-specific text systems or guarantee visual success.
- New installations use IA Traductora. Existing UnityRA data is not renamed, removed, or overwritten. Use a fresh closed copy for this changed package; retain the previous installer to restore its old installation. The runtime can locate either single ordinary folder but rejects ambiguity and unsafe links. Loader folders such as BepInEx remain separate dependencies.

## Reproducible source integration
This isolated fix branch retains the base compatibility sources and applies explicit source transformations via tools/apply_ra08_live_fix3.py before every test and build. All anchors are checked before writes; generated files receive a SHA-256 receipt and repeated application verifies it. New helper modules are ordinary reviewed source. The generated source, not the unpatched compatibility snapshot, is compiled into the delivered EXE. This command is required for local builds too. No transformations target the other four engines or their model weights.

## Validation and delivery
Go tests cover locale planning and preservation of legacy folders; Python tests cover new/legacy physical paths, omission schema and non-text telemetry; C# tests cover early native application, language selection and synthetic GUI callbacks. The genuine Mono build must compile against UnityEngine.IMGUIModule and the actual loader references. The packaged OPUS laboratory now uses IA Traductora. These tests do not replace actual game testing. The original encrypted delivery and existing owner password remain unchanged.
