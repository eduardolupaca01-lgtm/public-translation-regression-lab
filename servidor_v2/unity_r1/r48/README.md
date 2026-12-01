# Unity R48 — final EXE build

R48 completes the R46 exact-profile adapter catalog and R47 detailed diagnostic panel in the existing server package.

## Build contents

- Frozen worker built from r47/entry.py
- R47 Unity status panel and copyable static-inventory report
- Existing R36/R32 owner-authorized resource transaction routes
- SHA-256 receipt for the final EXE and embedded worker
- R47 frozen diagnostic smoke test
- Final R48 validation manifest

## Two final validations

1. Staged UI integration: Windows builds the GUI bootstrap, checks the embedded worker SHA-256, and runs the Unity R37/R47 Go UI tests.
2. Frozen diagnostic and final EXE gate: the frozen worker scans a disposable synthetic fixture; the R48 gate verifies safety flags, exact adapter route, delivery hashes, commit/run identity, and the staged worker bytes.

The workflow also runs R48/R47/R46 and R45-R39 Python contracts on Windows and Linux, plus the stable repository regressions.

## Release limits

- Only the previously approved exact resource profiles are eligible for installation.
- Unknown profiles remain diagnostic-only.
- native_render_certified, coverage_complete, and all_unity_versions_certified remain false.
- No user-installed game is launched or modified by the build checks.
- Mono and IL2CPP are not represented as universal runtime hooks.

## Download

After a successful Servidor R47 Unity R48 workflow, download the SERVIDOR-R47-UNITY-R48-CIFRADO artifact. It contains Servidor.exe, SHA256-EXE.txt, this guide, and validation reports in the encrypted archive. The separate unity-r48-validation artifact contains the validation manifests and hashes.
