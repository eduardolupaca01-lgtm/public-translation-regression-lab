# R54 Fix7 — native Japanese page capture and identity fallback

The previous last Fix6 cache guard was committed but its workflow returned startup_failure with no jobs or package. Earlier Fix6 packages were built. Do not identify the earlier package as the final guard.

## Native path

Actual RPG Maker MZ command101 appends its 401 rows synchronously. The previous plugin's Game_Message.add wrapper sent each row before the complete page existed, even for Japanese contextual pages. R61 collects those native rows and requests the complete page after the original command returns. Exceptions in the native command propagate unchanged. Events, input, message skip and history plugins and saves are not changed.

For connected plain contextual Japanese pages only, the bounded first-view budget is 4.5 seconds rather than 1.2; it releases as soon as the page is ready. Offline stays 300 ms; choices and other surfaces keep the old budget. F10 separates captured complete pages, contextual first paints, timeouts and negotiated identity version.

## Name recovery and memory

V2 named requests have a distinct key from previous V1 responses; the new worker can still serve V1. Keep the existing N-best validation and numeric marker fallback, additionally use collision-checked grammatical Japanese surname aliases when the direct constrained inference fails. Each alias occurrence must be restored exactly; no fuzzy replacement or guessed spelling. No valid legacy database entry is deleted.

## Verification boundaries

Private local testing with the user's eight previously supplied pages used the actual MZ command101, Game_Message.add, allText and startMessage method bodies, and controlled reference responses. All eight rendered, 24 native rows produced eight full-page typed requests, and original event lists were byte-for-byte unchanged. This is not a real OPUS result or full-game acceptance. No commercial game text, assets, caches, saves, or credentials are uploaded. Public regressions use independently authored neutral fixtures, including delayed first-view behavior and real pinned OPUS alias inference. The new package must pass the existing Windows packaging checks, including real worker V2 persistence and warm restart.