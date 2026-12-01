import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "r40"))
sys.path.insert(0, str(BASE / "r46"))
from diagnostic import SCHEMA, build_diagnostic


class R47DiagnosticReportTests(unittest.TestCase):
    def make_root(self, root):
        (root / "StreamingAssets").mkdir(parents=True)
        (root / "Assets" / "UI").mkdir(parents=True)
        (root / "StreamingAssets" / "strings.tsv").write_text(
            "#unity-ia-tsv-v1\nkey\tcontext\ten\tja\n"
            "greet\thud/greet\tHello {playerName}\tHola {playerName}\n",
            encoding="utf-8",
        )
        (root / "Assets" / "UI" / "Main.uxml").write_text(
            '<UXML xmlns="UnityEngine.UIElements">'
            '<VisualElement><Label text="Welcome {playerName}"/>'
            '<DropdownField label="Quality" choices="Low,Medium,High"/>'
            '</VisualElement></UXML>',
            encoding="utf-8",
        )

    def test_report_contains_inventory_surface_format_and_adapter_sections(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_root(root)
            report = build_diagnostic(
                root, unity_version="6000.3.17f1", backend="mono",
                architecture="x64", executable_name="Game.exe",
                parse_unity_objects=False,
            )
            self.assertEqual(report["schema"], SCHEMA)
            self.assertTrue(report["read_only"])
            self.assertFalse(report["translation_performed"])
            self.assertFalse(report["install_allowed"])
            self.assertFalse(report["native_render_certified"])
            self.assertFalse(report["coverage_complete"])
            self.assertEqual(report["adapter"]["decision"], "candidate_profile_only")
            self.assertEqual(report["adapter"]["route"], "diagnostic_only")
            self.assertGreaterEqual(report["counts"]["text_entries"], 4)
            self.assertGreaterEqual(report["counts"]["dynamic_template_units"], 1)
            self.assertGreaterEqual(report["counts"]["surface_text_entries"], 2)
            self.assertIn(".tsv", report["format_coverage"])
            self.assertEqual(report["format_coverage"][".tsv"]["parsed"], 1)
            surfaces = {row["id"]: row for row in report["surfaces"]}
            self.assertEqual(surfaces["surface.ui_toolkit"]["state"], "LEIBLE")
            self.assertEqual(surfaces["surface.ui_toolkit"]["translation_state"], "NO_EJECUTADA")
            self.assertEqual(surfaces["surface.ui_toolkit"]["presentation_state"], "NO_CERTIFICADA")
            self.assertEqual(report["worker"]["opus_models_status"], "NO_COMPROBADOS")

    def test_exact_profile_does_not_bypass_owner_inventory_or_payload_gates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_root(root)
            report = build_diagnostic(
                root, unity_version="2019.4.40f1", backend="mono",
                architecture="x64", executable_name="DaggerfallUnity.exe",
                parse_unity_objects=False,
            )
            self.assertEqual(report["adapter"]["decision"], "exact_profile_evidence_incomplete")
            self.assertEqual(report["adapter"]["route"], "r36-mono")
            self.assertFalse(report["adapter"]["install_allowed"])
            self.assertIn("UNITY_R46_OWNER_RECEIPT_REQUIRED", report["adapter"]["reason_codes"])

    def test_missing_and_partial_profiles_are_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "StreamingAssets").mkdir()
            missing = build_diagnostic(root, parse_unity_objects=False)
            self.assertEqual(missing["adapter"]["decision"], "profile_not_supplied")
            self.assertEqual(missing["profile_issue"], None)
            partial = build_diagnostic(
                root, unity_version="6000.3.17f1", backend="mono",
                parse_unity_objects=False,
            )
            self.assertEqual(partial["profile_issue"], "UNITY_R47_PROFILE_INPUT_INCOMPLETE")
            self.assertFalse(partial["install_allowed"])

    def test_unknown_and_preview_profiles_remain_held(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "StreamingAssets").mkdir()
            report = build_diagnostic(
                root, unity_version="7000.0.0a1", backend="mono",
                architecture="x64", executable_name="Game.exe",
                parse_unity_objects=False,
            )
            self.assertEqual(report["adapter"]["decision"], "profile_held")
            self.assertIn("UNITY_R46_VERSION_FAMILY_HELD", report["adapter"]["reason_codes"])

    def test_unsupported_format_issue_is_copied_with_exact_relative_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "Assets" / "UI" / "Broken.uxml"
            target.parent.mkdir(parents=True)
            target.write_text("<UXML><Label>", encoding="utf-8")
            report = build_diagnostic(root, parse_unity_objects=False)
            codes = {row["code"]: row for row in report["diagnostics"]}
            self.assertIn("UNITY_R44_UXML_PARSE_FAILED", codes)
            self.assertIn("Assets/UI/Broken.uxml", codes["UNITY_R44_UXML_PARSE_FAILED"]["example_paths"])

    def test_report_is_deterministic_and_json_serializable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_root(root)
            args = dict(
                unity_version="6000.3.17f1", backend="mono",
                architecture="x64", executable_name="Game.exe",
                parse_unity_objects=False,
            )
            first = build_diagnostic(root, **args)
            second = build_diagnostic(root, **args)
            self.assertEqual(first, second)
            self.assertEqual(json.loads(json.dumps(first, ensure_ascii=False)), first)

    def test_invalid_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                build_diagnostic(Path(temp) / "missing")


    def test_inventory_reader_failure_keeps_exact_profile_and_error_code(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "StreamingAssets").mkdir()
            with patch("diagnostic.scan", side_effect=RuntimeError("UNITY_R40_ROOT_UNAVAILABLE")):
                report = build_diagnostic(
                    root,
                    unity_version="2019.4.40f1",
                    backend="mono",
                    architecture="x64",
                    executable_name="DaggerfallUnity.exe",
                    parse_unity_objects=False,
                )
        self.assertFalse(report["inventory_complete"])
        self.assertEqual(report["inventory_error"], "UNITY_R40_ROOT_UNAVAILABLE")
        self.assertEqual(report["adapter"]["decision"], "exact_profile_evidence_incomplete")
        self.assertEqual(report["adapter"]["route"], "r36-mono")
        self.assertFalse(report["install_allowed"])
        self.assertIn("UNITY_R40_ROOT_UNAVAILABLE", report["diagnostic_codes"])
        self.assertEqual(report["counts"]["text_entries"], 0)

    def test_r10_inspector_dispatch_uses_a_unique_module_name(self):
        here = Path(__file__).resolve().parent
        entry_source = (here / "entry.py").read_text(encoding="utf-8")
        r10_dir = here.parent / "r10"
        self.assertIn("from r10_diagnostic import main", entry_source)
        self.assertEqual(
            (r10_dir / "r10_diagnostic.py").read_bytes(),
            (r10_dir / "diagnostic.py").read_bytes(),
        )


    def test_supported_timeout_handles_binary_reader_without_global_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_root(root)
            # Exercise the actual bounded UnityPy subprocess path.
            (root / "StreamingAssets" / "broken.bundle").write_bytes(b"UnityFS\x00broken")
            report = build_diagnostic(
                root, unity_version="2019.4.40f1", backend="mono",
                architecture="x64", executable_name="DaggerfallUnity.exe",
                worker_timeout=45, parse_unity_objects=True,
            )
        self.assertIsNone(report["inventory_error"])
        self.assertGreater(report["counts"]["files_scanned"], 0)
        self.assertGreater(report["counts"]["text_entries"], 0)
        self.assertEqual(report["adapter"]["route"], "r36-mono")
        self.assertFalse(report["install_allowed"])


if __name__ == "__main__":
    unittest.main()
