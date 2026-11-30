# Unity R22 — integrate native quest localization into the existing QA installer

## Starting evidence
- R20: 5/5 jobs, actual Win32 selector, 34 catalogue entries + 2 menu labels, embedded OPUS, exact restoration, native menu evidence in Windows/Linux (46438730624).
- R21: 6 selected tutorial message blocks / 15 paragraphs, genuine OPUS, 36 neural calls and 0 on re-open (46442899264).
- R21 data prerequisite: successful extraction of flat ARENA2 data, not gameplay (46443459878).

R22 is a **42-unit experimental sample**: 36 catalogue/menu entries and six full message blocks (not 42 individual sentences). It combines the prior independent routes under the same per-game lock, before any game resource is changed. It pins the official tutorial Git blob in the registered Daggerfall Unity release; if the source differs it refuses installation. Existing R20 plans, original menu backup and OPUS identity are reused. The tutorial receives its own persisted translation plan and receipt. No model is loaded for reinstalls with complete saved plans. It does not adopt an independent R21 laboratory receipt or foreign localization. A failed preparation preserves an existing R20 installation; an interrupted publication is recoverable, not a single filesystem atomic transaction. Original quest logic stays untouched. Restoration removes only files whose bytes and receipts match, and restores the original menu; an empty newly created Quests directory may remain. The same cooperative game-closed and local administrator limitations as R20 apply.

The Go staging and worker entry are isolated; the existing four engines and tracked R20/R21 files are not edited. Windows CI builds a QA preview with the same authorized, hash-pinned R46 payload and checks GUI installation plus restoration/reinstallation, with menu visualization in separate jobs. It never uploads the complete EXE or classic game assets in this workflow.

## Remaining release gates
1. R22: integrated worker/GUI/restore on the publisher profile (this change; CI not assumed successful).
2. R23: actual gameplay with the public classic-data prerequisite, native tutorial text and choices on first appearance, verify glyphs, line fit, advance and exact restoration. Character-count tests are not pixel proof.
3. R24: expand safe catalogue and supported quest structures, dynamic text, notifications; demonstrate distinct native Mono and IL2CPP player coverage. Detection alone is not native translation. Do not run unsupported profiles.
4. R25: five-engine integration regressions, Windows 10 x64 acceptance and authorized packaging with checksums. Release only with all claimed features passing. Stage numbering is a proposal, not a guarantee of universal Unity support.
