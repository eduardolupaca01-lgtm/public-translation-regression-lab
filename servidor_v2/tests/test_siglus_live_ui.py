from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"


class SiglusLiveUiTests(unittest.TestCase):
    def test_selbtn_uses_only_the_visible_native_option_field(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        signatures = (NATIVE / "signature.h").read_text(encoding="utf-8")
        bridge = (NATIVE / "pipe_bridge.h").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")

        self.assertIn("CaptureSelectionItemCtor", hook)
        self.assertIn("CaptureSelectionItemCopyCtor", hook)
        self.assertIn("CaptureMsvcWStringAssign", hook)
        self.assertIn("InstallSelectionItemHooks(ranges);", hook)
        self.assertIn("HasSelectionText(original)", hook)
        self.assertIn("FindSelectionHookTargets", signatures)
        self.assertIn("FindUniquePattern", signatures)
        self.assertIn("IMAGE_SCN_MEM_EXECUTE", hook)

        self.assertIn("base + 0x290", hook)
        self.assertNotIn("base + 0x260", hook)
        self.assertNotIn("base + 0x278", hook)

        self.assertIn("std::find_if", bridge)
        self.assertIn("request.priority", bridge)
        self.assertIn("queue_.insert(insert_at", bridge)
        self.assertNotIn("queue_.push_front", bridge)

        self.assertIn("SetStatusOverlaySelectionCounters", panel)
        self.assertIn("SELBTN EN VIVO:", panel)
        self.assertIn("SELBTN_RUNTIME_HOOKS_READY", hook)

    def test_choice_translation_replaces_the_existing_field_and_waits_for_deduplicated_requests(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("MsvcWString32* __fastcall CaptureMsvcWStringAssign(")
        end = hook.index("\nvoid InstallSelectionItemHooks(", start)
        assign = hook[start:end]

        self.assertIn("HasSelectionText(original)", assign)
        self.assertIn("g_live.SubmitPriority", assign)
        self.assertIn("ready = WaitForSelectionItemTranslation(original, translated, 3000)", assign)
        self.assertNotIn("if (g_live.SubmitPriority", assign)
        self.assertIn("g_original_msvc_wstring_assign_substr(self, translated_source.get(), 0, -1)", assign)
        self.assertIn("g_original_msvc_wstring_assign_substr(self, source, start, count)", assign)
        self.assertNotIn("CreateWindow", assign)
        self.assertNotIn("DrawText", assign)

    def test_launcher_does_not_pretranslate_or_patch_scene_pcks(self):
        launcher = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = launcher[launcher.index("int wmain("):]

        self.assertNotIn("RunSiglusPrelaunch(", main)
        self.assertNotIn("patch_scene_pcks=True", main)
        self.assertIn("RestoreScenePackBackups(worker, engine, patch_root)", main)
        self.assertIn("CreateProcessW(", main)
        self.assertIn("WaitForSingleObject(process_info.hProcess, INFINITE)", main)

    def test_live_worker_starts_through_the_injected_bridge(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        bridge = (NATIVE / "pipe_bridge.h").read_text(encoding="utf-8")

        self.assertIn("g_live.Start(", hook)
        self.assertIn("CreateProcessW", bridge)
        self.assertIn("WaitForReady", bridge)

    def test_dialogue_hook_remains_asynchronous_and_nonblocking(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("void __fastcall CaptureAddMsg(")
        end = hook.index("void __fastcall CaptureTextRender(", start)
        add_msg = hook[start:end]

        self.assertIn("g_live.Submit(", add_msg)
        self.assertNotIn("WaitForSelectionItemTranslation", add_msg)
        self.assertNotIn("Sleep(", add_msg)


if __name__ == "__main__":
    unittest.main()
