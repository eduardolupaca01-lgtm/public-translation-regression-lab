# Unity E1 — IL2CPP adapter

- Loader API: BepInEx 6.0.0-be.793 (BepInEx.Unity.IL2CPP).
- Target framework: .NET 6.0.
- Initial pilot scope: Windows x64 and Linux x64 only.
- Loader installation: existing and verified only. E1 does not download, replace or update BepInEx 6.

The plugin derives from BepInEx.Unity.IL2CPP.BasePlugin. It reads the Server-owned loopback session, shares the prepared-text presenter and cache-first lookup client with the Mono adapter, and registers UnityE1Il2CppRunner through BasePlugin.AddComponent. The runner pumps Unity-facing presentation on the Unity main thread. No model inference is performed inside Unity.

The adapter hooks display-only uGUI, TextMeshPro, TextMesh, NGUI UILabel, UI Toolkit TextElement and IMGUI label surfaces. Editable fields remain excluded by the shared surface adapters. Network lookups are asynchronous and translation failures preserve the original text.

The installer requires BepInEx.Unity.IL2CPP.dll, BepInEx.Core.dll, exact version evidence in LogOutput.log and the platform Doorstop file. It writes only UnityE1.IL2CPP.dll plus an E1-owned marker/manifest when needed. Restoration removes only E1-recorded files and leaves the existing loader untouched.

CI has successfully restored the pinned BepInEx 6 package and compiled the plugin. The compile and synthetic tests are not real-game acceptance. A real pilot still needs a separate confirmed game copy, local OPUS, a runtime cache-miss translation on the same UI control, UI-surface evidence and verified restoration.
