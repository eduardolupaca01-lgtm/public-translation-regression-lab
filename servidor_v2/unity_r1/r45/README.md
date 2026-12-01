# Unity R45 — semantic custom component string collections

**Status:** bounded, read-only extension of the custom MonoBehaviour field reader.  
**Base:** R44 surface readers, R43 content-role evidence, R42 semantic field naming and R40 isolated UnityPy inventory.  
**Does not:** execute game code, inspect live values, infer arbitrary arrays, translate, write resources or install anything.

## 1. Gap addressed

Earlier custom-component reading accepted scalar strings only when their field names passed the R42 semantic allowlist. A common serialized shape was still missed: a named field containing a list of strings, for example a dialogue sequence or subtitle lines.

R45 reads those values only when the collection's own field name passes the same semantic player-facing allowlist.

Examples of eligible field names include:
- dialogueLines
- subtitleLines
- notificationMessages
- optionLabels
- choiceTexts
- tooltipLines

The exact decision is made by the existing semantic field predicate, not by matching a hard-coded list of game-specific class names.

## 2. Traversal rules

- A semantic scalar field is read as before.
- A semantic list/tuple may contribute direct string or byte-string elements.
- Nested lists inherit the semantic collection permission.
- Lists of records are traversed, but each record's own field names must pass the semantic allowlist.
- A semantic parent dictionary does not make all nested fields semantic.
- Unnamed arrays and arrays under technical field names remain ignored.
- Technical identifiers, GUIDs, paths, object names, fonts, styles, colors, counters and arbitrary code strings remain outside the extraction.

Every accepted value retains its exact nested field path and collection index. The entry identifies whether it came from a semantic scalar field or a semantic string collection.

## 3. Content-role evidence

R43 now separates camelCase field names into their component words before checking content-role metadata. This lets fields such as dialogueLines, notificationMessage, subtitleText, optionLabels and tooltipText contribute static evidence to the corresponding role.

Role evidence remains metadata-only. It does not inspect the string's meaning or claim that a control was shown at runtime.

## 4. Diagnostics and limits

- Maximum depth: 12.
- Maximum visited fields/list elements: 10,000 per component.
- Maximum extracted candidates: 20,000 per component.
- Maximum field path: 1,024 characters.
- Invalid component trees, depth overflow, node-budget overflow, field-path overflow and entry overflow produce UNITY_R45 diagnostics.
- Any UNITY_R45 diagnostic keeps the inventory's complete flag false.
- R40's existing file, UnityPy process, byte, time and total-text budgets remain active.

## 5. Report fields

The R40 report includes:
- custom_collection_reader_schema
- custom_collection_fields_seen
- custom_collection_values_seen
- custom_collection_values_extracted
- custom_collection_values_ignored

Coverage remains explicitly limited to semantic field names and static serialized evidence. It does not imply that every collection or runtime-generated string has been found.

## 6. Tests

From this folder:

    python -m unittest -v

The R45 workflow also runs R44, R43, R42, R41, R40, R39, R37, R36 and R35 on Windows and Ubuntu with UnityPy pinned to 1.25.0.

The original inspected files remain read-only. No game is launched and no runtime values are queried.
