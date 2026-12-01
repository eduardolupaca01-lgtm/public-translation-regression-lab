import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "r40"))
sys.path.insert(0, str(BASE / "r43"))
from readers import scan, _worker_extract
from surface_matrix import (
    SCHEMA,
    build_surface_coverage,
    classify_component_type,
    version_family_matrix,
)


class R43SurfaceCoverageTests(unittest.TestCase):
    def test_component_type_classifier_only_assigns_unambiguous_names(self):
        self.assertEqual(classify_component_type("GUIText"), "surface.guitext")
        self.assertEqual(classify_component_type("TextMesh"), "surface.textmesh")
        self.assertEqual(classify_component_type("UnityEngine.UI.Text"), "surface.ugui")
        self.assertEqual(classify_component_type("TextMeshProUGUI"), "surface.tmp")
        self.assertEqual(classify_component_type("TMPro.TMP_Dropdown"), "surface.tmp")
        self.assertEqual(classify_component_type("UnityEngine.UIElements.TextField"), "surface.ui_toolkit")
        self.assertEqual(classify_component_type("Text"), "ambiguous")
        self.assertEqual(classify_component_type("Button"), "ambiguous")
        self.assertIsNone(classify_component_type("IMGUI"))
        self.assertIsNone(classify_component_type("MonoBehaviour"))

    def test_version_family_matrix_is_candidate_only(self):
        rows = {row["family_group"]: row for row in version_family_matrix()}
        self.assertIn("GUIText", rows["legacy"]["candidate_surfaces"])
        self.assertIn("uGUI", rows["classic"]["candidate_surfaces"])
        self.assertIn("TMP-if-present", rows["modern"]["candidate_surfaces"])
        self.assertIn("UI-Toolkit-if-present", rows["modern"]["candidate_surfaces"])
        self.assertFalse(rows["preview"]["native_certified"])
        self.assertEqual(rows["unclassified"]["candidate_surfaces"], [])

    def test_exact_profile_separates_version_candidates_from_observed_evidence(self):
        inventory = {
            "files": [{
                "path": "Game_Data/resources.assets",
                "surface_type_counts": {"TextMeshProUGUI": 2, "UnityEngine.UI.Text": 1},
                "surface_type_text_counts": {"TextMeshProUGUI": 2, "UnityEngine.UI.Text": 1},
            }],
            "text_entries": [
                {"component_type": "TextMeshProUGUI", "field": "m_Text", "text": "Start",
                 "context": "menu/start", "source_location": "resources.assets#TMP:1/m_Text"},
                {"component_type": "UnityEngine.UI.Text", "field": "m_Text", "text": "Continue",
                 "context": "menu/continue", "source_location": "resources.assets#Text:2/m_Text"},
            ],
            "issues": [],
            "dynamic_templates": [],
        }
        report = build_surface_coverage(inventory, "6000.3.17f1", "mono", "x64")
        self.assertEqual(report["schema"], SCHEMA)
        self.assertEqual(report["profile"]["group"], "modern")
        rows = {row["id"]: row for row in report["surfaces"]}
        self.assertTrue(rows["surface.tmp"]["version_candidate"])
        self.assertEqual(rows["surface.tmp"]["reader_status"], "observed_with_text_candidates")
        self.assertEqual(rows["surface.tmp"]["evidence"]["object_count"], 2)
        self.assertEqual(rows["surface.tmp"]["evidence"]["text_entries"], 1)
        self.assertEqual(rows["surface.ugui"]["reader_status"], "observed_with_text_candidates")
        self.assertFalse(rows["surface.guitext"]["version_candidate"])
        self.assertEqual(rows["surface.guitext"]["reader_status"], "not_candidate_in_version_family")
        self.assertEqual(
            rows["surface.imgui"]["reader_status"],
            "candidate_not_observable_by_serialized_object_reader",
        )
        self.assertEqual(rows["surface.tmp"]["package_presence"], "not_scanned")
        self.assertFalse(report["install_allowed"])
        self.assertFalse(report["native_render_certified"])
        self.assertFalse(report["coverage_complete"])

    def test_ambiguous_type_names_are_not_guessed_as_ugui_or_ui_toolkit(self):
        inventory = {
            "files": [{
                "surface_type_counts": {"Text": 2, "Button": 3},
                "surface_type_text_counts": {"Text": 1, "Button": 2},
            }],
            "text_entries": [
                {"component_type": "Text", "field": "m_Text", "text": "Hello"},
                {"component_type": "Button", "field": "m_Text", "text": "Start"},
            ],
            "issues": [],
        }
        report = build_surface_coverage(inventory, "2022.3.62f1", "mono", "x64")
        ambiguous = {row["component_type"]: row for row in report["ambiguous_component_types"]}
        self.assertEqual(ambiguous["Text"]["object_count"], 2)
        self.assertEqual(ambiguous["Button"]["objects_with_text"], 2)
        rows = {row["id"]: row for row in report["surfaces"]}
        self.assertEqual(rows["surface.ugui"]["evidence"]["object_count"], 0)
        self.assertEqual(rows["surface.ui_toolkit"]["evidence"]["object_count"], 0)

    def test_missing_or_partial_profile_is_reported_without_inventing_candidates(self):
        inventory = {"files": [], "text_entries": [], "issues": []}
        missing = build_surface_coverage(inventory)
        self.assertIsNone(missing["profile"])
        self.assertIsNone(missing["profile_issue"])
        self.assertTrue(all(row["version_candidate"] is None for row in missing["surfaces"]))
        self.assertTrue(all(row["reader_status"] == "profile_not_supplied" for row in missing["surfaces"]))
        partial = build_surface_coverage(inventory, unity_version="6000.3.17f1", backend="mono")
        self.assertEqual(partial["profile_issue"], "UNITY_R43_PROFILE_INPUT_INCOMPLETE")
        self.assertTrue(all(row["version_candidate"] is None for row in partial["surfaces"]))

    def test_invalid_version_profile_is_diagnostic_only(self):
        report = build_surface_coverage(
            {"files": [], "text_entries": [], "issues": []},
            "not-a-version", "mono", "x64",
        )
        self.assertEqual(report["profile_issue"], "UNITY_R43_PROFILE_INPUT_INVALID")
        self.assertIsNone(report["profile"])
        self.assertFalse(report["install_allowed"])

    def test_content_roles_are_evidence_from_metadata_not_text_guessing(self):
        entries = [
            {"context": "Game/Dialogue/Intro", "field": "m_Text", "text": "Hello"},
            {"context": "Game/Notifications/Toast", "field": "m_Message", "text": "Saved"},
            {"context": "Game/Options/Quality", "field": "m_Options", "text": "High"},
            {"context": "Game/HUD/Coins", "field": "m_Text", "text": "20"},
            {"context": "Game/Tooltips/Help", "field": "m_Tooltip", "text": "Help"},
            {"context": "Game/Subtitles/Line", "field": "m_Subtitle", "text": "Wait"},
            {"context": "Game/Choices/Confirm", "field": "m_Choice", "text": "Yes"},
            {"context": "Game/Custom/Quest", "source_kind": "unity_custom_component_candidate", "text": "Quest"},
        ]
        report = build_surface_coverage({
            "files": [], "text_entries": entries, "issues": [],
            "dynamic_templates": [{"occurrence_count": 3}],
        })
        roles = {row["id"]: row for row in report["content_roles"]}
        for role in ("content.dialogue", "content.notifications", "content.options",
                     "content.hud", "content.tooltips", "content.subtitles", "content.choices"):
            self.assertGreaterEqual(roles[role]["static_evidence_count"], 1)
            self.assertFalse(roles[role]["presentation_certified"])
        self.assertEqual(roles["content.custom_components"]["static_evidence_count"], 1)
        self.assertEqual(roles["content.dynamic_values"]["static_evidence_count"], 3)
        self.assertEqual(roles["content.menus"]["static_evidence_count"], 0)

    def test_content_roles_recognize_camel_case_custom_collection_fields(self):
        entries = [
            {"source_kind": "unity_custom_component_candidate", "field": "dialogueLines[0]", "text": "Hello"},
            {"source_kind": "unity_custom_component_candidate", "field": "notificationMessage", "text": "Saved"},
            {"source_kind": "unity_custom_component_candidate", "field": "subtitleText", "text": "Wait"},
            {"source_kind": "unity_custom_component_candidate", "field": "optionLabels[1]", "text": "Hard"},
            {"source_kind": "unity_custom_component_candidate", "field": "tooltipText", "text": "More info"},
            {"source_kind": "unity_custom_component_candidate", "field": "choiceLabels[0]", "text": "Confirm"},
        ]
        report = build_surface_coverage({
            "files": [], "text_entries": entries, "issues": [], "dynamic_templates": [],
        })
        roles = {row["id"]: row for row in report["content_roles"]}
        for role in (
            "content.dialogue", "content.notifications", "content.subtitles",
            "content.options", "content.tooltips", "content.choices",
        ):
            self.assertGreaterEqual(roles[role]["static_evidence_count"], 1)
            self.assertFalse(roles[role]["presentation_certified"])

    def test_format_coverage_and_diagnostic_summary_keep_exact_paths(self):
        inventory = {
            "files": [
                {"path": "StreamingAssets/a.tsv", "structured_state": "parsed",
                 "structured_schema": "unity-ia-tsv-v1", "structured_entries": 4},
                {"path": "StreamingAssets/b.tsv", "structured_state": "pending",
                 "structured_schema": None, "structured_entries": 0},
                {"path": "StreamingAssets/c.po", "structured_state": "parsed",
                 "structured_schema": "gnu-gettext-po-v1", "structured_entries": 2},
            ],
            "text_entries": [],
            "issues": [
                {"code": "UNITY_R42_TSV_SCHEMA_PENDING", "path": "StreamingAssets/b.tsv"},
                {"code": "UNITY_R42_TSV_SCHEMA_PENDING", "path": "StreamingAssets/other.tsv"},
                {"code": "UNITY_R40_UNITYPY_PARSE_DISABLED", "path": "Game_Data/resources.assets"},
            ],
        }
        report = build_surface_coverage(inventory)
        formats = report["format_coverage"]
        self.assertEqual(formats[".tsv"]["files"], 2)
        self.assertEqual(formats[".tsv"]["parsed"], 1)
        self.assertEqual(formats[".tsv"]["pending"], 1)
        self.assertEqual(formats[".po"]["entries"], 2)
        diagnostics = {row["code"]: row for row in report["diagnostic_summary"]}
        self.assertEqual(diagnostics["UNITY_R42_TSV_SCHEMA_PENDING"]["count"], 2)
        self.assertEqual(len(diagnostics["UNITY_R42_TSV_SCHEMA_PENDING"]["example_paths"]), 2)
        self.assertIn("UnityPy", diagnostics["UNITY_R40_UNITYPY_PARSE_DISABLED"]["message"])

    def test_worker_records_surface_type_counts_and_objects_with_text(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        class FakeObject:
            def __init__(self, name, path_id, tree):
                self.type = SimpleNamespace(name=name)
                self.path_id = path_id
                self.tree = tree
            def read_typetree(self):
                return self.tree

        fake = SimpleNamespace(load=lambda raw: SimpleNamespace(objects=[
            FakeObject("GUIText", 1, {"m_Text": "Legacy text"}),
            FakeObject("TextMesh", 2, {"m_Text": "3D text"}),
            FakeObject("UnityEngine.UI.Text", 3, {"m_Text": "uGUI text"}),
            FakeObject("TextMeshProUGUI", 4, {"m_Text": "TMP text"}),
            FakeObject("UnityEngine.UIElements.TextField", 5, {"m_Text": "Toolkit text"}),
            FakeObject("UnityEngine.UI.Button", 6, {"m_Text": "Button label"}),
            FakeObject("MonoBehaviour", 7, {"m_displayText": "Custom text"}),
            FakeObject("Sprite", 8, {"m_Name": "Internal sprite"}),
        ]))
        with patch.dict("sys.modules", {"UnityPy": fake}):
            result = _worker_extract(b"synthetic")
        self.assertEqual(result["surface_objects_seen"], 6)
        self.assertEqual(result["surface_type_counts"]["GUIText"], 1)
        self.assertEqual(result["surface_type_counts"]["TextMeshProUGUI"], 1)
        self.assertEqual(result["surface_type_text_counts"]["UnityEngine.UIElements.TextField"], 1)
        self.assertEqual(result["custom_monobehaviours_seen"], 1)
        self.assertNotIn("Internal sprite", json.dumps(result))

    def test_scan_includes_matrix_and_profile_without_modifying_fixture(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            asset = root / "Game_Data" / "resources.assets"
            asset.parent.mkdir(parents=True)
            asset.write_bytes(b"serialized fixture")
            before = asset.read_bytes()

            def fake_parser(raw, relative):
                return {
                    "status": "parsed",
                    "objects_seen": 2,
                    "textassets_seen": 0,
                    "surface_objects_seen": 1,
                    "surface_type_counts": {"TextMeshProUGUI": 1},
                    "surface_type_text_counts": {"TextMeshProUGUI": 1},
                    "entries": [{
                        "source_kind": "unity_serialized_component",
                        "component_type": "TextMeshProUGUI",
                        "field": "m_Text",
                        "context": "<container>#TMP:1/m_Text",
                        "text": "Start",
                    }],
                    "issues": [],
                }

            report = scan(
                root, unitypy_parser=fake_parser,
                unity_version="6000.3.17f1", backend="mono", architecture="x64",
            )
            self.assertEqual(asset.read_bytes(), before)
            self.assertTrue(report["read_only"])
            self.assertFalse(report["install_allowed"])
            self.assertFalse(report["native_render_certified"])
            self.assertEqual(report["counts"]["surface_type_counts"]["TextMeshProUGUI"], 1)
            self.assertEqual(report["surface_coverage"]["profile"]["group"], "modern")
            tmp = next(row for row in report["surface_coverage"]["surfaces"] if row["id"] == "surface.tmp")
            self.assertEqual(tmp["reader_status"], "observed_with_text_candidates")
            self.assertFalse(report["surface_coverage"]["coverage_complete"])

    def test_report_is_deterministic_and_json_serializable(self):
        inventory = {
            "files": [{"path": "Game_Data/resources.assets",
                       "surface_type_counts": {"TextMeshProUGUI": 1},
                       "surface_type_text_counts": {"TextMeshProUGUI": 1}}],
            "text_entries": [{"component_type": "TextMeshProUGUI", "field": "m_Text",
                              "context": "menu/start", "text": "Start"}],
            "issues": [{"code": "UNITY_R40_UNITYPY_PARSE_DISABLED", "path": "x.assets"}],
        }
        first = build_surface_coverage(inventory, "6000.3.17f1", "mono", "x64")
        second = build_surface_coverage(inventory, "6000.3.17f1", "mono", "x64")
        self.assertEqual(first, second)
        self.assertEqual(json.loads(json.dumps(first, ensure_ascii=False)), first)


if __name__ == "__main__":
    unittest.main()
