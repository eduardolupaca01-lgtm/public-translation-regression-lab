# SIGLUS SELBTN — runtime option translation

## Goal

Translate `SELBTN` choice labels on their first appearance by replacing the native option strings before the selection UI renders. Do not pre-translate or patch Scene PCK files before launching the game, and do not draw a second text layer.

## Engine layout verified for the supplied Steam English engine

`C_elm_btn_select_item` owns three MSVC `std::wstring` fields at offsets:

- `+0x260`
- `+0x278`
- `+0x290`

The engine uses the same substring-assignment routine for these fields while constructing/copying selection items. Each candidate is filtered for natural-language content; formatting-only strings, likely identifiers, and internal codes are left untouched. Short visible labels such as `OK`, `NO`, and `YES` remain eligible. The runtime signature scanner verifies unique matches for:

- Selection item default constructor.
- Selection item copy constructor.
- Selection item destructor.
- MSVC wide-string substring assignment.

If any signature is missing or ambiguous, the selection hook is not enabled; the engine keeps its original behavior.

## Runtime flow

1. The launcher restores any stale reversible Scene PCK backup left by an earlier beta.
2. The launcher starts the original game normally. It does not invoke the prelaunch scene scanner or PCK patcher.
3. The injected hook registers the three native string slots as each selection item is constructed or copied, and unregisters them on destruction.
4. When the engine assigns a choice label, the hook checks the live translation cache.
5. On a cache miss, it submits the label to the existing OPUS worker with priority ahead of background requests.
6. The hook waits up to 3 seconds while the item is still being constructed. If a valid result arrives, it assigns the translated string into the same native field.
7. If translation is unavailable or rejected, the original string is assigned unchanged. No overlay or second window is created.

Short labels such as `Yes`, `No` and `OK` are accepted by the choice-specific filter, while pure control codes and formatting-only strings are excluded.

## Diagnostics

F10 now includes live SELBTN counters:

- `seen`: native choice strings intercepted.
- `translated`: strings replaced with accepted OPUS results.
- `timeouts`: cache miss did not resolve within the bounded wait.
- `hooks`: `ready` only when all four signatures/hooks were installed.

These counters distinguish a hook/signature problem from a translation-service/cache problem.

## Safety properties

- No Scene PCK is modified to prepare choice translations.
- No choice index, button state, event branch, or item ordering is changed.
- Only the three known `std::wstring` fields of registered selection items are eligible.
- Translation uses the existing live OPUS bridge and its validation; the hook does not fabricate translations.
- Any exception or translation failure falls back to the engine's original string assignment.
- Old PCK backups are restored before and after the game session for cleanup of earlier test builds.

## Regression coverage

`test_siglus_live_ui.py` and `test_siglus_live_launcher.py` verify:

- Runtime constructor/copy/destructor registration.
- Translation through the native string assignment hook.
- Priority submission and bounded wait.
- No prelaunch PCK patch call in the product launcher.
- F10 live counters.
- Existing dialogue capture remains asynchronous and nonblocking.
