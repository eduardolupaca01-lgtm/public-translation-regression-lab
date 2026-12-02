# Unity R1 final validation scope

This final integration run executes only the regression cases affected by the latest changes:

- prepared-only gameplay end-to-end behavior;
- migration of legacy runtime queue entries;
- prepared service cache-miss behavior;
- adapter source contract for prepared-only lookup;
- exhaustive resource inventory and oversized text resources;
- UnityPy long serialized text handling.

The Windows delivery job compiles UnityR1Runtime.exe and the Mono/IL2CPP adapters, then packages the Servidor. It does not rerun the established Unity R1 full Python suite, package tests, C# harnesses, or Go Unity host contracts. Those were already validated by prior successful runs.
