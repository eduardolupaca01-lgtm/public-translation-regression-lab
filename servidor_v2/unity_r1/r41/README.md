# Unity R41 — structured localization readers and contextual deduplication

**Status:** explicit-schema readers integrated with the R40 read-only inventory.  
**Base:** R40 resource inventory and R39 capability registry.  
**Does not:** translate with OPUS, execute a game, modify game resources, install an adapter, or build the final EXE.

## 1. Supported schemas

R41 reads only three declared export contracts. A file extension alone is not proof that its contents are a localization table.

### JSON — existing R2 catalog contract

Schema identifier: unity-ia-catalog-v1

    {
      "schema": "unity-ia-catalog-v1",
      "entries": [
        {
          "key": "start",
          "context": "MainMenu/Start",
          "context_group": "menu-button",
          "en": "Start Game",
          "ja": "ゲーム開始"
        }
      ]
    }

Required row fields: key and context. At least one of en or ja must contain text. context_group is optional; if absent, context is used as the deduplication group. Duplicate JSON object keys, duplicate context/key rows, unknown row fields and malformed values are rejected.

### CSV — R41 explicit CSV contract

First line must be:

    #unity-ia-csv-v1

The next line must use exactly one of these headers:

    key,context,en,ja

or:

    key,context,context_group,en,ja

Quoted fields, commas, UTF-8/UTF-16 input and multiline text are supported within the document limits. Extra columns, duplicate headers, missing columns and rows without a source language are rejected.

### XML — R41 explicit XML contract

    <unity-ia-catalog schema="unity-ia-xml-v1">
      <entry key="start" context="MainMenu/Start" context_group="menu-button">
        <en>Start Game</en>
        <ja>ゲーム開始</ja>
      </entry>
    </unity-ia-catalog>

Only entry elements and en/ja children are accepted. Rich-text characters must be XML-escaped in the document; the extracted text retains their decoded literal markup. DTDs, entity declarations, nested language elements, duplicate locale children and mixed content are rejected.

## 2. Integration with R40

- StreamingAssets JSON/CSV/XML files are parsed only when their declared schema is recognized.
- TextAsset.m_Script is checked for the same explicit schemas before falling back to a plain-text TextAsset entry.
- Structured TextAssets may use up to the 2 MiB document limit; each extracted source entry remains subject to the 100,000-character text limit and document/global budgets.
- Unknown JSON, CSV, XML, YAML and TSV schemas remain pending and appear in the diagnostic issues list.
- Unknown data is never guessed to be a player-facing string.

## 3. Context-safe deduplication

The inventory retains every original text entry. It additionally builds translation_units:

- Group identity is exact source language + exact text + context_group.
- If no explicit context_group exists, the original context is used, so identical words in unrelated menus/dialogues are not merged.
- An explicitly shared context_group can merge identical text across multiple keys and locations.
- Each unit keeps its stable ID, text hash, source language, contexts, keys, occurrence count and complete occurrence provenance.
- Deduplication prepares translation work; it does not call OPUS or discard original entries.

## 4. Limits and safety

- Maximum structured document: 2 MiB.
- Maximum rows per document: 20,000.
- Maximum source string: 100,000 characters.
- Maximum extracted source text per document: 4 MiB.
- R40's existing file, UnityPy, total-text and worker budgets remain in force.
- Parsing is read-only; original game files are not written.
- translation_performed=false, install_allowed=false and native_render_certified=false remain unchanged.
- A parsed schema means its declared rows were read. It does not mean all game text was found or presented in-game.

## 5. Tests

From this folder:

    python -m unittest -v

The CI also runs the R40, R39, R37, R36 and R35 regression suites on Windows and Ubuntu with the pinned UnityPy loader.

## 6. Still pending after R41

- Other Unity Localization export variants not matching the three explicit schemas.
- YAML/TSV schemas and arbitrary third-party JSON/CSV/XML structures.
- Generalized custom MonoBehaviour fields and runtime-generated strings.
- Translation execution, native presentation certification and installation integration.

The next step is to review coverage gaps and only add another format after its schema and semantics are documented. No real game is executed in R41 and no final EXE is generated.
