import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "r40"))
sys.path.insert(0, str(BASE / "r43"))
from readers import scan, _worker_extract
from surface_readers import (
    SCHEMA,
    UXML_SCHEMA,
    extract_surface_component_tree,
    parse_uxml_bytes,
)


class R44SurfaceReaderTests(unittest.TestCase):
    def test_uxml_reads_only_player_facing_attributes_for_supported_controls(self):
        document = (
            '<ui:UXML xmlns:ui="UnityEngine.UIElements">'
            '<ui:VisualElement>'
            '<ui:Label text="&lt;color=#fff&gt;Start&lt;/color&gt;" tooltip="Main title"/>'
            '<ui:Button text="Continue" tooltip="Open next screen"/>'
            '<ui:TextField label="Player name" placeholder="Enter name" value="Guest"/>'
            '<ui:DropdownField label="Quality" choices="Low,Medium,High"/>'
            '<ui:Toggle label="Enable sound"/>'
            '<ui:ProgressBar title="Loading"/>'
            '</ui:VisualElement></ui:UXML>'
        )
        result = parse_uxml_bytes(document.encode("utf-8"), "Assets/UI/Main.uxml")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["schema"], UXML_SCHEMA)
        texts = [row["text"] for row in result["entries"]]
        self.assertIn("<color=#fff>Start</color>", texts)
        self.assertIn("Continue", texts)
        self.assertIn("Open next screen", texts)
        self.assertIn("Player name", texts)
        self.assertIn("Enter name", texts)
        self.assertIn("Guest", texts)
        self.assertIn("Quality", texts)
        self.assertIn("Low", texts)
        self.assertIn("Medium", texts)
        self.assertIn("High", texts)
        self.assertIn("Enable sound", texts)
        self.assertIn("Loading", texts)
        self.assertEqual(result["surface_type_counts"]["UnityEngine.UIElements.Label"], 1)
        self.assertEqual(result["surface_type_counts"]["UnityEngine.UIElements.TextField"], 1)
        self.assertEqual(result["surface_type_text_counts"]["UnityEngine.UIElements.Button"], 1)
        self.assertTrue(all(row["source_location"].startswith("Assets/UI/Main.uxml#UXML/") for row in result["entries"]))

    def test_uxml_reads_text_nodes_and_uses_namespaced_component_identity(self):
        document = (
            '<UXML xmlns="UnityEngine.UIElements">'
            '<Label>Welcome to the game</Label>'
            '<HelpBox>Connection lost</HelpBox>'
            '</UXML>'
        )
        result = parse_uxml_bytes(document.encode(), "StreamingAssets/hud.uxml")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual([row["text"] for row in result["entries"]], ["Welcome to the game", "Connection lost"])
        self.assertTrue(all(row["component_type"].startswith("UnityEngine.UIElements.") for row in result["entries"]))
        self.assertEqual(result["entries"][0]["field"], "#text")

    def test_uxml_does_not_extract_ids_names_styles_or_binding_paths(self):
        document = (
            '<UXML xmlns="UnityEngine.UIElements">'
            '<Label name="internal-id" class="heading" text="Visible title" '
            'binding-path="model.title" style="color: red"/>'
            '<TextField name="internal-input" label="Name" binding-path="player.name"/>'
            '</UXML>'
        )
        result = parse_uxml_bytes(document.encode(), "menu.uxml")
        serialized = json.dumps(result)
        self.assertIn("Visible title", serialized)
        self.assertIn("Name", serialized)
        self.assertNotIn("internal-id", serialized)
        self.assertNotIn("internal-input", serialized)
        self.assertNotIn("model.title", serialized)
        self.assertNotIn("player.name", serialized)
        self.assertNotIn("color: red", serialized)

    def test_uxml_binding_expressions_are_reported_not_translated(self):
        document = (
            '<UXML xmlns="UnityEngine.UIElements">'
            '<Label text="{Binding greeting}"/>'
            '<Button text="Start"/>'
            '</UXML>'
        )
        result = parse_uxml_bytes(document.encode(), "binding.uxml")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual([row["text"] for row in result["entries"]], ["Start"])
        self.assertIn(
            "UNITY_R44_UXML_BINDING_EXPRESSION_PENDING",
            {row["code"] for row in result["issues"]},
        )

    def test_uxml_custom_elements_and_imgui_containers_are_explicit_gaps(self):
        document = (
            '<UXML xmlns="UnityEngine.UIElements" xmlns:custom="Game.UI">'
            '<VisualElement><IMGUIContainer/><custom:QuestLabel text="Quest"/></VisualElement>'
            '</UXML>'
        )
        result = parse_uxml_bytes(document.encode(), "custom.uxml")
        codes = {row["code"] for row in result["issues"]}
        self.assertIn("UNITY_R44_UXML_IMGUI_CONTAINER_NOT_SCANNED", codes)
        self.assertNotIn("Quest", [row["text"] for row in result["entries"]])
        self.assertEqual(result["unsupported_elements"], [])
        self.assertIn("UNITY_R44_UXML_CUSTOM_NAMESPACE_ELEMENT_PENDING", codes)
        self.assertEqual(result["custom_namespace_elements"], ["QuestLabel"])

    def test_uxml_unsupported_ui_elements_namespace_is_reported(self):
        document = (
            '<UXML xmlns="UnityEngine.UIElements">'
            '<UnknownControl text="Hidden"/>'
            '</UXML>'
        )
        result = parse_uxml_bytes(document.encode(), "unknown-control.uxml")
        self.assertIn("UNITY_R44_UXML_ELEMENT_UNSUPPORTED", {row["code"] for row in result["issues"]})
        self.assertIn("UnknownControl", result["unsupported_elements"])

    def test_uxml_rejects_dtd_entities_malformed_xml_and_wrong_root(self):
        dtd = '<!DOCTYPE x [<!ENTITY e "Hello">]><UXML><Label text="&e;"/></UXML>'
        result = parse_uxml_bytes(dtd.encode(), "dtd.uxml")
        self.assertEqual(result["issues"][0]["code"], "UNITY_R44_UXML_DTD_FORBIDDEN")
        malformed = parse_uxml_bytes(b"<UXML><Label>", "bad.uxml")
        self.assertEqual(malformed["issues"][0]["code"], "UNITY_R44_UXML_PARSE_FAILED")
        wrong_root = parse_uxml_bytes(b"<VisualTreeAsset/>", "root.uxml")
        self.assertEqual(wrong_root["state"], "pending")
        self.assertEqual(wrong_root["issues"][0]["code"], "UNITY_R44_UXML_ROOT_UNRECOGNIZED")

    def test_uxml_supports_utf16_and_rejects_invalid_encoding(self):
        document = '<UXML xmlns="UnityEngine.UIElements"><Label text="Hola"/></UXML>'
        result = parse_uxml_bytes(b"\xff\xfe" + document.encode("utf-16-le"), "utf16.uxml")
        self.assertEqual(result["state"], "parsed")
        self.assertEqual(result["entries"][0]["text"], "Hola")
        invalid = parse_uxml_bytes(b"\xff\xfe\x00", "invalid.uxml")
        self.assertEqual(invalid["issues"][0]["code"], "UNITY_R44_UXML_ENCODING_UNSUPPORTED")

    def test_uxml_size_and_element_budgets_fail_closed(self):
        oversized = parse_uxml_bytes(b"x" * (2 * 1024 * 1024 + 1), "big.uxml")
        self.assertEqual(oversized["issues"][0]["code"], "UNITY_R44_UXML_SIZE_LIMIT")
        document = b'<UXML><VisualElement><Label text="Hello"/></VisualElement></UXML>'
        with patch("surface_readers.MAX_UXML_ELEMENTS", 2):
            limited = parse_uxml_bytes(document, "many.uxml")
        self.assertIn("UNITY_R44_UXML_ELEMENT_LIMIT", {row["code"] for row in limited["issues"]})

    def test_surface_component_reader_uses_surface_allowlist_and_preserves_context(self):
        tree = {
            "m_Name": "InternalObject",
            "m_text": "TMP text",
            "m_FontAsset": "Font internal data",
            "m_Options": [{"m_Text": "Option A"}, {"m_Text": "Option B"}],
            "textId": "localization.internal.key",
        }
        entries, issues = extract_surface_component_tree(
            tree, "resources.assets", "TMPro.TextMeshProUGUI", 77,
            "surface.tmp", lambda value: (value, None) if isinstance(value, str) else (None, "not-text"),
        )
        self.assertEqual(issues, [])
        self.assertEqual([row["text"] for row in entries], ["TMP text"])
        self.assertEqual(entries[0]["field_detection"], "r44_surface_specific_allowlist")
        self.assertIn("77", entries[0]["source_location"])
        self.assertNotIn("InternalObject", json.dumps(entries))
        self.assertNotIn("Font internal", json.dumps(entries))

    def test_surface_component_reader_extracts_nested_ugui_dropdown_options(self):
        tree = {
            "m_Options": [
                {"m_Text": "Low", "m_Id": "quality.low"},
                {"m_Text": "High", "m_Id": "quality.high"},
            ],
            "m_Name": "QualityDropdown",
        }
        entries, issues = extract_surface_component_tree(
            tree, "sharedassets0.assets", "UnityEngine.UI.Dropdown", 9,
            "surface.ugui", lambda value: (value, None) if isinstance(value, str) else (None, "not-text"),
        )
        self.assertEqual(issues, [])
        self.assertEqual([row["text"] for row in entries], ["Low", "High"])
        self.assertTrue(all(row["surface_id"] == "surface.ugui" for row in entries))
        self.assertNotIn("quality.low", json.dumps(entries))

    def test_tmp_dropdown_reader_extracts_nested_option_labels(self):
        tree = {
            "m_Options": [
                {"m_Text": "Easy", "m_Id": "difficulty.easy"},
                {"m_Text": "Hard", "m_Id": "difficulty.hard"},
            ],
            "m_Name": "Difficulty",
        }
        entries, issues = extract_surface_component_tree(
            tree, "sharedassets0.assets", "TMPro.TMP_Dropdown", 21,
            "surface.tmp", lambda value: (value, None) if isinstance(value, str) else (None, "not-text"),
        )
        self.assertEqual(issues, [])
        self.assertEqual([row["text"] for row in entries], ["Easy", "Hard"])
        self.assertTrue(all(row["surface_id"] == "surface.tmp" for row in entries))
        self.assertNotIn("difficulty.easy", json.dumps(entries))

    def test_worker_uses_surface_specific_reader_for_native_types(self):
        from types import SimpleNamespace

        class FakeObject:
            def __init__(self, name, path_id, tree):
                self.type = SimpleNamespace(name=name)
                self.path_id = path_id
                self.tree = tree
            def read_typetree(self):
                return self.tree

        fake = SimpleNamespace(load=lambda raw: SimpleNamespace(objects=[
            FakeObject("TextMeshProUGUI", 1, {"m_text": "TMP text", "m_Name": "internal"}),
            FakeObject("UnityEngine.UI.Text", 2, {"m_Text": "uGUI text"}),
            FakeObject("UnityEngine.UIElements.Label", 3, {"m_Text": "Toolkit text"}),
        ]))
        with patch.dict("sys.modules", {"UnityPy": fake}):
            result = _worker_extract(b"synthetic")
        self.assertEqual(result["surface_objects_seen"], 3)
        self.assertEqual([row["text"] for row in result["entries"]], ["TMP text", "uGUI text", "Toolkit text"])
        self.assertTrue(all(row["field_detection"] == "r44_surface_specific_allowlist" for row in result["entries"]))

    def test_r40_scan_includes_uxml_outside_streamingassets_and_surface_matrix(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "Game_Data" / "Managed" / "UI" / "Main.uxml"
            target.parent.mkdir(parents=True)
            target.write_text(
                '<UXML xmlns="UnityEngine.UIElements">'
                '<VisualElement><Label text="Main menu"/>'
                '<Button text="Continue"/><DropdownField label="Quality" choices="Low,High"/></VisualElement>'
                '</UXML>',
                encoding="utf-8",
            )
            before = target.read_bytes()
            report = scan(
                root, parse_unity_objects=False,
                unity_version="6000.3.17f1", backend="mono", architecture="x64",
            )
            self.assertEqual(target.read_bytes(), before)
            self.assertTrue(report["read_only"])
            self.assertFalse(report["game_files_modified"])
            self.assertFalse(report["translation_performed"])
            self.assertFalse(report["install_allowed"])
            self.assertEqual(report["surface_reader_schema"], SCHEMA)
            self.assertEqual(report["counts"]["structured_documents"], 1)
            self.assertEqual(report["counts"]["structured_documents_parsed"], 1)
            self.assertEqual(report["counts"]["structured_entries"], 5)
            self.assertEqual(report["counts"]["surface_type_counts"]["UnityEngine.UIElements.Label"], 1)
            self.assertEqual(report["counts"]["surface_type_counts"]["UnityEngine.UIElements.Button"], 1)
            self.assertEqual(report["surface_coverage"]["profile"]["group"], "modern")
            toolkit = next(row for row in report["surface_coverage"]["surfaces"] if row["id"] == "surface.ui_toolkit")
            self.assertEqual(toolkit["reader_status"], "observed_with_text_candidates")
            roles = {row["id"]: row for row in report["surface_coverage"]["content_roles"]}
            self.assertEqual(roles["content.options"]["static_evidence_count"], 3)
            self.assertFalse(report["surface_coverage"]["coverage_complete"])


if __name__ == "__main__":
    unittest.main()
