# Unity R44 — surface-specific readers and UI Toolkit UXML

**Status:** bounded, read-only surface readers integrated with the R40 inventory.  
**Base:** R43 surface matrix, R42 static template evidence, R41 structured readers and R40 inventory.  
**Does not:** execute a game, inspect live UI, translate with OPUS, write game resources, install an adapter or build the final EXE.

## 1. Surface-specific serialized readers

R44 uses per-surface field allowlists for serialized Unity type trees:

- GUIText: declared text and tooltip fields.
- TextMesh: declared text and tooltip fields.
- uGUI: text, label, title, description, tooltip, placeholder, content and nested option text.
- TextMesh Pro: text, label, title, description, tooltip, placeholder, content and nested dropdown option text.
- UI Toolkit serialized types: declared text, label, title, description, tooltip, placeholder and value fields.

Only a type name classified unambiguously by the R43 matrix receives the matching specialized reader. Ambiguous type names continue through the conservative generic reader and remain ambiguous in the matrix.

For Dropdown/TMP_Dropdown serialized option lists, R44 follows only the declared m_Options container and reads nested m_Text strings. It does not treat option IDs, object names, fonts, styles or arbitrary serialized strings as player-facing text.

uGUI Button and InputField labels may be stored in separate child Text components. R44 reads those child components when they are present in scanned resources; it does not claim a universal parent/child runtime relationship.

## 2. UI Toolkit UXML reader

R44 identifies .uxml files anywhere under the selected scan root, not only in StreamingAssets.

The reader accepts a UXML root and recognizes known UI Toolkit elements such as:
- Label, TextElement and Button
- Toggle, Foldout and HelpBox
- TextField
- DropdownField and PopupField, including declared choices
- Numeric/vector/property fields, reading their label and tooltip only
- Tab, ToolbarButton, ToolbarMenu and ProgressBar

It extracts only allowlisted player-facing attributes:
- text
- label
- tooltip
- placeholder
- title
- TextField's serialized initial value
- DropdownField/PopupField choices

The choices attribute is split using CSV quoting rules and each option is retained with its own source location. Text nodes are read only for a small set of explicit text-bearing elements.

The reader deliberately ignores name, class, style, binding-path, IDs, asset references and other technical attributes. XML entities are decoded by the XML parser; visible rich-text markup encoded in attributes remains available to the translation pipeline.

## 3. Explicitly reported gaps

The report marks the following as pending or unsupported rather than pretending to read them:
- {Binding ...} and other recognized binding expressions whose values require runtime data
- custom UXML namespaces and custom controls
- unsupported UI Toolkit elements
- IMGUIContainer draw content, which is not available from static UXML
- runtime-created UI elements and values
- UI Toolkit VisualTreeAsset data packed only inside binary serialized assets/bundles when no readable UXML source is present

A binding expression is not translated as if it were literal player-facing text. A custom control is not guessed from its name.

## 4. Coverage and diagnostics

R40's report now includes:
- surface_reader_schema
- ui_toolkit_uxml_documents
- ui_toolkit_uxml_documents_parsed
- ui_toolkit_elements_observed
- per-surface component type and text counts, including UXML evidence
- explicit content-role evidence for dropdown fields, tabs, toolbar actions and progress indicators
- diagnostic codes and source locations for unsupported controls, bindings, IMGUI containers and reader limits

Any UNITY_R44_ issue prevents a clean complete=true result. The report still keeps coverage_complete=false, install_allowed=false and native_render_certified=false.

## 5. Limits and safety

- UXML document: 2 MiB maximum.
- UXML elements: 20,000 maximum; tree depth: 64.
- Extracted UXML entries: 20,000 maximum; text: 4 MiB maximum per UXML document.
- UXML field text: 100,000 characters maximum.
- Surface type map: 128 unique types maximum per UXML document.
- Serialized component traversal: 10,000 nodes and depth 12 maximum per component.
- R40 file, UnityPy, time, byte and aggregate-text budgets remain in force.
- Original game files are read-only; no game code is executed.
- game_executed=false, game_files_modified=false, translation_performed=false, install_allowed=false and native_render_certified=false remain unchanged.

A serialized component or UXML element observed by this reader is evidence that its static text field was present in the inspected file. It is not proof that the control was active, visible, enabled or displayed at runtime.

## 6. Tests

From this folder:

    python -m unittest -v

The CI runs R44, R43, R42, R41, R40, R39, R37, R36 and R35 on Windows and Ubuntu with the pinned UnityPy loader.

R44 is a static read-only reader stage. No real game is executed and no final EXE is generated.
