from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"
WORKER = ROOT / "worker" / "IATraductora.py"


class SiglusLiveLauncherTests(unittest.TestCase):
    def test_prelaunch_worker_applies_type3_options_to_scene_pcks(self):
        source = WORKER.read_text(encoding="utf-8")
        start = source.index("def _run_siglus_live_prelaunch(")
        end = source.index("\ndef decoding_budget(", start)
        prelaunch = source[start:end]

        self.assertIn("patch_scene_pcks=True", prelaunch)
        self.assertIn("patch_root=patch_root", prelaunch)
        self.assertIn("only_kinds={3}", prelaunch)
        self.assertIn("reversible_pck_patch=1", prelaunch)
        self.assertNotIn("cache_only=1", prelaunch)

    def test_cached_translations_are_reapplied_when_no_new_model_request_is_needed(self):
        source = WORKER.read_text(encoding="utf-8")
        start = source.index("def _run_siglus_live_prelaunch(")
        end = source.index("\ndef decoding_budget(", start)
        prelaunch = source[start:end]

        self.assertIn("translated <= 0", prelaunch)
        self.assertIn("patched != translated", prelaunch)
        self.assertNotIn("pending <= 0", prelaunch)
        self.assertIn("patched_scenes <= 0", prelaunch)
        self.assertIn("IA_SIGLUS_PRELAUNCH_ALREADY_TRANSLATED", prelaunch)

    def test_prelaunch_allows_choices_already_in_spanish_without_patching(self):
        source = WORKER.read_text(encoding="utf-8")
        start = source.index("def _run_siglus_live_prelaunch(")
        end = source.index("def decoding_budget(", start)
        prelaunch = source[start:end]
        self.assertIn('choice_records = int(result.get("choice_records_total", 0))', prelaunch)
        self.assertIn("choice_records <= 0 or pending > 0", prelaunch)
        self.assertIn("IA_SIGLUS_PRELAUNCH_ALREADY_TRANSLATED", prelaunch)

    def test_launcher_prepares_pcks_before_starting_the_original_engine(self):
        source = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = source[source.index("int wmain("):]

        restore = main.index("RestoreScenePackBackups(worker, engine, patch_root)")
        prepare = main.index("RunSiglusPrelaunch(worker, cli, engine, cache_root, patch_root)")
        create = main.index("CreateProcessW(")

        self.assertLess(restore, prepare)
        self.assertLess(prepare, create)
        self.assertIn("ReadScenePatchCounters(patch_root, pck_patched_scenes, pck_patched_strings)", main)
        self.assertIn("IA_SIGLUS_LIVE_PCK_PATCHED_SCENES", main)
        self.assertIn("IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS", main)

    def test_launcher_restores_original_pcks_after_game_exit(self):
        source = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = source[source.index("int wmain("):]

        self.assertIn("RestoreScenePackBackups(worker, engine, patch_root)", main)
        wait = main.index("WaitForSingleObject(process_info.hProcess, INFINITE)")
        restored = main.index("RestoreScenePackBackups(worker, engine, patch_root)", wait)
        self.assertGreater(restored, wait)
        self.assertIn("SIGLUS_LIVE_PCK_RESTORED", main)

    def test_dialogue_addmsg_hook_remains_asynchronous(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("void __fastcall CaptureAddMsg(")
        end = hook.index("void __fastcall CaptureTextRender(", start)
        add_msg = hook[start:end]

        self.assertIn("g_live.Submit(event.sequence, role, event.text, event.length);", add_msg)
        self.assertNotIn("WaitForLiveTranslation", add_msg)
        self.assertNotIn("Sleep(", add_msg)


if __name__ == "__main__":
    unittest.main()
