# Unity R1 final validation scope

Run only the regression cases affected by the final changes: prepared-only gameplay, legacy runtime queue migration, prepared service cache misses, adapter prepared-only contract, exhaustive resource inventory, oversized text resources, and long UnityPy serialized strings.

The Windows delivery compiles UnityR1Runtime.exe and Mono/IL2CPP adapters and packages the Server. It does not repeat the already-approved Unity R1 full Python suite, package tests, C# harnesses, or Go Unity host contracts.
