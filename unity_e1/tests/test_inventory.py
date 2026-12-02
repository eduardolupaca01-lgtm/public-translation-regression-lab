import json
import tempfile
import unittest
from pathlib import Path

from unity_e1.inventory import parse_text_resource, scan_resources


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

    def test_invalid_utf8_and_malformed_json_are_ignored(self):
        self.assertEqual(parse_text_resource(b"\xff\xfe", "g", "bad.json"), [])
        self.assertEqual(parse_text_resource(b"{not-json", "g", "bad.json"), [])


if __name__ == "__main__":
    unittest.main()
