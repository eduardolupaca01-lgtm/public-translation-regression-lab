import json
import tempfile
import unittest
from pathlib import Path

from types import SimpleNamespace

from unity_e1.inventory import parse_text_resource, scan_resources
from unity_e1.unitypy_reader import read_binary_asset


class InventoryTests(unittest.TestCase):
    def test_json_explicit_catalog_and_locales(self):
        raw = json.dumps({"entries":[{"id":"menu.play","context":"menu","en":"PLAY","ja":"プレイ"}]}, ensure_ascii=False).encode()
        rows = parse_text_resource(raw, "game", "StreamingAssets/catalog.json")
        self.assertEqual({r["language"] for r in rows}, {"en", "ja"})
        self.assertEqual({r["id"] for r in rows}, {"menu.play"})

    def test_csv_and_xml(self):
        csv_rows = parse_text_resource(b"id,context,language,text\nhello,menu,en,HELLO\n", "game", "Localization.csv")
        self.assertEqual(csv_rows[0]["text"], "HELLO")
        xml_rows = parse_text_resource(b'<root><string name="menu.play" language="en">PLAY</string></root>', "game", "strings.xml")
        self.assertEqual(xml_rows[0]["text"], "PLAY")

    def test_kanji_only_japanese_text_is_detected(self):
        from unity_e1.inventory import source_language
        self.assertEqual(source_language("保存"), "ja")

    def test_key_value_and_japanese_detection(self):
        rows = parse_text_resource("menu.play=PLAY\nmenu.save=保存\n".encode(), "game", "ja/menu.properties")
        self.assertEqual([(r["language"], r["text"]) for r in rows], [("en", "PLAY"), ("ja", "保存")])

    def test_bounded_read_only_scan_skips_symlink_and_reports_binary_reader(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); loc = root / "StreamingAssets"; loc.mkdir()
            target = loc / "strings.json"; target.write_text('{"entries":[{"id":"a","language":"en","text":"PLAY"}]}')
            (loc / "bundle.assets").write_bytes(b"\x00\x01binary")
            outside = root.parent / "external-unity-e1.txt"; outside.write_text("menu.play=PLAY")
            try: (loc / "linked.txt").symlink_to(outside)
            except (OSError, NotImplementedError): pass
            before = target.read_bytes()
            report = scan_resources(root, "game-id", unitypy_module=False)
            self.assertEqual(target.read_bytes(), before)
            self.assertEqual(report["counts"]["text_units"], 1)
            self.assertEqual(report["counts"]["binary_files_seen"], 1)
            self.assertEqual(report["binary_status"], "reader-unavailable")
            self.assertFalse(report["complete"])

    def test_unity_localization_stringtable_yaml(self):
        raw = b"""MonoBehaviour:\n  m_TableCollectionName: UI\n  m_TableData:\n  - m_Id: 100\n    m_Localized: "PLAY"\n  - m_Id: 101\n    m_Localized: "OPTIONS"\n"""
        rows = parse_text_resource(raw, "game", "Localization/en/UI.asset")
        self.assertEqual([r["text"] for r in rows], ["PLAY", "OPTIONS"])
        self.assertEqual(rows[0]["context"], "UI/100")

    def test_textasset_bytes_resource_is_scanned_as_utf8(self):
        rows = parse_text_resource(b"menu.play=PLAY", "game", "StreamingAssets/dialog.bytes")
        self.assertEqual(rows[0]["text"], "PLAY")
        self.assertEqual(rows[0]["language"], "en")

    def test_utf16_localization_resources_are_decoded_with_or_without_bom(self):
        source = "menu.play=PLAY\nmenu.save=保存\n"
        with_bom = parse_text_resource(b"\xff\xfe" + source.encode("utf-16le"), "game", "Localization/ja/menu.properties")
        without_bom = parse_text_resource(source.encode("utf-16le"), "game", "Localization/ja/menu.properties")
        self.assertEqual([row["text"] for row in with_bom], ["PLAY", "保存"])
        self.assertEqual([row["text"] for row in without_bom], ["PLAY", "保存"])

    def test_textasset_utf16_and_partial_binary_scan_preserve_good_units(self):
        class FakeObject:
            def __init__(self, type_name, path_id, value=None, broken=False):
                self.type = SimpleNamespace(name=type_name)
                self.path_id = path_id
                self.value = value
                self.broken = broken
            def parse_as_object(self):
                return SimpleNamespace(m_Name="Menu", m_Script=self.value)
            def parse_as_dict(self):
                if self.broken:
                    raise ValueError("malformed typetree")
                return {"text":"PLAY"}

        class FakeUnityPy:
            @staticmethod
            def load(_path):
                return SimpleNamespace(objects=[
                    FakeObject("TextAsset", 1, b"\xff\xfe" + "menu.play=PLAY".encode("utf-16le")),
                    FakeObject("MonoBehaviour", 2, broken=True),
                    FakeObject("MonoBehaviour", 3),
                ])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            asset = root / "menu.assets"
            asset.write_bytes(b"fake-unity-binary")
            result = read_binary_asset(asset, "game", unitypy_module=FakeUnityPy)
            self.assertEqual(result["status"], "partial")
            self.assertEqual(len(result["units"]), 2)
            report = scan_resources(root, "game", unitypy_module=FakeUnityPy)
            self.assertEqual(report["counts"]["text_units"], 2)
            self.assertEqual(report["binary_status"], {"partial": 1})
            self.assertFalse(report["complete"])

    def test_inventory_scans_all_supported_files_without_default_count_ceiling(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for index in range(12):
                folder = root / f"part-{index:02d}"
                folder.mkdir()
                (folder / "strings.json").write_text(
                    json.dumps({"text": f"PLAY OPTION {index}", "language": "en"}),
                    encoding="utf-8",
                )
            report = scan_resources(root, "game", max_files=None, max_total_bytes=None, include_binary_assets=False)
            self.assertEqual(report["counts"]["files_read"], 12)
            self.assertEqual(report["counts"]["text_units"], 12)
            self.assertTrue(report["complete"])

    def test_text_resource_larger_than_old_file_limit_is_not_truncated(self):
        long_value = "A" * (2 * 1024 * 1024 + 128)
        rows = parse_text_resource(
            ("menu.long=" + long_value).encode("utf-8"),
            "game",
            "StreamingAssets/large.properties",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], long_value)

    def test_latin_ui_text_without_english_cue_is_included(self):
        from unity_e1.inventory import source_language
        self.assertEqual(source_language("The mysterious phrase"), "en")

    def test_invalid_utf8_and_malformed_json_are_ignored(self):
        self.assertEqual(parse_text_resource(b"\xff\xfe", "g", "bad.json"), [])
        self.assertEqual(parse_text_resource(b"{not-json", "g", "bad.json"), [])


if __name__ == "__main__":
    unittest.main()
