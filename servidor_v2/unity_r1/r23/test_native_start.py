import io,tempfile,unittest
from pathlib import Path
import native_start as s
from classic_data import REQUIRED

class NativeStartTests(unittest.TestCase):
    def fixture(self,root,textures=472,videos=17):
        player=root/"player"/"DaggerfallUnity.x86_64"
        (player.parent/"DaggerfallUnity_Data/StreamingAssets").mkdir(parents=True)
        player.write_bytes(b"fixture")
        assets=root/"classic";arena=assets/"ARENA2";arena.mkdir(parents=True)
        for name in set(REQUIRED)|{f"TEXTURE.{n:03d}" for n in range(textures)}|{f"ANIM{n:04d}.VID" for n in range(videos)}:
            (arena/name).write_bytes(b"data")
        return player,assets
    def test_documented_native_data_and_absolute_settings(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);player,assets=self.fixture(root)
            dest,info=s.stage_data(player,assets)
            self.assertEqual(info["textures"],472)
            self.assertEqual(info["videos"],17)
            self.assertEqual(dest,player.parent/"DaggerfallUnity_Data/StreamingAssets/GameFiles")
            self.assertFalse((assets/"ARENA2").exists())
            profiles=s.settings(player,dest,root)
            for p in profiles:
                self.assertIn("MyDaggerfallPath="+str(dest.resolve()),(p/"settings.ini").read_text())
                p.relative_to(root)
            self.assertRaises(ValueError,s.settings,player,dest,root)
    def test_publisher_data_minimum_and_existing_folder(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);player,assets=self.fixture(root,textures=471)
            self.assertRaises(ValueError,s.stage_data,player,assets)
            (assets/"ARENA2/TEXTURE.471").write_bytes(b"data")
            dest=player.parent/"DaggerfallUnity_Data/StreamingAssets/GameFiles/ARENA2"
            dest.mkdir(parents=True);(dest/"original").write_bytes(b"original")
            self.assertRaises(ValueError,s.stage_data,player,assets)
            self.assertEqual((dest/"original").read_bytes(),b"original")
    def test_independent_log_routes_and_strict_readiness(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);engine=root/"engine.log";profile=root/"Player.log"
            engine.write_text("Initialize engine version: 2019.4.40f1\n")
            r=s.signals({"engine":engine,"profile":profile},root)
            self.assertTrue(r["engine_initialized"])
            self.assertFalse(s.ready(r))
            self.assertEqual(set(r["log_bytes"]),{"engine"})
            profile.write_text("Found valid arena2 path at '"+str(root)+"'\nSetting up content readers with arena2 path\nHUD pushed to stack.\n")
            r=s.signals({"engine":engine,"profile":profile},root)
            self.assertTrue(s.ready(r));self.assertFalse(r["fatal"])
            self.assertNotIn(str(root),str(r["log_hints"]))
            profile.write_text("Found valid arena2 path at x\nSetting up content readers with arena2 path\n")
            self.assertFalse(s.ready(s.signals({"profile":profile},root)))
            profile.write_text("[Exception] DllNotFoundException\n")
            r=s.signals({"profile":profile},root)
            self.assertTrue(r["fatal"]);self.assertEqual(r["exceptions"],1)

    def test_unprefixed_texture_exception_and_stack_are_not_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);log=root/"Player.log"
            log.write_text("Found valid arena2 path at x\nSetting up content readers with arena2 path\nHUD pushed to stack.\n"
                           "UnityEngine.UnityException: Texture '' is not configured correctly to allow GetPixels\n"
                           "  at UnityEngine.Texture2D.GetPixels32 ()\n  at DaggerfallWorkshop.Game.UserInterface.HUDLarge..ctor ()\n")
            r=s.signals({"profile":log,"duplicate":log},root)
            self.assertTrue(s.ready(r))
            self.assertTrue(r["texture_read_error"]);self.assertTrue(r["fatal"])
            self.assertEqual(r["exceptions"],1)
            self.assertIn("HUDLarge",str(r["exception_stacks"]))
    def test_bounded_download_writer(self):
        stream=io.BytesIO();w=s.BoundedWriter(stream,4)
        self.assertEqual(w.write(b"abc"),3)
        self.assertRaises(ValueError,w.write,b"de")
        self.assertEqual(stream.getvalue(),b"abc")
        self.assertEqual(w.write(b"d"),1)
    def test_platform_specific_profiles(self):
        for mode,expected in (("linux-copy","True"),("windows-warp","False")):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);player,assets=self.fixture(root)
                dest,_=s.stage_data(player,assets)
                profiles=s.settings(player,dest,root,mode)
                for p in profiles:
                    self.assertIn("AccelerateUICopyTexture="+expected,(p/"settings.ini").read_text())

    def test_windows_environment_only_standard_os_values(self):
        env=s.system_environment({"SystemRoot":"C:\\Windows","USERPROFILE":"C:\\Users\\qa",
            "HOMEDRIVE":"C:","HOMEPATH":"\\Users\\qa","PROCESSOR_ARCHITECTURE":"AMD64",
            "GITHUB_TOKEN":"secret","IA_PASSWORD":"secret","SECRET_KEY":"secret"})
        self.assertEqual(set(env),{"SystemRoot","USERPROFILE","HOMEDRIVE","HOMEPATH","PROCESSOR_ARCHITECTURE"})
    def test_native_crash_diagnostics_keep_symbols_not_addresses_or_values(self):
        lines=["0x00000ABC (Mono JIT Code) DaggerfallWorkshop.GenerateDiagLog:PrintInfo (string)",
               "0x00000DEF (Mono JIT Code) DaggerfallWorkshop.DaggerfallUnity:SetupArena2Path ()",
               "0x00000001 (UnityPlayer) C:\\Users\\private\\file.dll"]
        result=s.safe_native_frames(lines)
        self.assertEqual(len(result),2)
        self.assertIn("GenerateDiagLog",result[0])
        self.assertNotIn("0x",str(result))
        self.assertNotIn("private",str(result))
        self.assertEqual(s.settings_property_names(["DFTFU 1.9.2: TerrainHeightmapPixelError | 5",
            "DFTFU 1.9.2: deviceUniqueIdentifier | confidential"]),["TerrainHeightmapPixelError","deviceUniqueIdentifier"])
        self.assertEqual(s.exit_code_hex(-1073741819),"0xC0000005")
        self.assertEqual(s.exit_code_hex(3221225477),"0xC0000005")
        self.assertIsNone(s.exit_code_hex(None))
    def test_portable_profile_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"Player.log"
            p.write_text("Using 'settings.ini' at path 'C:/QA/PortableAppdata/settings.ini'\n")
            self.assertTrue(s.signals({"profile0":p},root)["portable_settings_used"])
            p.write_text("Using 'settings.ini' at path 'C:/Users/other/settings.ini'\n")
            self.assertFalse(s.signals({"profile0":p},root)["portable_settings_used"])

if __name__=="__main__":unittest.main()

