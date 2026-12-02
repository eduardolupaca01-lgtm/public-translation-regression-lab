import tempfile
import hashlib
import unittest
from pathlib import Path

from unity_e1.runtime import UnityR1Session
from unity_e1.profiles import profile_key
from unity_e1.server_adapter import SharedOpusAdapter
from unity_e1.tests.test_probe import make_pe


class FakeOpus:
    engine_id = "opus-local"
    is_local = True
    model_id = "model-e1"
    def translate(self, language, text):
        return text.replace("PLAY", "JUGAR").replace("OPTIONS", "OPCIONES")
    def validate_translation(self, language, source, translated):
        return bool(translated and translated != source)


class UnityR1FlowTests(unittest.TestCase):
    def test_legacy_session_name_remains_a_compatibility_alias(self):
        from unity_e1.runtime import UnityE1Session
        self.assertIs(UnityE1Session, UnityR1Session)

    def test_session_rejects_mismatched_opus_cache_identity(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "OPUS_MODEL_ID_MISMATCH"):
                UnityR1Session(Path(td)/"not-opened.exe", Path(td)/"cache.sqlite3",
                               SharedOpusAdapter(FakeOpus()), "wrong-model", set())

    def test_uncertified_profile_requires_explicit_reversible_pilot(self):
        with tempfile.TemporaryDirectory() as td:
            workspace=Path(td)
            root=workspace/"pilot-copy"; root.mkdir()
            original_root=workspace/"original-game"; original_root.mkdir()
            exe=root/"Pilot.exe"; make_pe(exe)
            original_exe=original_root/"Pilot.exe"; make_pe(original_exe)
            original_data=original_root/"Pilot_Data"/"Managed"; original_data.mkdir(parents=True)
            (original_data/"UnityEngine.CoreModule.dll").write_bytes(b"managed")
            wrong_root=workspace/"wrong-game"; wrong_root.mkdir()
            wrong_exe=wrong_root/"Pilot.exe"; make_pe(wrong_exe)
            with wrong_exe.open("ab") as stream: stream.write(b"different-build")
            data=root/"Pilot_Data"; (data/"Managed").mkdir(parents=True)
            (data/"Managed"/"UnityEngine.CoreModule.dll").write_bytes(b"managed")
            (root/"UnityPlayer.dll").write_bytes(b"Unity 2022.3.17f1")
            loader=root/"BepInEx"; (loader/"core").mkdir(parents=True)
            (loader/"core"/"BepInEx.dll").write_bytes(b"bepinex-core-fixture")
            (root/"winhttp.dll").write_bytes(b"doorstop-fixture")
            (loader/"UnityE1.loader.json").write_text('{"schema":"unity-e1-loader-marker-v1","loader":"bepinex","version":"5.4.23.6"}',encoding="utf-8")
            plugin=b"MZ" + (b"\0" * 510)
            blocked=UnityR1Session(exe,root/"cache-blocked.sqlite3",SharedOpusAdapter(FakeOpus()),"model-e1",set())
            try:
                self.assertEqual(blocked.profile["state"],"pilot-eligible")
                with self.assertRaisesRegex(ValueError,"PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED"):
                    blocked.install(plugin,plugin_sha256=hashlib.sha256(plugin).hexdigest())
            finally:
                blocked.close()

            wrong=UnityR1Session(exe,root/"cache-wrong-copy.sqlite3",SharedOpusAdapter(FakeOpus()),"model-e1",set(),pilot_confirmed=True,pilot_copy_confirmed=True,pilot_copy_of=wrong_root)
            try:
                self.assertFalse(wrong.pilot_copy_confirmed)
                with self.assertRaisesRegex(ValueError,"PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED"):
                    wrong.install(plugin,plugin_sha256=hashlib.sha256(plugin).hexdigest())
            finally:
                wrong.close()

            same=UnityR1Session(exe,root/"cache-same-folder.sqlite3",SharedOpusAdapter(FakeOpus()),"model-e1",set(),pilot_confirmed=True,pilot_copy_confirmed=True,pilot_copy_of=root)
            try:
                self.assertFalse(same.pilot_copy_confirmed)
            finally:
                same.close()

            pilot=UnityR1Session(exe,root/"cache-pilot.sqlite3",SharedOpusAdapter(FakeOpus()),"model-e1",set(),pilot_confirmed=True,pilot_copy_confirmed=True,pilot_copy_of=original_root)
            try:
                self.assertTrue(pilot.pilot_copy_confirmed)
                manifest=pilot.install(plugin,plugin_sha256=hashlib.sha256(plugin).hexdigest())
                self.assertEqual(manifest["certification"],"pilot")
                pilot.prepare()
                restored=pilot.restore(game_closed=True)
                self.assertTrue(restored["restored"])
            finally:
                pilot.close()

    def test_il2cpp_session_installs_only_plugin_and_restores_existing_loader(self):
        with tempfile.TemporaryDirectory() as td:
            workspace = Path(td)
            pilot_root = workspace / "pilot-copy"
            original_root = workspace / "original-game"
            pilot_root.mkdir()
            original_root.mkdir()

            exe = pilot_root / "Game.exe"
            original_exe = original_root / "Game.exe"
            make_pe(exe)
            make_pe(original_exe)

            pilot_data = pilot_root / "Game_Data" / "il2cpp_data" / "Metadata"
            original_data = original_root / "Game_Data" / "il2cpp_data" / "Metadata"
            pilot_data.mkdir(parents=True)
            original_data.mkdir(parents=True)
            (pilot_data / "global-metadata.dat").write_bytes(b"same-il2cpp-metadata")
            (original_data / "global-metadata.dat").write_bytes(b"same-il2cpp-metadata")

            (pilot_root / "GameAssembly.dll").write_bytes(b"native-game")
            (pilot_root / "UnityPlayer.dll").write_bytes(b"Unity 2022.3.17f1")
            bepinex = pilot_root / "BepInEx"
            (bepinex / "core").mkdir(parents=True)
            (bepinex / "core" / "BepInEx.Unity.IL2CPP.dll").write_bytes(b"bepinex-il2cpp-runtime")
            (bepinex / "core" / "BepInEx.Core.dll").write_bytes(b"bepinex-core")
            (bepinex / "LogOutput.log").write_text(
                "BepInEx 6.0.0-be.793 - Unity IL2CPP", encoding="utf-8"
            )
            (pilot_root / "winhttp.dll").write_bytes(b"doorstop")

            session = UnityR1Session(
                exe,
                workspace / "cache-il2cpp.sqlite3",
                SharedOpusAdapter(FakeOpus()),
                "model-e1",
                set(),
                pilot_confirmed=True,
                pilot_copy_confirmed=True,
                pilot_copy_of=original_root,
            )
            plugin = b"MZ" + (b"\0" * 510)
            plugin_path = bepinex / "plugins" / "IA Traductora" / "UnityE1.IL2CPP.dll"
            try:
                self.assertEqual(session.report["backend"], "il2cpp")
                self.assertTrue(session.pilot_copy_confirmed)
                manifest = session.install(plugin, plugin_sha256=hashlib.sha256(plugin).hexdigest())
                self.assertEqual(manifest["loader_version"], "6.0.0-be.793")
                self.assertFalse(manifest["loader_installed_by_e1"])
                self.assertTrue(plugin_path.is_file())
                restored = session.restore(game_closed=True)
                self.assertTrue(restored["restored"])
                self.assertFalse(plugin_path.exists())
                self.assertTrue((bepinex / "core" / "BepInEx.Unity.IL2CPP.dll").exists())
                self.assertTrue((bepinex / "core" / "BepInEx.Core.dll").exists())
                self.assertTrue((pilot_root / "winhttp.dll").exists())
            finally:
                session.close()

    def test_three_sections_joined_in_one_clean_session(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            exe=root/"Demo.exe"; make_pe(exe)
            data=root/"Demo_Data"; (data/"Managed").mkdir(parents=True)
            (data/"Managed"/"UnityEngine.CoreModule.dll").write_bytes(b"managed")
            (root/"UnityPlayer.dll").write_bytes(b"Unity 2022.3.17f1")
            bepinex=root/"BepInEx"
            (bepinex/"core").mkdir(parents=True)
            (bepinex/"core"/"BepInEx.dll").write_bytes(b"existing-loader")
            (root/"winhttp.dll").write_bytes(b"existing-injector")
            (bepinex/"UnityE1.loader.json").write_text('{"schema":"unity-e1-loader-marker-v1","loader":"bepinex","version":"5.4.23.6"}',encoding="utf-8")
            catalog=root/"Localization"/"en"; catalog.mkdir(parents=True)
            (catalog/"strings.csv").write_text("id,context,language,text\nmenu.play,menu,en,PLAY\nmenu.options,menu,en,OPTIONS\n",encoding="utf-8")
            from unity_e1.probe import inspect_game
            report=inspect_game(exe)
            session=UnityR1Session(exe,root/"IA Traductora"/"cache.sqlite3",SharedOpusAdapter(FakeOpus()),"model-e1",{profile_key(report)})
            plugin = b"MZ" + (b"\0" * 510)
            try:
                manifest=session.install(plugin, plugin_sha256=hashlib.sha256(plugin).hexdigest())
                self.assertEqual(manifest["schema"],"unity-e1-loader-install-v1")
                plugin_path=bepinex/"plugins"/"IA Traductora"/"UnityE1.Mono.dll"
                self.assertEqual(plugin_path.read_bytes(),plugin)
                started=session.prepare()
                self.assertTrue(started["inventory_complete"])
                self.assertEqual(started["inventory"]["text_units"],2)
                blocked=session.restore(game_closed=False)
                self.assertFalse(blocked["restored"])
                self.assertIn("UNITY_E1_GAME_MUST_BE_CLOSED", blocked["conflicts"])
                session.store.progress(session.preparation.game_id, session.preparation.plan_id, session.model_id)
                session.preparation.drain()
                line={"id":"menu.play","context":"menu","language":"en","text":"PLAY"}
                self.assertEqual(session.present(line),"JUGAR")
                unknown={"id":"scene.unknown","context":"scene-new","language":"en","text":"PLAY NOW"}
                self.assertEqual(session.present(unknown),"PLAY NOW")
                # Only the two inventoried strings are prepared. A cache miss
                # during gameplay must never enqueue an on-demand OPUS translation.
                self.assertEqual(session.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0],2)
                session.preparation.drain()
                self.assertEqual(session.present(unknown),"PLAY NOW")
                self.assertEqual(session.store.db.execute(
                    "SELECT count(*) FROM jobs WHERE source='PLAY NOW'"
                ).fetchone()[0],0)
                restored=session.restore(game_closed=True)
                self.assertTrue(restored["restored"])
                self.assertFalse(plugin_path.exists())
                self.assertTrue((bepinex/"core"/"BepInEx.dll").exists())
                self.assertTrue((bepinex/"UnityE1.loader.json").exists())
            finally:
                session.close()


if __name__ == "__main__": unittest.main()
