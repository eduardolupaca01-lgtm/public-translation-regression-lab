"""SoftPAL translation memory is stored beside its installed game-side worker.

Run AFTER the standard worker overlay composition. Do not share a global
cache or create files in the working-directory / temporary-directory.
"""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

WORKER=Path(__file__).resolve().parents[1]/"worker"
sys.path.insert(0,str(WORKER))
from IATraductora import TranslationMemory
from softpal_cache_runtime import _read_cache

class SoftpalLocalMemoryTests(unittest.TestCase):
    def test_translation_db_inside_same_game_ia_traductora_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            game=Path(tmp)/"My SoftPAL Copy"
            game.mkdir()
            original="A long time ago."
            spanish="Hace mucho tiempo."
            key=hashlib.sha256(("en\\0"+original).encode("utf8")).hexdigest()
            memory=TranslationMemory(game,namespace="SoftPAL")
            self.assertTrue(memory.put(key,"en",original,spanish))
            memory.close()
            expected=game/"IA Traductora"/".local"/"SoftPAL"/"cache"/"translation-memory-v2.sqlite3"
            self.assertTrue(expected.is_file(), "SQLite must be game-local")
            self.assertEqual(_read_cache(expected.parents[1]).get(original),spanish)
            self.assertFalse((game/"translation-memory-v2.sqlite3").exists())
            self.assertFalse((game/"IA Traductora"/"translation-memory-v2.sqlite3").exists())
            self.assertFalse((game/"IA Traductora"/".local"/"Rpg"/"cache"/"translation-memory-v2.sqlite3").exists())
            other=Path(tmp)/"Another SoftPAL Copy"
            other.mkdir()
            memory2=TranslationMemory(other,namespace="SoftPAL")
            self.assertIsNone(memory2.get(key,"en",original))
            memory2.close()
            self.assertTrue(expected.exists(), "another game's memory must not overwrite this one")

if __name__=="__main__":unittest.main()
