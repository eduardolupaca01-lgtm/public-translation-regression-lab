import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r40"))
from readers import extract_textasset_tree, scan

from structured import (
    CSV_MARKER,
    JSON_SCHEMA,
    SCHEMA,
    XML_SCHEMA,
    build_translation_units,
    parse_structured_bytes,
    parse_structured_text,
)


class R41StructuredReaderTests(unittest.TestCase):
    def test_json_existing_catalog_schema_extracts_en_and_ja_with_context(self):
        document = {
            "schema": JSON_SCHEMA,
            "entries": [
                {"key": "save", "context": "MainMenu/Save", "en": "<color=#ff0>Save</color>", "ja": "保存"},
                {"key": "cancel", "context": "MainMenu/Cancel", "en": "Cancel", "ja": ""},
            ],
        }
        result = parse_structured_text(json.dumps(document, ensure_ascii=False), ".json", "StreamingAssets/catalog.json")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual([row["source_language"] for row in result["entries"]], ["en", "ja", "en"])
        self.assertEqual(result["entries"][0]["text"], "<color=#ff0>Save</color>")
        self.assertEqual(result["entries"][0]["context"], "MainMenu/Save")
        self.assertEqual(result["entries"][0]["source_location"], "StreamingAssets/catalog.json")

    def test_json_duplicate_object_keys_are_rejected(self):
        raw = '{"schema":"unity-ia-catalog-v1","schema":"other","entries":[]}'
        result = parse_structured_text(raw, ".json", "duplicate.json")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_JSON_DUPLICATE_KEY")

    def test_json_duplicate_localization_identity_is_rejected(self):
        raw = json.dumps({
            "schema": JSON_SCHEMA,
            "entries": [
                {"key": "same", "context": "menu", "en": "Play"},
                {"key": "same", "context": "menu", "en": "Start"},
            ],
        })
        result = parse_structured_text(raw, ".json", "catalog.json")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_DUPLICATE_LOCALIZATION_ENTRY")

    def test_json_unknown_schema_stays_pending_and_is_not_guessed(self):
        result = parse_structured_text('{"strings":["Do not guess"]}', ".json", "unknown.json")
        self.assertEqual(result["state"], "pending")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_JSON_SCHEMA_PENDING")
        self.assertEqual(result["entries"], [])

    def test_json_unknown_row_fields_are_rejected(self):
        raw = json.dumps({
            "schema": JSON_SCHEMA,
            "entries": [{"key": "x", "context": "menu", "en": "Play", "script": "not text"}],
        })
        result = parse_structured_text(raw, ".json", "extra.json")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_ROW_FIELDS")

    def test_json_nonfinite_values_and_surrogates_are_rejected(self):
        result = parse_structured_text('{"schema":"unity-ia-catalog-v1","entries":[],"extra":NaN}', ".json", "nan.json")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_JSON_NONFINITE_NUMBER")
        raw = '{"schema":"unity-ia-catalog-v1","entries":[{"key":"x","context":"menu","en":"\\ud800"}]}'
        result = parse_structured_text(raw, ".json", "surrogate.json")
        self.assertEqual(result["state"], "failed")
        self.assertIn("SURROGATE", result["issues"][0]["code"])

    def test_csv_requires_explicit_marker_and_exact_header(self):
        valid = CSV_MARKER + "\nkey,context,en,ja\nplay,MainMenu/Play,Play,Jugar\n"
        result = parse_structured_text(valid, ".csv", "table.csv")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["entries"][0]["text"], "Play")
        self.assertEqual(result["entries"][0]["source_language"], "en")
        pending = parse_structured_text("key,context,en\nplay,menu,Play\n", ".csv", "legacy.csv")
        self.assertEqual(pending["state"], "pending")
        self.assertEqual(pending["issues"][0]["code"], "UNITY_R41_CSV_SCHEMA_PENDING")

    def test_csv_supports_context_group_and_quoted_multiline_text(self):
        document = (
            CSV_MARKER + "\r\n"
            "key,context,context_group,en,ja\r\n"
            'intro,MainMenu/Intro,menu,"First line\nSecond line",開始\r\n'
        )
        result = parse_structured_text(document, ".csv", "catalog.csv")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["entries"][0]["context_group"], "menu")
        self.assertEqual(result["entries"][0]["text"], "First line\nSecond line")

    def test_csv_rejects_duplicate_keys_and_extra_columns(self):
        duplicate = CSV_MARKER + "\nkey,key,context,en,ja\nx,x,menu,Play,Jugar\n"
        result = parse_structured_text(duplicate, ".csv", "duplicate.csv")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_CSV_HEADER")
        extra = CSV_MARKER + "\nkey,context,en,ja\nx,menu,Play,Jugar,extra\n"
        result = parse_structured_text(extra, ".csv", "extra.csv")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_CSV_COLUMN_COUNT")

    def test_xml_extracts_only_declared_locale_elements(self):
        document = (
            '<unity-ia-catalog schema="' + XML_SCHEMA + '">'
            '<entry key="play" context="MainMenu/Play" context_group="menu">'
            '<en>Play</en><ja>開始</ja></entry></unity-ia-catalog>'
        )
        result = parse_structured_text(document, ".xml", "catalog.xml")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual([row["text"] for row in result["entries"]], ["Play", "開始"])
        self.assertEqual(result["entries"][0]["context_group"], "menu")

    def test_xml_rejects_dtd_entities_unknown_nodes_and_mixed_content(self):
        dtd = '<!DOCTYPE x [<!ENTITY e "Hello">]><unity-ia-catalog schema="' + XML_SCHEMA + '"/>'
        result = parse_structured_text(dtd, ".xml", "entity.xml")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_XML_DTD_FORBIDDEN")
        unknown = '<unity-ia-catalog schema="' + XML_SCHEMA + '"><script>bad</script></unity-ia-catalog>'
        result = parse_structured_text(unknown, ".xml", "unknown.xml")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_XML_ELEMENT")
        mixed = '<unity-ia-catalog schema="' + XML_SCHEMA + '"><entry key="x" context="menu">bad<en>Play</en></entry></unity-ia-catalog>'
        result = parse_structured_text(mixed, ".xml", "mixed.xml")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_XML_ENTRY_TEXT")

    def test_xml_duplicate_locale_and_nested_markup_are_rejected(self):
        duplicate = '<unity-ia-catalog schema="' + XML_SCHEMA + '"><entry key="x" context="menu"><en>A</en><en>B</en></entry></unity-ia-catalog>'
        result = parse_structured_text(duplicate, ".xml", "duplicate.xml")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_XML_DUPLICATE_LANGUAGE")
        nested = '<unity-ia-catalog schema="' + XML_SCHEMA + '"><entry key="x" context="menu"><en><b>Play</b></en></entry></unity-ia-catalog>'
        result = parse_structured_text(nested, ".xml", "nested.xml")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_XML_LANGUAGE_ELEMENT")

    def test_utf16_structured_file_is_supported(self):
        document = json.dumps({"schema": JSON_SCHEMA, "entries": [
            {"key": "play", "context": "menu", "en": "Play"}
        ]}, ensure_ascii=False)
        result = parse_structured_bytes(b"\xff\xfe" + document.encode("utf-16-le"), ".json", "utf16.json")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["entries"][0]["text"], "Play")

    def test_unknown_yaml_and_tsv_schemas_are_pending(self):
        for extension in (".yaml", ".yml", ".tsv"):
            result = parse_structured_text("some: text", extension, "candidate" + extension)
            self.assertEqual(result["state"], "pending")
            self.assertEqual(result["issues"][0]["code"], "UNITY_R41_FORMAT_SCHEMA_PENDING")

    def test_contextual_dedup_merges_only_explicitly_shared_context_group(self):
        entries = [
            {"source_language": "en", "text": "OK", "context": "menu/start", "context_group": "button", "key": "start"},
            {"source_language": "en", "text": "OK", "context": "menu/confirm", "context_group": "button", "key": "confirm"},
            {"source_language": "en", "text": "OK", "context": "dialog/answer", "context_group": "dialogue", "key": "answer"},
            {"source_language": "ja", "text": "OK", "context": "menu/start", "context_group": "button", "key": "start-ja"},
        ]
        units = build_translation_units(entries)
        self.assertEqual(len(units), 3)
        button = next(row for row in units if row["context_group"] == "button" and row["source_language"] == "en")
        self.assertEqual(button["occurrence_count"], 2)
        self.assertEqual(button["contexts"], ["menu/confirm", "menu/start"])
        self.assertEqual(button["keys"], ["confirm", "start"])

    def test_contextual_dedup_does_not_merge_different_contexts_without_explicit_group(self):
        entries = [
            {"source_language": "en", "text": "Open", "context": "menu/open"},
            {"source_language": "en", "text": "Open", "context": "door/open"},
        ]
        self.assertEqual(len(build_translation_units(entries)), 2)

    def test_dedup_ids_are_deterministic_and_preserve_occurrences(self):
        entries = [
            {"source_language": "en", "text": "Play", "context": "menu", "key": "play", "source_location": "a.json"},
            {"source_language": "en", "text": "Play", "context": "menu", "key": "play", "source_location": "b.json"},
        ]
        first = build_translation_units(entries)
        second = build_translation_units(list(reversed(entries)))
        self.assertEqual(first, second)
        self.assertEqual(first[0]["occurrence_count"], 2)
        self.assertEqual(len(first[0]["occurrences"]), 2)

    def test_non_string_and_control_character_sources_are_rejected(self):
        raw = json.dumps({"schema": JSON_SCHEMA, "entries": [
            {"key": "play", "context": "menu", "en": 42}
        ]})
        result = parse_structured_text(raw, ".json", "number.json")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_FIELD_NOT_STRING:en")
        raw = json.dumps({"schema": JSON_SCHEMA, "entries": [
            {"key": "play", "context": "menu", "en": "Hello\u0001world"}
        ]})
        result = parse_structured_text(raw, ".json", "control.json")
        self.assertIn("CONTROL_CHARACTER", result["issues"][0]["code"])

    def test_document_size_and_row_limits_fail_closed(self):
        oversized = " " * (2 * 1024 * 1024 + 1)
        result = parse_structured_bytes(oversized.encode("utf-8"), ".json", "big.json")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_DOCUMENT_SIZE")
        rows = [{"key": str(i), "context": "menu", "en": "Play"} for i in range(20001)]
        result = parse_structured_text(json.dumps({"schema": JSON_SCHEMA, "entries": rows}), ".json", "many.json")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R41_ROW_COUNT")

    def test_r40_inventory_reads_declared_json_csv_xml_and_builds_context_units(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            streaming = root / "Game_Data" / "StreamingAssets"
            streaming.mkdir(parents=True)
            json_doc = {
                "schema": JSON_SCHEMA,
                "entries": [{
                    "key": "start", "context": "MainMenu/Start", "context_group": "button",
                    "en": "Play", "ja": "開始",
                }],
            }
            (streaming / "catalog.json").write_text(json.dumps(json_doc, ensure_ascii=False), encoding="utf-8")
            (streaming / "catalog.csv").write_text(
                CSV_MARKER + "\nkey,context,context_group,en,ja\n"
                "continue,Settings/Continue,button,Play,開始\n",
                encoding="utf-8",
            )
            xml_doc = (
                '<unity-ia-catalog schema="' + XML_SCHEMA + '">'
                '<entry key="yes" context="Dialogue/Yes" context_group="dialogue">'
                '<en>Yes</en><ja>はい</ja></entry></unity-ia-catalog>'
            )
            (streaming / "dialogue.xml").write_text(xml_doc, encoding="utf-8")
            report = scan(root, parse_unity_objects=False)
            self.assertTrue(report["complete"])
            self.assertEqual(report["counts"]["structured_documents"], 3)
            self.assertEqual(report["counts"]["structured_documents_parsed"], 3)
            self.assertEqual(report["counts"]["structured_entries"], 6)
            self.assertEqual(report["counts"]["text_entries"], 6)
            self.assertEqual(report["counts"]["translation_units"], 4)
            self.assertEqual(report["counts"]["deduplicated_occurrences"], 2)
            self.assertTrue(report["read_only"])
            self.assertFalse(report["translation_performed"])
            self.assertFalse(report["install_allowed"])
            self.assertFalse(report["coverage"]["all_game_text_covered"])
            play = next(row for row in report["translation_units"] if row["text"] == "Play")
            self.assertEqual(play["source_language"], "en")
            self.assertEqual(play["context_group"], "button")
            self.assertEqual(play["occurrence_count"], 2)
            self.assertEqual(play["contexts"], ["MainMenu/Start", "Settings/Continue"])

    def test_r40_inventory_keeps_unknown_json_schema_pending(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "Game_Data" / "StreamingAssets"
            target.mkdir(parents=True)
            (target / "unknown.json").write_text('{"strings":["Start","Continue"]}', encoding="utf-8")
            report = scan(root, parse_unity_objects=False)
            self.assertFalse(report["complete"])
            self.assertEqual(report["counts"]["structured_documents"], 1)
            self.assertEqual(report["counts"]["structured_documents_parsed"], 0)
            self.assertEqual(report["counts"]["text_entries"], 0)
            self.assertIn("UNITY_R41_JSON_SCHEMA_PENDING", {row["code"] for row in report["issues"]})

    def test_textasset_uses_structured_reader_and_preserves_asset_provenance(self):
        document = json.dumps({
            "schema": JSON_SCHEMA,
            "entries": [{"key": "new", "context": "Menu/New", "en": "New Game"}],
        })
        entries, issues = extract_textasset_tree(
            {"m_Name": "localization.json", "m_Script": document},
            "resources.assets",
            72,
        )
        self.assertEqual(issues, [])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["text"], "New Game")
        self.assertEqual(entries[0]["context"], "Menu/New")
        self.assertEqual(entries[0]["source_location"], "resources.assets#TextAsset:72/localization.json")
        self.assertEqual(entries[0]["asset_path_id"], "72")

    def test_textasset_plain_dialogue_remains_a_single_text_entry(self):
        entries, issues = extract_textasset_tree(
            {"m_Name": "dialogue", "m_Script": "A long dialogue line with <color=#ff0>markup</color>"},
            "resources.assets",
            73,
        )
        self.assertEqual(issues, [])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["text"], "A long dialogue line with <color=#ff0>markup</color>")
        self.assertEqual(entries[0]["source_kind"], "unity_textasset")

    def test_textasset_structured_catalog_can_exceed_single_plain_text_limit(self):
        rows = [
            {"key": "line-" + str(index), "context": "Dialogue/" + str(index), "en": "Text " + ("x" * 900)}
            for index in range(150)
        ]
        document = json.dumps({"schema": JSON_SCHEMA, "entries": rows})
        self.assertGreater(len(document), 100000)
        entries, issues = extract_textasset_tree(
            {"m_Name": "large-localization.json", "m_Script": document},
            "resources.assets",
            74,
        )
        self.assertEqual(issues, [])
        self.assertEqual(len(entries), 150)
        self.assertEqual(entries[-1]["asset_path_id"], "74")

    def test_textasset_unknown_structured_schema_is_held_not_returned_as_raw_text(self):
        document = '{"strings":["Start","Continue"]}'
        entries, issues = extract_textasset_tree(
            {"m_Name": "unknown.json", "m_Script": document},
            "resources.assets",
            75,
        )
        self.assertEqual(entries, [])
        self.assertEqual(issues[0]["code"], "UNITY_R41_JSON_SCHEMA_PENDING")

    def test_r40_inventory_marks_malformed_structured_xml_incomplete(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            streaming = root / "Game_Data" / "StreamingAssets"
            streaming.mkdir(parents=True)
            dtd = '<!DOCTYPE x [<!ENTITY e "Hello">]><unity-ia-catalog schema="' + XML_SCHEMA + '"/>'
            (streaming / "bad.xml").write_text(dtd, encoding="utf-8")
            report = scan(root, parse_unity_objects=False)
            self.assertFalse(report["complete"])
            self.assertIn("UNITY_R41_XML_DTD_FORBIDDEN", {row["code"] for row in report["issues"]})

    def test_r40_inventory_rewrites_structured_textasset_issue_location(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "Game_Data" / "resources.assets"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"serialized fixture")
            def fake_parser(raw, relative):
                return {
                    "status": "parsed",
                    "entries": [],
                    "issues": [{
                        "code": "UNITY_R41_JSON_SCHEMA_PENDING",
                        "path": "<container>#TextAsset:1/localization.json",
                    }],
                    "objects_seen": 1,
                    "textassets_seen": 1,
                    "surface_objects_seen": 0,
                }
            report = scan(root, unitypy_parser=fake_parser)
            issue = next(row for row in report["issues"] if row["code"] == "UNITY_R41_JSON_SCHEMA_PENDING")
            self.assertEqual(issue["path"], "Game_Data/resources.assets")
            self.assertEqual(
                issue["source_location"],
                "Game_Data/resources.assets#TextAsset:1/localization.json",
            )
            self.assertFalse(report["complete"])

    def test_report_schema_is_stable(self):
        self.assertEqual(SCHEMA, "ia-unity-r41-structured-readers-v1")


if __name__ == "__main__":
    unittest.main()
