import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "r40"))
sys.path.insert(0, str(BASE / "r42"))
from readers import scan, _worker_extract
from r42_extended import (
    GETTEXT_SCHEMA, TSV_MARKER, TSV_SCHEMA, YAML_SCHEMA,
    analyze_dynamic_template, build_dynamic_template_inventory,
    is_player_facing_field, parse_extended_structured_bytes,
    parse_extended_structured_text, validate_template_translation,
)


class R42ExtendedReaderTests(unittest.TestCase):
    def test_tsv_reads_explicit_schema_and_multiline_fields(self):
        document = (
            TSV_MARKER + "\nkey\tcontext\tcontext_group\ten\tja\n"
            'intro\tMainMenu/Intro\tmenu\t"First line\nSecond line"\t開始\n'
        )
        result = parse_extended_structured_text(document, ".tsv", "menu.tsv")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["schema"], TSV_SCHEMA)
        self.assertEqual(result["entries"][0]["text"], "First line\nSecond line")
        self.assertEqual(result["entries"][0]["context_group"], "menu")

    def test_tsv_unknown_marker_and_invalid_header_are_not_guessed(self):
        pending = parse_extended_structured_text("key\tcontext\ten\nx\tmenu\tPlay\n", ".tsv", "old.tsv")
        self.assertEqual(pending["state"], "pending")
        self.assertEqual(pending["issues"][0]["code"], "UNITY_R42_TSV_SCHEMA_PENDING")
        failed = parse_extended_structured_text(
            TSV_MARKER + "\nkey\tcontext\ten\nx\tmenu\tPlay\n", ".tsv", "bad.tsv"
        )
        self.assertEqual(failed["state"], "failed")
        self.assertEqual(failed["issues"][0]["code"], "UNITY_R42_TSV_HEADER")

    def test_yaml_reads_inline_and_literal_block_text(self):
        document = (
            "schema: " + YAML_SCHEMA + "\nentries:\n"
            "  - key: intro\n"
            "    context: MainMenu/Intro\n"
            "    context_group: menu\n"
            "    en: |\n"
            "      First line\n"
            "      Second line\n"
            "    ja: '開始'\n"
        )
        result = parse_extended_structured_text(document, ".yaml", "menu.yaml")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["entries"][0]["text"], "First line\nSecond line\n")
        self.assertEqual(result["entries"][1]["text"], "開始")

    def test_yaml_rejects_duplicate_fields_unknown_schema_and_unsafe_nodes(self):
        duplicate = (
            "schema: " + YAML_SCHEMA + "\nentries:\n"
            "  - key: a\n    key: b\n    context: menu\n    en: Play\n"
        )
        result = parse_extended_structured_text(duplicate, ".yaml", "duplicate.yaml")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R42_YAML_DUPLICATE_FIELD")
        unknown = parse_extended_structured_text(
            "schema: unknown\nentries:\n  - key: a\n    context: menu\n    en: Play\n",
            ".yaml", "unknown.yaml",
        )
        self.assertEqual(unknown["state"], "pending")
        self.assertEqual(unknown["issues"][0]["code"], "UNITY_R42_YAML_SCHEMA_PENDING")
        unsafe = parse_extended_structured_text(
            "schema: " + YAML_SCHEMA + "\nentries:\n  - key: a\n    context: menu\n    en: &alias Play\n",
            ".yaml", "unsafe.yaml",
        )
        self.assertEqual(unsafe["issues"][0]["code"], "UNITY_R42_YAML_UNSUPPORTED_NODE")

    def test_yaml_rejects_tabs_and_keeps_quoted_punctuation(self):
        result = parse_extended_structured_text(
            "schema: " + YAML_SCHEMA + "\nentries:\n\t- key: a\n", ".yaml", "tabs.yaml"
        )
        self.assertEqual(result["issues"][0]["code"], "UNITY_R42_YAML_TABS_FORBIDDEN")
        document = (
            "schema: " + YAML_SCHEMA + "\nentries:\n"
            '  - key: a\n    context: menu\n    en: "Press: Start # now"\n'
        )
        result = parse_extended_structured_text(document, ".yaml", "quoted.yaml")
        self.assertEqual(result["entries"][0]["text"], "Press: Start # now")

    def test_gettext_reads_context_multiline_and_plural_source_strings(self):
        document = (
            'msgctxt "inventory"\nmsgid "You have one item"\n'
            'msgid_plural "You have %d items"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
            'msgctxt "menu"\nmsgid "Start a new "\n"adventure"\nmsgstr ""\n\n'
            'msgid ""\nmsgstr ""\n"Language: es\\n"\n'
        )
        result = parse_extended_structured_text(document, ".po", "game.po")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["schema"], GETTEXT_SCHEMA)
        self.assertEqual(result["catalog_language"], "es")
        self.assertEqual(len(result["entries"]), 3)
        self.assertEqual(result["entries"][0]["plural_role"], "singular")
        self.assertEqual(result["entries"][1]["plural_role"], "plural")
        self.assertEqual(result["entries"][2]["text"], "Start a new adventure")
        self.assertEqual(result["entries"][2]["source_language"], "und")

    def test_gettext_rejects_duplicate_fields_orphan_continuation_and_duplicate_entries(self):
        result = parse_extended_structured_text(
            'msgid "A"\nmsgid "B"\nmsgstr ""\n', ".po", "dup-field.po"
        )
        self.assertEqual(result["issues"][0]["code"], "UNITY_R42_PO_DUPLICATE_FIELD")
        result = parse_extended_structured_text('"orphan"\n', ".po", "orphan.po")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R42_PO_CONTINUATION_WITHOUT_FIELD")
        result = parse_extended_structured_text(
            'msgid "A"\nmsgstr ""\n\nmsgid "A"\nmsgstr ""\n', ".pot", "dup.po"
        )
        self.assertEqual(result["issues"][0]["code"], "UNITY_R42_PO_DUPLICATE_ENTRY")

    def test_gettext_malformed_file_is_not_treated_as_plain_text(self):
        result = parse_extended_structured_text("not a gettext file", ".po", "bad.po")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R42_PO_SYNTAX")

    def test_utf16_tsv_is_supported(self):
        document = TSV_MARKER + "\nkey\tcontext\ten\tja\nplay\tmenu\tPlay\t開始\n"
        result = parse_extended_structured_bytes(
            b"\xff\xfe" + document.encode("utf-16-le"), ".tsv", "utf16.tsv"
        )
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["entries"][0]["text"], "Play")

    def test_template_detection_finds_placeholders_markup_and_printf(self):
        text = "<color=#fff>Hello {playerName}</color>, you have %d coins"
        result = analyze_dynamic_template(text)
        self.assertEqual(result["state"], "template")
        self.assertEqual(result["placeholder_count"], 2)
        self.assertEqual(result["markup_count"], 2)
        self.assertEqual([row["value"] for row in result["tokens"]], [
            "<color=#fff>", "{playerName}", "</color>", "%d",
        ])

    def test_template_detection_holds_malformed_braces_and_not_plain_percent(self):
        malformed = analyze_dynamic_template("Hello {player-name}")
        self.assertEqual(malformed["state"], "needs_review")
        self.assertIn("unrecognized-brace-token", malformed["reason"])
        literal = analyze_dynamic_template("100% complete - press Start")
        self.assertEqual(literal["state"], "literal")

    def test_template_validation_allows_reordering_but_rejects_placeholder_or_markup_drift(self):
        source = "<color=#fff>Hello {name}, count {0}</color>"
        valid = "<color=#fff>{0}: Hola {name}</color>"
        invalid = "<color=#fff>Hola {player}</color>"
        markup = "<b>Hola {name} {0}</b>"
        self.assertTrue(validate_template_translation(source, valid)["valid"])
        self.assertEqual(
            validate_template_translation(source, invalid)["code"],
            "UNITY_R42_TEMPLATE_PLACEHOLDER_DRIFT",
        )
        self.assertEqual(
            validate_template_translation(source, markup)["code"],
            "UNITY_R42_TEMPLATE_MARKUP_DRIFT",
        )

    def test_template_inventory_keeps_occurrences_without_runtime_values(self):
        entries = [
            {"source_language": "en", "text": "Hello {name}", "context": "hud/name", "context_group": "hud", "source_location": "a.asset"},
            {"source_language": "en", "text": "Hello {name}", "context": "dialog/name", "context_group": "hud", "source_location": "b.asset"},
            {"source_language": "en", "text": "Count {0}", "context": "inventory/count"},
        ]
        templates, issues = build_dynamic_template_inventory(entries)
        self.assertEqual(issues, [])
        self.assertEqual(len(templates), 2)
        first = next(row for row in templates if row["text"] == "Hello {name}")
        self.assertEqual(first["occurrence_count"], 2)
        self.assertEqual(first["contexts"], ["dialog/name", "hud/name"])
        self.assertFalse(first["runtime_values_read"])
        self.assertFalse(first["translation_performed"])
        self.assertNotIn("runtime_values", first)
        self.assertNotIn("values", first)
        self.assertNotIn("Eduardo", json.dumps(first))

    def test_custom_field_allowlist_accepts_player_facing_names_only(self):
        accepted = ("m_displayText", "notificationMessage", "subtitleText", "dialoguePrompt",
                    "optionLabel", "tooltipText", "m_MessageFormat", "localizedString")
        rejected = ("m_Name", "textId", "localizationKey", "textColor", "fontSize",
                    "messageCount", "scriptPath", "textMesh", "buttonObject")
        self.assertTrue(all(is_player_facing_field(name) for name in accepted))
        self.assertTrue(all(not is_player_facing_field(name) for name in rejected))

    def test_r40_inventory_reads_tsv_yaml_po_and_lists_dynamic_templates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            streaming = root / "Game_Data" / "StreamingAssets"
            streaming.mkdir(parents=True)
            (streaming / "menu.tsv").write_text(
                TSV_MARKER + "\nkey\tcontext\ten\tja\n"
                "greet\thud/greet\tHello {name}\tHola {name}\n", encoding="utf-8"
            )
            (streaming / "menu.yaml").write_text(
                "schema: " + YAML_SCHEMA + "\nentries:\n"
                "  - key: coins\n    context: hud/coins\n    en: 'You have %d coins'\n",
                encoding="utf-8"
            )
            (streaming / "dialogue.po").write_text(
                'msgctxt "dialogue"\nmsgid "Welcome {name}"\nmsgstr ""\n', encoding="utf-8"
            )
            report = scan(root, parse_unity_objects=False)
            self.assertTrue(report["complete"])
            self.assertEqual(report["counts"]["structured_documents"], 3)
            self.assertEqual(report["counts"]["structured_documents_parsed"], 3)
            self.assertEqual(report["counts"]["dynamic_template_units"], 4)
            self.assertEqual(len(report["dynamic_templates"]), 4)

    def test_malformed_template_is_reported_and_blocks_complete(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            streaming = root / "Game_Data" / "StreamingAssets"
            streaming.mkdir(parents=True)
            (streaming / "menu.tsv").write_text(
                TSV_MARKER + "\nkey\tcontext\ten\tja\ngreet\thud/greet\tHello {player-name}\t\n",
                encoding="utf-8"
            )
            report = scan(root, parse_unity_objects=False)
            self.assertFalse(report["complete"])
            self.assertIn("UNITY_R42_TEMPLATE_STRUCTURE_REVIEW", {x["code"] for x in report["issues"]})

    def test_worker_reads_semantic_custom_monobehaviour_fields(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        class FakeObject:
            def __init__(self, name, path_id, tree):
                self.type = SimpleNamespace(name=name)
                self.path_id = path_id
                self.tree = tree
            def read_typetree(self): return self.tree
        fake = SimpleNamespace(load=lambda raw: SimpleNamespace(objects=[
            FakeObject("MonoBehaviour", 91, {
                "m_Name": "InternalScriptName",
                "m_displayText": "Quest accepted",
                "notificationMessage": "Quest completed",
                "textId": "quest.accepted",
                "fontSize": "Internal sizing",
                "m_Options": [{"m_Text": "Continue"}, {"optionLabel": "Leave"}],
                "dialogueLines": ["Quest opened", "Find the key"],
                "subtitleLines": ["A storm is coming"],
                "internalNames": ["QuestPanel", "DialogueRoot"],
            }),
        ]))
        with patch.dict("sys.modules", {"UnityPy": fake}):
            result = _worker_extract(b"synthetic")
        self.assertEqual(result["custom_monobehaviours_seen"], 1)
        self.assertEqual(result["custom_monobehaviours_with_text"], 1)
        self.assertEqual([x["text"] for x in result["entries"]],
                         ["Quest opened", "Find the key", "Quest accepted", "Continue",
                          "Leave", "Quest completed", "A storm is coming"])
        self.assertNotIn("InternalScriptName", json.dumps(result))
        self.assertNotIn("quest.accepted", json.dumps(result))
        self.assertNotIn("Internal sizing", json.dumps(result))
        self.assertNotIn("QuestPanel", json.dumps(result))
        self.assertNotIn("DialogueRoot", json.dumps(result))
        self.assertEqual(result["custom_collection_values_extracted"], 3)
        self.assertEqual(result["custom_collection_fields_seen"], 2)

    def test_scanning_stays_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            streaming = root / "Game_Data" / "StreamingAssets"
            streaming.mkdir(parents=True)
            path = streaming / "dialogue.po"
            path.write_text('msgid "Hello {name}"\nmsgstr ""\n', encoding="utf-8")
            before = path.read_bytes()
            report = scan(root, parse_unity_objects=False)
            self.assertEqual(path.read_bytes(), before)
            self.assertTrue(report["read_only"])
            self.assertFalse(report["translation_performed"])
            self.assertFalse(report["install_allowed"])
            self.assertFalse(report["game_files_modified"])


if __name__ == "__main__":
    unittest.main()
