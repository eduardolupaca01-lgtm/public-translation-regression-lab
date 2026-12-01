import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from readers import (
    MAX_TEXT_CHARS,
    SCHEMA,
    InventoryError,
    _decode_text,
    _streaming_document,
    extract_component_tree,
    extract_textasset_tree,
    extract_yaml_fields,
    scan,
)

class R40ReadOnlyInventoryTests(unittest.TestCase):
    def write(self, root, relative, data):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_yaml_scene_extracts_only_explicit_text_fields_and_preserves_markup(self):
        raw = (
            b"%YAML 1.1\n"
            b"--- !u!114 &123\n"
            b"MonoBehaviour:\n"
            b"  m_Name: InternalObjectName\n"
            b"  m_Text: \"<color=#ff0000>Hola</color> {count}\\nSiguiente\"\n"
            b"  m_Tooltip: 'Pulsa ''Aceptar'' para continuar'\n"
            b"  m_Unknown: This must not be extracted\n"
            b"  m_Options:\n"
            b"  - m_Text: \"Nueva partida\"\n"
        )
        entries, issues = extract_yaml_fields(raw, "Game_Data/level0")
        self.assertEqual(issues, [])
        self.assertEqual([row["field"] for row in entries], ["m_Text", "m_Tooltip", "m_Text"])
        self.assertIn("<color=#ff0000>Hola</color> {count}\nSiguiente", entries[0]["text"])
        self.assertEqual(entries[1]["text"], "Pulsa 'Aceptar' para continuar")
        self.assertIn("object:123", entries[0]["context"])
        self.assertNotIn("InternalObjectName", json.dumps(entries))
        self.assertNotIn("This must not be extracted", json.dumps(entries))

    def test_yaml_block_scalar_is_not_guessed_or_silently_extracted(self):
        raw = b"%YAML 1.1\n--- !u!114 &7\nMonoBehaviour:\n  m_Text: |\n    Long text\n"
        entries, issues = extract_yaml_fields(raw, "x.prefab")
        self.assertEqual(entries, [])
        self.assertTrue(any(row["reason"] == "unsupported-yaml-block-scalar" for row in issues))

    def test_yaml_encoding_and_unbalanced_quoted_values_are_reported(self):
        entries, issues = extract_yaml_fields(b"\xff\xfe\x00", "x.prefab")
        self.assertEqual(entries, [])
        self.assertEqual(issues[0]["code"], "UNITY_R40_YAML_ENCODING_UNSUPPORTED")
        raw = b"%YAML 1.1\n--- !u!114 &1\n  m_Text: \"unterminated\n"
        entries, issues = extract_yaml_fields(raw, "x.prefab")
        self.assertEqual(entries, [])
        self.assertTrue(any(row["reason"] == "unsupported-yaml-escape" for row in issues))

    def test_textasset_accepts_utf8_bom_and_utf16_bom(self):
        for raw in (b"\xef\xbb\xbfHola mundo", b"\xff\xfe" + "Hola mundo".encode("utf-16-le")):
            entries, issues = extract_textasset_tree({"m_Name": "dialogue", "m_Script": raw}, "resources.assets", 42)
            self.assertEqual(issues, [])
            self.assertEqual(entries[0]["text"], "Hola mundo")
            self.assertIn("TextAsset:42/dialogue", entries[0]["context"])

    def test_textasset_binary_payload_is_not_decoded_as_text(self):
        entries, issues = extract_textasset_tree({"m_Name": "blob", "m_Script": b"\x00\xff\x01\x02"}, "resources.assets", 8)
        self.assertEqual(entries, [])
        self.assertEqual(issues[0]["reason"], "unsupported-encoding")

    def test_component_extractor_reads_known_fields_inside_dropdowns_only(self):
        tree = {
            "m_Name": "InternalName",
            "m_Options": [
                {"m_Text": "Nueva partida"},
                {"m_Text": "Continuar"},
            ],
            "m_Tooltip": "Ayuda",
            "unrelated": {"internalScriptName": "Not a declared Unity text field"},
        }
        entries, issues = extract_component_tree(tree, "sharedassets0.assets", "TMP_Dropdown", 77)
        self.assertEqual(issues, [])
        self.assertEqual([row["text"] for row in entries], ["Nueva partida", "Continuar", "Ayuda"])
        self.assertTrue(all("77" in row["context"] for row in entries))
        self.assertNotIn("InternalName", json.dumps(entries))
        self.assertNotIn("Not a declared", json.dumps(entries))

    def test_text_decoder_rejects_binary_and_accepts_short_visible_words(self):
        self.assertEqual(_decode_text("OK")[0], "OK")
        self.assertEqual(_decode_text("Sí")[0], "Sí")
        self.assertIsNone(_decode_text(b"\x00\xff")[0])
        self.assertIsNone(_decode_text("")[0])
        self.assertIsNone(_decode_text("A" * (MAX_TEXT_CHARS + 1))[0])

    def test_streamingassets_plain_text_is_extracted_and_structured_file_is_only_candidate(self):
        plain, issue = _streaming_document(b"Hola\nMundo", "StreamingAssets/dialogue.txt", ".txt")
        self.assertIsNone(issue)
        self.assertEqual(plain[1]["text"], "Hola\nMundo")
        structured, issue = _streaming_document(b'{"items":["Hola"]}', "StreamingAssets/lang.json", ".json")
        self.assertEqual(issue["code"], "UNITY_R40_STRUCTURED_SCHEMA_PENDING")
        self.assertIsNone(structured[1])
        self.assertEqual(structured[0]["state"], "structured_candidate_schema_not_selected")

    def test_scan_inventories_resources_streamingassets_bundle_and_yaml_without_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write(root, "Game_Data/StreamingAssets/readme.txt", b"Hola desde el juego")
            self.write(root, "Game_Data/StreamingAssets/localization.json", b'{"strings":["Hola"]}')
            self.write(root, "Game_Data/Resources.assets", b"serialized-resource-fixture")
            self.write(root, "Game_Data/sharedassets0.assets", b"serialized-fixture")
            self.write(root, "Game_Data/level0", b"%YAML 1.1\n--- !u!114 &10\n  m_Text: Hola escena\n")
            self.write(root, "Game_Data/aa/local.bundle", b"UnityFS" + b"\x00" * 20)
            before = {
                path.relative_to(root).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in root.rglob("*") if path.is_file()
            }
            report = scan(root, parse_unity_objects=False)
            after = {
                path.relative_to(root).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in root.rglob("*") if path.is_file()
            }
            self.assertEqual(before, after)
            self.assertEqual(report["schema"], SCHEMA)
            self.assertTrue(report["read_only"])
            self.assertFalse(report["game_files_modified"])
            self.assertFalse(report["install_allowed"])
            self.assertGreaterEqual(report["counts"]["streamingassets_files"], 2)
            self.assertGreaterEqual(report["counts"]["resources_files"], 1)
            self.assertGreaterEqual(report["counts"]["assetbundle_candidates"], 1)
            self.assertGreaterEqual(report["counts"]["text_entries"], 2)
            self.assertTrue(any(row["source_kind"] == "unity_yaml_serialized_field" for row in report["text_entries"]))

    def test_injected_unitypy_reader_is_called_only_for_binary_unity_candidates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write(root, "Game_Data/resources.assets", b"serialized fixture")
            self.write(root, "Game_Data/StreamingAssets/a.txt", b"Texto")
            calls = []
            def fake_parser(raw, relative):
                calls.append(relative)
                return {
                    "status": "parsed",
                    "objects_seen": 2,
                    "textassets_seen": 1,
                    "surface_objects_seen": 1,
                    "entries": [
                        {"source_kind": "unity_textasset", "context": "<container>#TextAsset:5", "text": "Texto del asset"},
                        {"source_kind": "unity_serialized_component", "context": "<container>#Text:6/m_Text", "text": "Texto UI"},
                    ],
                    "issues": [],
                }
            report = scan(root, parse_unity_objects=True, unitypy_parser=fake_parser)
            self.assertEqual(calls, ["Game_Data/resources.assets"])
            self.assertEqual(report["counts"]["text_entries"], 3)
            self.assertEqual(report["files"][0]["parse_state"], "parsed")

    def test_unitypy_parser_failure_is_visible_not_reported_as_empty_success(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write(root, "Game_Data/sharedassets0.assets", b"serialized fixture")
            def broken(raw, relative):
                raise RuntimeError("synthetic failure")
            report = scan(root, unitypy_parser=broken)
            self.assertFalse(report["complete"])
            self.assertTrue(any(row["code"] == "UNITY_R40_INJECTED_PARSER_FAILED" for row in report["issues"]))

    def test_symlink_is_skipped_and_root_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "game"
            root.mkdir()
            outside = Path(temp) / "outside.txt"
            outside.write_text("No leer", encoding="utf8")
            link = root / "StreamingAssets"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is unavailable on this runner")
            report = scan(root, parse_unity_objects=False)
            self.assertTrue(any(row["code"] == "UNITY_R40_LINK_SKIPPED" for row in report["issues"]))
            root_link = Path(temp) / "game-link"
            root_link.symlink_to(root, target_is_directory=True)
            with self.assertRaises(InventoryError):
                scan(root_link)

    def test_frozen_worker_uses_direct_executable_dispatch(self):
        import subprocess
        from readers import _run_unitypy
        completed = subprocess.CompletedProcess(
            args=["UnityRuntime.exe", "--unitypy-worker"],
            returncode=0,
            stdout=b'{"status":"parsed","entries":[],"issues":[]}',
            stderr=b"",
        )
        with patch.object(sys, "frozen", True, create=True):
            with patch("readers.subprocess.run", return_value=completed) as run:
                result = _run_unitypy(b"fixture", timeout=1)
        self.assertEqual(run.call_args.args[0], [sys.executable, "--unitypy-worker"])
        self.assertEqual(result["status"], "parsed")

    def test_worker_timeout_is_reported(self):
        import subprocess
        from readers import _run_unitypy
        with patch("readers.subprocess.run", side_effect=subprocess.TimeoutExpired("worker", 1)):
            result = _run_unitypy(b"fixture", timeout=1)
        self.assertEqual(result["code"], "UNITY_R40_UNITYPY_TIMEOUT")
        self.assertEqual(result["entries"], [])

    def test_worker_output_limit_is_reported(self):
        from readers import _run_unitypy
        class FakeCompleted:
            stdout = b"x" * (8 * 1024 * 1024 + 1)
        with patch("readers.subprocess.run", return_value=FakeCompleted()):
            result = _run_unitypy(b"fixture", timeout=1)
        self.assertEqual(result["code"], "UNITY_R40_WORKER_OUTPUT_LIMIT")

    def test_report_is_deterministic_and_contains_no_install_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write(root, "Game_Data/StreamingAssets/a.txt", b"Hola")
            first = scan(root, parse_unity_objects=False)
            second = scan(root, parse_unity_objects=False)
            self.assertEqual(first, second)
            self.assertFalse(first["install_allowed"])
            self.assertFalse(first["native_render_certified"])
            self.assertFalse(first["translation_performed"])
            self.assertEqual(first["coverage"]["custom_monobehaviours"], "r45_semantic_scalar_and_named_collection_allowlist_only")
            self.assertEqual(first["custom_collection_reader_schema"], "ia-unity-r45-semantic-custom-collection-reader-v1")
            self.assertEqual(first["coverage"]["runtime_generated_text"], "static_templates_only_no_live_values")
            self.assertEqual(first["surface_matrix_schema"], "ia-unity-r43-surface-coverage-diagnostics-v1")
            self.assertFalse(first["surface_coverage"]["coverage_complete"])
            json.dumps(first, ensure_ascii=False)

    def test_worker_extracts_textasset_and_known_surface_types_only(self):
        from types import SimpleNamespace
        from readers import _worker_extract
        class FakeObject:
            def __init__(self, name, path_id, tree):
                self.type = SimpleNamespace(name=name)
                self.path_id = path_id
                self.tree = tree
            def read_typetree(self):
                return self.tree
        fake_unitypy = SimpleNamespace(load=lambda raw: SimpleNamespace(objects=[
            FakeObject("TextAsset", 1, {"m_Name": "lines", "m_Script": "TextAsset dialogue"}),
            FakeObject("TextMeshProUGUI", 2, {"m_Text": "Texto visible"}),
            FakeObject("MonoBehaviour", 3, {"m_Text": "Custom component is not assumed"}),
            FakeObject("Sprite", 4, {"m_Name": "Internal sprite"}),
        ]))
        with patch.dict("sys.modules", {"UnityPy": fake_unitypy}):
            result = _worker_extract(b"synthetic container")
        self.assertEqual(result["status"], "parsed")
        self.assertEqual(result["objects_seen"], 4)
        self.assertEqual(result["textassets_seen"], 1)
        self.assertEqual(result["surface_objects_seen"], 1)
        self.assertEqual(result["surface_type_counts"]["TextMeshProUGUI"], 1)
        self.assertEqual(result["surface_type_text_counts"]["TextMeshProUGUI"], 1)
        self.assertEqual(result["custom_monobehaviours_seen"], 1)
        self.assertEqual(result["custom_monobehaviours_with_text"], 1)
        self.assertEqual(result["other_objects_skipped"], 1)
        self.assertEqual(
            [row["text"] for row in result["entries"]],
            ["TextAsset dialogue", "Texto visible", "Custom component is not assumed"],
        )
        self.assertEqual(result["entries"][2]["field_detection"], "r45_semantic_scalar_field")
        self.assertNotIn("Internal sprite", json.dumps(result))

    def test_large_serialized_container_header_is_read_without_size_misclassification(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write(root, "Game_Data/sharedassets0.assets", b"serialized fixture" + b"\x00" * 8192)
            def fake_parser(raw, relative):
                return {"status": "parsed", "entries": [], "issues": [], "objects_seen": 0}
            report = scan(root, unitypy_parser=fake_parser)
            self.assertEqual(report["files"][0]["parse_state"], "parsed")
            self.assertFalse(any(row["code"] == "UNITY_R40_FILE_SIZE_OR_TYPE" for row in report["issues"]))

    def test_structured_streamingassets_and_disabled_unitypy_are_not_reported_complete(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write(root, "Game_Data/StreamingAssets/lang.json", b'{"strings":["Hola"]}')
            self.write(root, "Game_Data/resources.assets", b"serialized fixture")
            report = scan(root, parse_unity_objects=False)
            self.assertFalse(report["complete"])
            codes = {row["code"] for row in report["issues"]}
            self.assertIn("UNITY_R41_JSON_SCHEMA_PENDING", codes)
            self.assertIn("UNITY_R40_UNITYPY_PARSE_DISABLED", codes)
            self.assertFalse(report["coverage"]["all_game_text_covered"])
            self.assertEqual(report["coverage"]["custom_monobehaviours"], "r45_semantic_scalar_and_named_collection_allowlist_only")

    def test_unitypy_container_budget_is_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write(root, "Game_Data/sharedassets0.assets", b"first serialized fixture")
            self.write(root, "Game_Data/sharedassets1.assets", b"second serialized fixture")
            calls = []
            def fake_parser(raw, relative):
                calls.append(relative)
                return {"status": "parsed", "entries": [], "issues": [], "objects_seen": 0}
            with patch("readers.MAX_UNITYPY_CONTAINERS", 1):
                report = scan(root, unitypy_parser=fake_parser)
            self.assertEqual(len(calls), 1)
            self.assertEqual(report["counts"]["unitypy_containers_attempted"], 1)
            self.assertIn("UNITY_R40_UNITYPY_CONTAINER_BUDGET_LIMIT", {row["code"] for row in report["issues"]})
            self.assertFalse(report["complete"])

    def test_global_text_budget_is_reported_without_partial_success(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write(root, "Game_Data/StreamingAssets/dialogue.txt", b"Hola")
            with patch("readers.MAX_TOTAL_TEXT_CHARS", 3):
                report = scan(root, parse_unity_objects=False)
            self.assertEqual(report["counts"]["text_entries"], 0)
            self.assertIn("UNITY_R40_TOTAL_TEXT_BUDGET_LIMIT", {row["code"] for row in report["issues"]})
            self.assertFalse(report["complete"])

    def test_unitypy_worker_is_a_separate_cli_mode(self):
        import readers
        self.assertTrue(callable(readers._worker_main))

if __name__ == "__main__":
    unittest.main()
