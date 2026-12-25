import unittest
from catalogs import Catalog, Entry, FormatError, Scenario, decode_locres, encode_locres


class CatalogTests(unittest.TestCase):
    def test_roundtrip_and_hashes(self):
        for version in (1, 2, 3):
            with self.subTest(version=version):
                h = 8 if version >= 2 else None
                entries = (
                    Entry("Menu", "A", h, h, 42, "Shared"),
                    Entry("Menu", "B", h, h, 43, "Shared"),
                    Entry("", "C", h, h, 44, "日本語"),
                )
                catalog = Catalog(version, entries)
                self.assertEqual(decode_locres(encode_locres(catalog)), catalog)
                new = decode_locres(encode_locres(catalog, {("Menu", "A"): "¡Sí, acción!"}))
                self.assertEqual(new.entries[0].text, "¡Sí, acción!")
                self.assertEqual(new.entries[0].source_hash, 42)
                self.assertEqual(new.entries[1:], entries[1:])

    def test_bad_catalog(self):
        with self.assertRaises(FormatError):
            decode_locres(b"not a catalogue")
        c = Catalog(3, (Entry("Menu", "A", 1, 2, 3, "Open"),))
        with self.assertRaises(FormatError):
            encode_locres(c, {("Other", "A"): "Abrir"})
        blob = encode_locres(c)
        with self.assertRaises(FormatError):
            decode_locres(blob[:-2])


class ScenarioTests(unittest.TestCase):
    def test_lossless_and_controls(self):
        source = "#N(Speaker)#V(voice_id)Hello.\r\nContinue.\tSecond.\t"
        raw = b"\xff\xfe" + source.encode("utf-16-le")
        scenario = Scenario.read(raw)
        self.assertEqual(scenario.nonempty, 2)
        self.assertEqual(scenario.write(), raw)
        out = Scenario.read(scenario.write({0: "#N(Speaker)#V(voice_id)¡Hola!\r\nContinúa."}))
        self.assertEqual(out.slots[1:], scenario.slots[1:])
        self.assertEqual(len(out.slots), len(scenario.slots))
        for bad in ("#N(Other)#V(voice_id)Hola", "#N(Speaker)Hola", "Texto\tExtra"):
            with self.assertRaises(FormatError):
                scenario.write({0: bad})
        with self.assertRaises(FormatError):
            scenario.write({2: "Not an empty slot any more"})


if __name__ == "__main__":
    unittest.main()
