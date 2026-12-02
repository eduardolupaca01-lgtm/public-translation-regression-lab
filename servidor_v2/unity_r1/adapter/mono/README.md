# Unity R1 — Windows Mono native adapter

**Runtime loader:** official BepInEx 5.4.23.6, Windows x86/x64.  
**Compile-time API package:** BepInEx.Core 5.4.21 from the official BepInEx NuGet feed. The feed does not publish a stable BepInEx.Core 5.4.23.6 package; CI pins the available 5.4.21 reference API while the packaged runtime loader remains the official 5.4.23.6 release.  
**Target framework:** .NET Framework 3.5.

The plugin resolves UI types at runtime, without hard-linking a specific UI package assembly. It hooks uGUI Text, TextMeshPro text and SetText(string, ...) overloads, legacy TextMesh, NGUI UILabel, and UI Toolkit TextElement. Editable uGUI InputField, TMP_InputField, NGUI UIInput and UI Toolkit TextField surfaces are excluded.

IMGUI support is restricted to GUI.Label and GUILayout.Label overloads that accept string or GUIContent. Cache lookups are asynchronous; GUIContent is cloned to preserve its icon and tooltip rather than mutating shared content. TextField and other input controls are not patched.

All runtime text lookups use the authenticated Server-owned loopback session. No model call runs on Unity's main thread. Failed measurements, overlong text, missing metrics, stale components and invalid translations preserve the game's original text.

CI compiles the plugin, runs the prepared-presentation harness and a separate cross-surface harness, verifies the pinned official BepInEx 5.4.23.6 Windows x86/x64 archives by SHA-256, tests transactional install/restore, packages both architectures and uploads build artifacts.

**Acceptance boundary:** source, harness and build validation do not prove loading inside a distributed game. Each exact profile still requires a real-game receipt with the Server-owned local OPUS worker, observed-text translation, same-control presentation, editable-field protection and clean restoration.
