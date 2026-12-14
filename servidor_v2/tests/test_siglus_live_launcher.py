from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"


class SiglusLiveLauncherTests(unittest.TestCase):
    def test_launcher_restores_old_pck_backups_but_never_prepatches_choices(self):
        source = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = source[source.index("int wmain("):]

        self.assertNotIn("RunSiglusPrelaunch(", main)
        self.assertNotIn("SIGLUS_LIVE_PRELAUNCH_PREPARING_OPTIONS", main)
        self.assertIn("RestoreScenePackBackups(worker, engine, patch_root)", main)
        self.assertIn("IA_SIGLUS_LIVE_WORKER", main)
        self.assertIn("IA_SIGLUS_LIVE_CACHE", main)
        self.assertIn("CREATE_SUSPENDED", main)
        self.assertIn("CreateProcessW(", main)
        wait = main.index("WaitForSingleObject(process_info.hProcess, INFINITE)")
        restore_after = main.index("RestoreScenePackBackups(worker, engine, patch_root)", wait)
        self.assertGreater(restore_after, wait)

    def test_selection_item_hooks_are_live_and_index_preserving(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("CaptureMsvcWStringAssign", hook)
        self.assertIn("g_selection_item_text_slots", hook)
        self.assertIn("g_original_msvc_wstring_assign_substr(", hook)
        self.assertIn("translated_source.get(), 0, -1", hook)
        self.assertIn("RegisterSelectionItemTextSlots(self)", hook)
        self.assertIn("UnregisterSelectionItemTextSlots(self)", hook)
        self.assertIn("base + 0x290", hook)
        self.assertNotIn("base + 0x260", hook)
        self.assertNotIn("base + 0x278", hook)

    def test_dialogue_addmsg_hook_remains_asynchronous(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("void __fastcall CaptureAddMsg(")
        end = hook.index("void __fastcall CaptureTextRender(", start)
        add_msg = hook[start:end]

        self.assertIn("g_live.Submit(", add_msg)
        self.assertNotIn("WaitForSelectionItemTranslation", add_msg)
        self.assertNotIn("Sleep(", add_msg)


if __name__ == "__main__":
    unittest.main()
