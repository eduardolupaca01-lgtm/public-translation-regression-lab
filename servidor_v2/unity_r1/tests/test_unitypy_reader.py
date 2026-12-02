import tempfile
import unittest
import importlib.util
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from unity_e1.unitypy_reader import read_binary_asset, scan_binary_assets, _unitypy_module


class FakeTextAsset:
    type = SimpleNamespace(name="TextAsset")
    path_id = 100
    def parse_as_object(self):
        return SimpleNamespace(m_Name="UIStrings", m_Script="PLAY\nOPTIONS\nプレイ")


class FakeMonoBehaviour:
    type = SimpleNamespace(name="MonoBehaviour")
    path_id = 200
    def parse_as_dict(self):
        return {"m_Name": "DialogTable", "m_Localized": "こんにちは", "m_Description": "WELCOME", "m_CustomButtonCopy": "START GAME"}


class FakeEnvironment:
    def __init__(self):
        self.objects = [FakeTextAsset(), FakeMonoBehaviour()]


class FakeUnityPy:
    @staticmethod
    def load(path):
        return FakeEnvironment()


class UnityPyReaderTests(unittest.TestCase):
    def test_textasset_and_monobehaviour_are_read_without_saving(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sharedassets0.assets"
            path.write_bytes(b"synthetic asset fixture")
            result = read_binary_asset(path, "game", unitypy_module=FakeUnityPy)
            self.assertEqual(result["status"], "read")
            self.assertEqual(result["objects"], 2)
            texts = {row["text"] for row in result["units"]}
            self.assertIn("PLAY", texts)
            self.assertIn("OPTIONS", texts)
            self.assertIn("プレイ", texts)
            self.assertIn("こんにちは", texts)
            self.assertIn("WELCOME", texts)
            self.assertIn("START GAME", texts)
            self.assertEqual(path.read_bytes(), b"synthetic asset fixture")

    def test_scanner_reports_reader_unavailable_instead_of_false_complete(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "data.assets"
            path.write_bytes(b"synthetic")
            result = scan_binary_assets(td, "game", unitypy_module=False)
            self.assertEqual(result["status"], "reader-unavailable")
            self.assertFalse(result["complete"])
            self.assertEqual(result["counts"]["files_seen"], 1)

    def test_scanner_deduplicates_and_counts_binary_files(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "data.assets"
            path.write_bytes(b"synthetic")
            result = scan_binary_assets(td, "game", unitypy_module=FakeUnityPy)
            self.assertEqual(result["counts"]["files_read"], 1)
            self.assertGreater(result["counts"]["text_units"], 0)
            self.assertTrue(result["complete"])

    @unittest.skipUnless(importlib.util.find_spec("UnityPy"), "UnityPy optional dependency is not installed")
    def test_pinned_unitypy_dependency_imports_and_disables_native_typetree(self):
        module, helper = _unitypy_module()
        self.assertIsNotNone(module)
        self.assertIsNotNone(helper)
        self.assertIsNone(helper.read_typetree_boost)

    def test_binary_text_strings_are_not_truncated_at_old_character_limit(self):
        class LongTextAsset:
            type = SimpleNamespace(name="TextAsset")
            path_id = 301
            def parse_as_object(self):
                return SimpleNamespace(m_Name="LongCatalog", m_Script="PLAY " + ("dialogue " * 3000))
        class LongUnityPy:
            @staticmethod
            def load(_path):
                return SimpleNamespace(objects=[LongTextAsset()])
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "large.assets"
            path.write_bytes(b"synthetic asset")
            result = read_binary_asset(path, "game", unitypy_module=LongUnityPy)
            self.assertEqual(result["status"], "read")
            self.assertTrue(any(len(row["text"]) > 20000 for row in result["units"]))


if __name__ == "__main__":
    unittest.main()
