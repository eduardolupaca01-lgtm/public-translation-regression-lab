# Unity E1 — implementación inicial de las tres secciones

Unity E1 is an independent implementation. It does not import earlier Unity modules. Historical work is research material only. XUnity AutoTranslator and other translators are technical references only; no source or binary is copied or required.

## Sections

- **Section 1 — Probe, profiles and installation:** read-only PE/Unity version/backend/architecture/loader detection; version parsing is data-driven and does not use a recent-version whitelist. Detection does not certify a loader profile. Installation is sidecar-only and requires an exact certified profile receipt; restore preflights all hashes and refuses partial restore on conflict.
- **Section 2 — Inventory and preparation:** bounded read-only extraction from JSON/CSV/XML/PO/key-value and Unity YAML StringTable/resource files; stable IDs; first 48 jobs priority 0, remaining jobs priority 2; 25-second gate; Jugar ahora does not mark preparation settled; a background worker continues after the gate closes; SQLite preserves work and deduplicates on reopen.
- **Section 3 — Shared OPUS and presentation:** an injected adapter uses the Server-owned local OPUS instance; no parallel translation provider is bundled. An authenticated loopback service exposes only read-only prepared lookups. Unknown text returns a cache miss and cannot enqueue inference. A C# presentation contract and .NET 3.5-compatible loopback client define the boundary for uGUI, TMP, UI Toolkit, TextMesh, NGUI and IMGUI. Actual loader hooks and native Unity compilation are still pending.

## Test

Run:

    python -m unittest discover -s unity_e1/tests -v

Local baseline: **35 tests passed** on Linux/Python 3.13.5. GitHub Actions runs the same suite on Windows and Ubuntu with Python 3.11 and uploads one JSON receipt per platform. These tests validate the Python core and contracts using synthetic fixtures and a fake OPUS object. They do **not** certify a Unity loader, compile a native Unity plugin, run real OPUS models, or prove rendering inside a shipped game.

## Current acceptance state

| Section | Automated core | Real Unity acceptance | State |
|---|---|---|---|
| 1 — Detection/install/restore | Fixture tests pass | Loader and real-game profiles pending | Partial |
| 2 — Inventory/preparation | Fixture tests pass | Full binary-resource coverage and real OPUS pending | Partial |
| 3 — OPUS/presentation | Contract and loopback tests pass | Server wiring, native hooks, real OPUS and rendering pending | Partial |

No Unity runtime profile is certified yet. The compatibility registry intentionally starts empty. A profile can only become installable after its exact version/backend/architecture/loader combination has real-game receipts.

## Server integration boundary

The main branch of this public regression repository contains the public text/cache laboratory, not the distributable Server host or its real OPUS worker source. The E1 package therefore exposes a narrow SharedOpusAdapter contract. Final Server.exe wiring must be done in the authorized Server source repository/branch when that source is available; no fake endpoint or copied historical Unity server code is substituted.
