# Unity R46 — composite adapter catalog and exact-profile selection

**Status:** exact-profile adapter selector and fail-closed evidence contract.  
**Base:** R45 semantic custom collections, R44 surface readers, R43 coverage matrix and R39 capability registry.  
**Does not:** create a universal Mono/IL2CPP hook, inject into a game, claim native presentation, or build the final EXE.

## 1. Why the catalog is composite

A Unity installation route depends on more than the Unity version number. R46 keeps these dimensions separate:

- exact Unity version and family
- Mono or IL2CPP backend
- x86/x64 architecture
- exact executable identity
- resource format and reader contract
- candidate text surfaces and actual package/control evidence
- owner receipt, resource inventory and approved payload evidence
- installation conflict and protected distribution state

The resolver never chooses an adapter from a nearby version or from a family name alone.

## 2. Existing exact resource routes

R46 registers only the routes already admitted by the R36/R32 approval packages:

| Profile | Version/backend/arch | Existing route | Approved units |
|---|---|---|---:|
| Daggerfall Unity x64 | 2019.4.40f1 / Mono / x64 | R36 pinned StreamingAssets transaction | 45 |
| Daggerfall Unity x86 legacy | 2019.4.40f1 / Mono / x86 | R32 legacy pinned transaction | 42 |
| Chop Chop | 2020.3.12f1 / IL2CPP / x64 | R36 pinned Addressables transaction | 30 |

These are exact game/resource profiles, not general Unity installers. The R36 and R32 transaction code remains the authority for the actual operation. R46 does not loosen its hashes, owner receipt, closed-game check, inventory, journal or restore postconditions.

All other versions, executable identities and runtime combinations remain diagnostic candidates until they have their own independently approved profile.

## 3. Composite modules

R46 describes four independent adapter layers:

1. **Profile selector:** exact version + backend + architecture + executable.
2. **Resource adapter:** only the fixed R36/R32 resource contracts above.
3. **Runtime adapter:** Mono and IL2CPP remain separate; the registry does not create a general runtime hook.
4. **Surface adapters:** GUIText, TextMesh, IMGUI, uGUI, TMP and UI Toolkit are selected as version-family candidates and are not treated as installed or natively connected controls.

TMP and UI Toolkit require separate package/control evidence. A version candidate alone is not enough.

## 4. Installation gate

An exact profile is reported as exact_resource_profile_ready only when all of these independent facts are true:

- exact version/backend/architecture/executable match
- owner receipt verified
- resource inventory verified against the approved profile
- approved adapter payload verified
- no protected-store hold
- no installation conflict

If any item is missing, install_allowed=false. The resolver itself is read-only and does not install anything. The actual install/restore remains in the existing R36/R32 transaction router.

## 5. Diagnostic decisions

- exact_resource_profile_ready: all exact-profile evidence gates were supplied and passed.
- exact_profile_evidence_incomplete: exact profile exists, but one or more owner/inventory/payload gates are missing.
- candidate_profile_only: Unity family is recognized, but no exact resource adapter is registered.
- profile_held: preview/unclassified version, unsupported architecture, protected store route or installation conflict.

The report includes stable reason codes, catalog SHA-256, runtime route, per-surface candidate/package/control states, existing reader scopes and compile evidence.

## 6. Important limits

- R36/R32 exact resource routes do not certify every Unity game.
- Native surface adapters remain owner-opt-in prototypes; native_render_certified=false.
- Mono API compile evidence remains limited to its declared x64 reference versions.
- General IL2CPP bridge compilation is not certified.
- ARM64, preview, prerelease and unknown profiles remain held.
- Package presence and control presence are unknown unless independently supplied.
- No game files are modified by R46 and no game is launched.

## 7. Tests

From this folder:

    python -m unittest -v

The R46 workflow runs R46 through R45/R44/R43/R42/R41/R40/R39 and the established R37/R36/R35/R32 regressions on Windows and Ubuntu. The stable source audit remains required.

R46 closes the exact-profile selection contract. It does not claim universal installation compatibility; R47 will expose this evidence and all remaining blockers in the Unity diagnostic report.
