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

    def electron_service(self, node_integration=True):
        game = self.game / "electron-game"
        app = game / "resources" / "app"
        app.mkdir(parents=True)
        (game / "Game.exe").write_bytes(b"MZ" + b"fixture")
        (game / "icudtl.dat").write_bytes(b"icu")
        (game / "v8_context_snapshot.bin").write_bytes(b"v8")
        (app / "package.json").write_text('{"name":"vnm-electron","main":"main.js"}', "utf-8")
        enabled = "true" if node_integration else "false"
        isolation = "false" if node_integration else "true"
        (app / "main.js").write_text(
            "const {app,BrowserWindow}=require('electron');"
            "new BrowserWindow({webPreferences:{nodeIntegration:"+enabled+
            ",contextIsolation:"+isolation+"}}).loadFile('index.html');", "utf-8")
        (app / "index.html").write_text(
            '<script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body></body>', "utf-8")
        (app / "data" / "ENGINE.js").parent.mkdir(parents=True)
        (app / "data" / "ENGINE.js").write_text(
            "window.Renderer=function(){};window.Renderer_Canvas=function(){};", "utf-8")
        (app / "data" / "SCRIPTS.js").write_text(
            "com.degica.vnm.default Component_MessageTextRenderer "
            "Component_MessageBehavior.prototype.showMessage commandShowChoice commandShowChoices", "utf-8")
        (app / "data" / "lib").mkdir(parents=True)
        (app / "data" / "lib" / "boot.js").write_text("boot", "utf-8")
        engine = game / "IA Traductora" / ".local" / "VisualNovel" / "engine"
        engine.mkdir(parents=True)
        return Service(game, engine, neural=object(), visual_novel_mode=True), game, engine

    def test_electron_resources_app_is_content_root_but_memory_stays_game_local(self):
        service, game, engine = self.electron_service()
        try:
            self.assertEqual(service.game, game.resolve())
            self.assertEqual(service.content, (game / "resources" / "app").resolve())
            self.assertEqual(service.engine, engine.resolve())
            self.assertEqual(service.memory.db.execute("PRAGMA database_list").fetchone()[2],
                str(game / "IA Traductora" / ".local" / "VisualNovel" / "cache" / "translation-memory-v2.sqlite3"))
        finally:
            service.close()

    def test_electron_without_node_integration_is_rejected(self):
        game = self.game / "electron-no-node"
        app = game / "resources" / "app"
        app.mkdir(parents=True)
        (game / "Game.exe").write_bytes(b"MZfixture")
        (game / "icudtl.dat").write_bytes(b"icu")
        (game / "v8_context_snapshot.bin").write_bytes(b"v8")
        (app / "package.json").write_text('{"name":"vnm-electron","main":"main.js"}', "utf-8")
        (app / "main.js").write_text(
            "const {app,BrowserWindow}=require('electron');"
            "new BrowserWindow({webPreferences:{nodeIntegration:false,contextIsolation:true}}).loadFile('index.html');", "utf-8")
        (app / "index.html").write_text('<script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script>', "utf-8")
        (app / "data" / "lib").mkdir(parents=True)
        (app / "data" / "lib" / "boot.js").write_text("boot", "utf-8")
        (app / "data" / "ENGINE.js").write_text("window.Renderer=function(){};window.Renderer_Canvas=function(){};", "utf-8")
        (app / "data" / "SCRIPTS.js").write_text(
            "com.degica.vnm.default Component_MessageTextRenderer "
            "Component_MessageBehavior.prototype.showMessage commandShowChoice commandShowChoices", "utf-8")
        engine = game / "IA Traductora" / ".local" / "VisualNovel" / "engine"
        engine.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "IA_VISUAL_NOVEL_ELECTRON_RENDERER_UNAVAILABLE"):
            Service(game, engine, neural=object(), visual_novel_mode=True)

    def test_linked_database_rejected(self):
        TranslationMemory(self.game, "Rpg").close()
        target = self.local / "VisualNovel" / self.db
        target.parent.mkdir()
        os.link(self.local / "Rpg" / self.db, target)
        with self.assertRaisesRegex(RuntimeError, "IA_CACHE_ARCHIVO_AJENO"):
            self.service()
