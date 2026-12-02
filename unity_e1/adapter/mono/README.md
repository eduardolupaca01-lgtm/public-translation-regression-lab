# Unity E1 — first native loader profile

**Runtime loader:** official BepInEx 5.4.23.6, Windows x86/x64.  
**Compile-time API package:** BepInEx.Core 5.4.21 from the official BepInEx NuGet feed. The feed does not publish a stable BepInEx.Core 5.4.23.6 package; the CI restore verified this and the project pins the available 5.4.21 reference API while the packaged runtime loader remains the official 5.4.23.6 release.  
**Target framework:** .NET Framework 3.5.

The plugin resolves uGUI Text and TextMeshProUGUI/TextMeshPro at runtime, without hard-linking a specific UI package assembly. Editable uGUI InputField and TMP_InputField surfaces are excluded. Cache misses, invalid translations, destroyed components and layout failures preserve the original text.

The Server launcher starts the authenticated prepared-only loopback service and supplies IA_UNITY_E1_PORT and IA_UNITY_E1_TOKEN to the game process. The plugin only reads /v1/prepared-lookup; it has no live translate or enqueue route. Cache reads run on bounded worker threads and Unity text access is restricted to the main thread.

The CI workflow compiles the native plugin, verifies the pinned official BepInEx 5.4.23.6 Windows x86 and x64 archives by SHA-256, tests transactional install/restore, packages both architectures and uploads the build artifacts.

**Acceptance boundary:** build and package validation are green, but the profile remains uncertified until the plugin is loaded in a real Unity Mono game, the real Server-owned OPUS worker returns prepared text, both uGUI and TMP rendering are verified, and the game closes/restores cleanly. Detection or compilation alone never certifies a profile.
