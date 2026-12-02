# Unity R1 final validation scope

Run only regressions affected by the final changes: prepared-only gameplay, legacy runtime-queue migration, prepared service cache misses, adapter prepared-only contract, exhaustive resource inventory, oversized text resources, and long UnityPy serialized strings.

The full Windows delivery compiles UnityR1Runtime.exe and the Mono/IL2CPP adapters, then packages the Server. It does not repeat the already-approved Unity R1 full Python suite, package tests, C# harnesses, or Go host contracts.
