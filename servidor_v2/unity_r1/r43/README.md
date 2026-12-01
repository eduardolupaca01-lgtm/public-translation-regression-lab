# Unity R43 — versioned surface coverage and diagnostics

Status: read-only surface evidence matrix integrated with the R40 inventory.
Base: R42 static template analysis, R41 structured readers, R40 resource inventory and R39 capability registry.
Does not: execute a game, inspect live runtime UI, prove package presence, translate with OPUS, install an adapter or build the final EXE.

## 1. Purpose

R43 separates two kinds of evidence:

- Version-family candidate: the R39 profile says that a surface may exist in that Unity family.
- Observed inventory evidence: UnityPy returned a serialized component type name and the R40 reader extracted one or more declared text fields from it.

A version candidate is not proof that a package, component, runtime bridge or installation path exists. An object absent from the scanned files is not proof that the surface is absent from the game.

## 2. Surface matrix

The matrix reports the six registered surfaces:

- GUIText
- TextMesh
- IMGUI
- uGUI
- TextMesh Pro
- UI Toolkit

The serialized reader classifies only unambiguous type names:
- GUIText, TextMesh and TextMeshPro/TMP types have separate matches.
- Namespaced UnityEngine.UI types are classified as uGUI.
- Namespaced UnityEngine.UIElements types are classified as UI Toolkit.
- Unqualified Text, Button, Dropdown and InputField names remain ambiguous; they are not guessed as uGUI or UI Toolkit.
- IMGUI is not represented as a normal serialized component object and is therefore reported as not observable by this static object reader.

Package presence and actual control presence remain not_scanned. The matrix does not claim that a candidate surface is installed or usable.

## 3. Version-family matrix

The report includes representative candidates for legacy, classic, transitional, modern, preview and unclassified families. It uses the existing R2/R39 version profile logic. The representative versions are examples for family comparison, not a list of every Unity patch version.

When an exact game profile is available, pass all three arguments:

    python readers.py --root "D:\Games\MyUnityGame" --unity-version 6000.3.17f1 --backend mono --arch x64

Accepted backends: mono, il2cpp. Accepted architectures in the current registry: x86, x64. Unsupported, prerelease or unclassified profiles remain diagnostic-only.

## 4. Content-role evidence

R43 reports metadata-based candidate counts for dialogue, menus, notifications, options, choices, HUD, tooltips, subtitles, custom components and dynamic values.

Role matching uses field names, context paths, component type names and R42 template records. It does not infer a role from the text's meaning and does not prove that the text appeared in-game.

## 5. Diagnostics

Issues are grouped by exact diagnostic code, with:
- occurrence count
- short explanation where known
- up to five example paths
- up to five low-level reasons

Structured format coverage is grouped by extension and reports parsed, pending and failed counts, entries and recognized schemas.

## 6. Limits and safety

- Surface type counts are bounded per UnityPy container and remain subject to the existing R40 object, file, byte, text and time budgets.
- Only type names and declared text fields exposed by readable UnityPy type trees can be reported.
- Unknown or ambiguous component names remain unclassified or ambiguous.
- UI Toolkit support is candidate evidence only; package and runtime controls are not inspected.
- IMGUI runtime draw calls are not discovered by this static reader.
- All game files remain read-only.
- game_executed=false, game_files_modified=false, translation_performed=false, install_allowed=false and native_render_certified=false remain unchanged.
- coverage_complete=false is deliberate: R43 does not certify that every visible or runtime-generated string has been found.

## 7. Tests

From this folder:

    python -m unittest -v

The CI also runs R42, R41, R40, R39, R37, R36 and R35 on Windows and Ubuntu with the pinned UnityPy loader.

R43 is a diagnostic coverage stage only. No real game is executed and no final EXE is generated.
