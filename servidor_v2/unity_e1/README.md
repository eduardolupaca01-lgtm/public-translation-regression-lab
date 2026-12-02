# Unity E1

Unity E1 is a clean, bounded Unity adapter for the public server. It follows the same local-worker protocol as the other engine adapters: owner-verified game build, local OPUS worker, persistent SQLite preparation queue, authenticated loopback API, reversible sidecar installation, and original-text fallback.

## First certified profile

- Windows x64.
- Unity 2021.3 LTS, 2022.3 LTS, and Unity 6 (6000.0).
- Mono backend only.
- IL2CPP is detected and reported as diagnostic-only until a separate native adapter and editor test matrix pass.

## Owner integration

The game owner includes `UnityE1Adapter.cs` in the Unity project. The bootstrap starts the local worker; the owner attaches `UnityE1TextSlot` only to display-only UI text components. It supports uGUI Text and TextMeshPro by reflection. It does not patch arbitrary game methods, scan arbitrary scenes, intercept input, modify save files, or translate unknown first-view text.

The owner exports `IAUnityE1/Localization.csv` with exactly these columns:

```csv
id,context,language,text
menu.play,main-menu,en,PLAY
```

Only explicit `en` and `ja` rows are eligible. Unknown or unprepared text stays original.

After the game build, generate `IAUnityE1/owner-v1.json`:

```powershell
python servidor_v2/unity_e1/owner.py --game-exe .\Game.exe --catalog .\Localization.csv
```

The manifest binds the executable, Assembly-CSharp.dll, Unity version, backend, architecture, and catalog hashes.

## Preparation contract

- The first 48 catalog rows receive priority 0.
- Remaining rows receive priority 2 and continue in the background.
- The startup panel has a 25-second limit and a `Jugar ahora` action.
- SQLite persists completed and pending work across close/reopen.
- Timeout or `Jugar ahora` releases only the current launch; neither writes the settled marker.
- Once all initial jobs are terminal (done or rejected), the marker is bound to game, catalog plan, and model. Later launches do not repeat the initial gate.
- No inference is started for text that was not present in the catalog.

## Installation and restore

The server installs only the worker and OPUS model files under:

`IA Traductora/.local/UnityE1/engine`

The game executable, Assembly-CSharp.dll, catalog, and other game resources are not modified by the installer. Restore retires only the verified E1 worker sidecar and preserves the SQLite cache.

## Tests

```powershell
python -m unittest discover -s servidor_v2/unity_e1 -p "test_*.py" -v
```

The first release is deliberately not advertised as universal Unity support. A game is installable only when its owner build contains the E1 adapter and the exact owner manifest verifies.
