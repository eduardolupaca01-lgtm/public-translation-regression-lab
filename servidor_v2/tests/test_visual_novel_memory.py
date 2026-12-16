"""Check the composed worker with distinct databases inside the same game."""
import hashlib
from pathlib import Path
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worker"))
from IATraductora import Service, TranslationMemory


class VisualNovelMemoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name).resolve()
        for rel in ("index.html", "data/ENGINE.js", "data/SCRIPTS.js",
                    "nw.dll", "node.dll", "data/lib/boot.js"):
            marker = self.game / rel
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_bytes(b"fixture")
        with (self.game / "nw.dll").open("r+b") as file:
            file.truncate(288 << 20)
        self.local = self.game / "IA Traductora" / ".local"
        self.engine = self.local / "VisualNovel" / "engine"
        self.engine.mkdir(parents=True)
        self.db = Path("cache", "translation-memory-v2.sqlite3")

    def service(self):
        return Service(self.game, self.engine, neural=object(), visual_novel_mode=True)

    def test_same_key_survives_reopen_in_independent_stores(self):
        key = hashlib.sha256(b"en\0Thank you.").hexdigest()
        args = (key, "en", "Thank you.")
        values = {"Rpg": "Gracias.", "SiglusBeta": "Muchas gracias.",
                  "VisualNovel": "Te agradezco."}
        for name, result in values.items():
            memory = self.service().memory if name == "VisualNovel" else TranslationMemory(self.game, name)
            try:
                self.assertIsNone(memory.get(*args))
                self.assertTrue(memory.put(*args, result))
                actual = Path(memory.db.execute("PRAGMA database_list").fetchone()[2])
                self.assertEqual(actual, self.local / name / self.db)
            finally:
                memory.close()
        for name, expected in values.items():
            memory = TranslationMemory(self.game, name)
            try:
                self.assertEqual(memory.get(*args), expected)
            finally:
                memory.close()

    def test_integrated_node_requires_complete_runtime(self):
        (self.game / "node.dll").unlink()
        with self.assertRaisesRegex(ValueError, "IA_VISUAL_NOVEL_PROFILE_INVALID"):
            self.service()
        for file in ("package.json","icudtl.dat","resources.pak"):
            (self.game / file).write_bytes(b"fixture")
        self.service().close()
        self.assertFalse((self.local / "Rpg").exists())

    def test_no_fallback_to_rpg(self):
        self.service().close()
        self.assertFalse((self.local / "Rpg").exists())
        with self.assertRaises(ValueError):
            Service(self.game, self.engine, neural=object(), web_mode=True, visual_novel_mode=True)
        other = self.local / "Rpg" / "engine"
        other.mkdir(parents=True)
        with self.assertRaises(ValueError):
            Service(self.game, other, neural=object(), visual_novel_mode=True)
        self.assertFalse((other.parent / "cache").exists())

    def test_linked_database_rejected(self):
        TranslationMemory(self.game, "Rpg").close()
        target = self.local / "VisualNovel" / self.db
        target.parent.mkdir()
        os.link(self.local / "Rpg" / self.db, target)
        with self.assertRaisesRegex(RuntimeError, "IA_CACHE_ARCHIVO_AJENO"):
            self.service()
