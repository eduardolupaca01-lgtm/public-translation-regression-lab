# Unity R42 — extended formats and static dynamic-template evidence

Status: integrated with the R40 read-only resource inventory and the R39 capability registry.
Base: R41 explicit localization schemas and R40 resource inventory.
Does not: execute a game, read live runtime values, translate with OPUS, write game files, install an adapter or build the final EXE.

## 1. Additional localization formats

R42 extends the R41 JSON, CSV and XML readers with three bounded formats.

### TSV

The first line must be exactly:

    #unity-ia-tsv-v1

The next line must use exactly one of these headers:

    key    context    en    ja

or:

    key    context    context_group    en    ja

The columns are tab-separated. Quoted fields and multiline values are supported. Unknown markers, headers and column counts are rejected.

### YAML

Schema identifier: unity-ia-yaml-v1

    schema: unity-ia-yaml-v1
    entries:
      - key: start
        context: MainMenu/Start
        context_group: menu
        en: "Start Game"
        ja: "ゲーム開始"

The accepted document is a restricted YAML subset. It supports quoted scalars, simple plain scalars and literal block scalars using | or |-. Tabs, anchors, aliases, tags, flow nodes, unknown fields, duplicate fields and ambiguous scalar types are rejected. It does not load arbitrary YAML documents or execute YAML constructors.

### GNU gettext PO/POT

R42 reads standard msgctxt, msgid, msgid_plural and quoted continuation strings. The source text comes from msgid and msgid_plural. msgstr and msgstr[n] are not treated as source text because they represent existing translations.

The Language header is reported as catalog metadata only. It is not assumed to be the language of msgid; source_language remains undetermined unless a future explicit source-language contract is provided.

Fuzzy comments do not turn a string into a verified runtime string. PO/POT entries are static localization evidence, not proof of game presentation.

## 2. Static dynamic-template analysis

R42 examines already-extracted strings for:
- Named or positional placeholders such as {playerName} and {0}
- Common printf tokens such as %s and %d
- Markup tokens such as color and bold tags
- Malformed or unrecognized braces, markup and format tokens that need review

The report includes a template ID, token contract, template signature, source context, occurrence count and original locations.

A translation-contract helper checks that placeholder, printf and markup token counts are preserved. Placeholder reordering is permitted when the token multiset remains identical.

This is static analysis only. R42 does not substitute values, call string.Format, evaluate expressions, inspect personal names or counts, or read live values from a running game. It does not claim to discover every string generated at runtime.

## 3. Custom MonoBehaviour field candidates

For readable MonoBehaviour type trees, R42 adds a conservative semantic field-name allowlist. Examples include displayText, notificationMessage, subtitleText, dialoguePrompt, optionLabel and tooltipText.

Fields that look like IDs, keys, names, paths, GUIDs, scripts, styles, colors, fonts, sizes, counts, object references or other technical metadata are excluded. Nested option collections are traversed within depth and node budgets.

The report distinguishes custom MonoBehaviours seen, those with candidate text, string fields examined and string fields ignored. This is not a universal custom-component adapter and does not inspect runtime-generated values.

## 4. Inventory report additions

The R40 report now adds:
- Extended reader schema identifier
- Structured document counts and parsed-entry counts for TSV, YAML and PO/POT
- Dynamic template units and occurrence counts
- Placeholder and markup contracts with original contexts
- Custom MonoBehaviour candidate counts and ignored-field counts
- Explicit coverage statements that runtime values were not read

Malformed structured documents and malformed template candidates appear as issues and block a clean complete result. Unknown schemas remain pending.

## 5. Limits and safety

- Maximum structured document: 2 MiB.
- Maximum rows for table and YAML schemas: 20,000.
- Maximum extracted source string: 100,000 characters.
- Maximum template placeholders: 32; maximum combined token count: 64.
- PO/POT: 100,000 lines and 20,000 source entries.
- R40 file, UnityPy, time, byte and aggregate-text budgets remain in force.
- Original files are read-only. No game code is executed.
- translation_performed=false, install_allowed=false and native_render_certified=false remain unchanged.
- A template candidate is not evidence that the live game generated or displayed that text.

## 6. Tests

From this folder:

    python -m unittest -v

CI also runs R41, R40, R39, R37, R36 and R35 on Windows and Ubuntu with the pinned UnityPy loader.

## 7. Still pending

- Third-party schemas that do not match the explicit contracts.
- Arbitrary YAML, JSON, CSV, XML or binary localization formats.
- Custom MonoBehaviour fields without recognizable player-facing names.
- Runtime-generated strings whose templates are not present in readable static resources.
- Live UI discovery, native presentation certification, translation execution and installation.

No real game is executed in R42. No final EXE is generated.
