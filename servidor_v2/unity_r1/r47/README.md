# Unity R47 — complete read-only diagnostic report

**Status:** integrated inventory report for the Unity status panel.  
**Base:** R46 exact-profile adapter catalog and R40-R45 read-only resource readers.  
**Does not:** translate, install, patch a game, query live values or certify native rendering.

## 1. What the report shows

R47 runs the R40 inventory against the selected game folder and combines the result with R43 surface evidence and the R46 exact-profile adapter decision.

The copyable report contains:
- files scanned, extracted text entries and contextual translation units
- dynamic template units and occurrences
- custom MonoBehaviour counts and semantic string collection counts
- structured document counts
- each surface's version candidacy, objects observed, objects with readable text and extracted entries
- structured formats with parsed, pending and failed document counts
- exact diagnostic codes, short explanations and relative example paths
- R46 route, adapter decision and the reasons an exact installation profile is held
- independent worker, sidecar, OPUS model, local protocol, runtime bridge and native-presentation states

The GUI still keeps the original R10 executable identification, R35 family/resource report and R36 owner/transaction state. R47 adds the detailed inventory; it does not replace the R36 installation/restore gate.

## 2. Surface states

- LEIBLE: static text candidates were extracted by a reader.
- DETECTADO_SIN_TEXTO_LEIBLE: a component object was observed but no allowed text field was extracted.
- CANDIDATO_NO_OBSERVADO: the version profile includes the surface but no matching object was found in scanned resources.
- CANDIDATO_NO_OBSERVABLE_POR_LECTOR_ESTATICO: the surface cannot be observed by this serialized-object reader (for example IMGUI draw calls).
- NO_CANDIDATO_EN_FAMILIA: the current version-family profile does not list the surface.
- PERFIL_NO_INDICADO / PERFIL_INVALIDO_O_INCOMPLETO: the exact profile inputs were missing or invalid.

LEIBLE does not mean translated, visible, active or rendered. Every surface explicitly reports translation as NO_EJECUTADA and presentation as NO_CERTIFICADA.

## 3. Worker and translation states

The inventory does not prove that the embedded worker executed, that the local sidecar receipt is valid, that OPUS models are present, or that the local protocol responded. Those are separate checks and are labelled as not checked unless a dedicated owner/runtime verification exists.

No translation is performed during diagnosis. No values from a running game are queried.

## 4. Adapter and installation states

R47 displays the R46 exact-profile selector beside the existing R36 pilot state.

R46 is diagnostic only unless its exact profile, owner receipt, resource inventory and approved payload are all verified. The R36/R32 transaction router remains the authority for installation and restore. R47 never calls an install command and its own install_allowed flag is always false.

## 5. Copyable report

The Unity status panel includes all counts, surface states, format states and the first 15 grouped diagnostic codes with relative example paths. The output is bounded to avoid unbounded logs and path disclosure outside the selected game folder.

## 6. Tests and staging

- Python tests cover inventory sections, exact-profile holds, UXML/TSV evidence, diagnostics and determinism.
- Windows Go tests cover strict JSON decoding, unsafe-path rejection, fail-closed flags and the complete status-panel report.
- The stage script builds only in a disposable directory and verifies that the embedded worker bytes match the supplied R47 worker.

R47 is still diagnostic-only. No final EXE is produced in this stage.
