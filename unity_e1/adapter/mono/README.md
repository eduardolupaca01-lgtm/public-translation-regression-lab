# Unity E1 Mono loader profile (initial source)

This is the first loader-specific adapter source, targeting BepInEx 5 on Unity Mono and uGUI. It is intentionally a narrow profile, not a claim that every Unity version is supported.

The Server launcher must start the authenticated prepared-only loopback service and supply IA_UNITY_E1_PORT and IA_UNITY_E1_TOKEN to the game process. The plugin only reads /v1/prepared-lookup; it has no /translate or enqueue path. Editable InputField text is excluded. Cache misses and layout failures preserve the original text.

The hook schedules cache reads on a worker thread and applies completed results from Unity's Update loop, so network waits do not block the render thread.

Build validation is pending because this repository's public main branch does not contain the distributable Server host or the licensed Unity/BepInEx reference assemblies. Do not mark this profile certified until the exact BepInEx/Unity reference matrix compiles and at least one real Mono game passes load, render, close and restore acceptance.
