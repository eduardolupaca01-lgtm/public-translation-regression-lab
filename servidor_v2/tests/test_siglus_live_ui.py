from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"
WORKER = ROOT / "worker" / "IATraductora.py"
PREPARATION = ROOT / "worker" / "siglus_live_preparation.py"


class SiglusLiveUiTests(unittest.TestCase):
    def test_prelaunch_translates_and_patches_scene_pcks_before_engine_start(self):
        worker = WORKER.read_text(encoding="utf-8")
        start = worker.index("def _run_siglus_live_prelaunch(")
        end = worker.index("\ndef decoding_budget(", start)
        prelaunch = worker[start:end]

        self.assertIn("prewarm_siglus_scenes(", prelaunch)
        self.assertIn("only_kinds={3}", prelaunch)
        self.assertIn("patch_scene_pcks=True", prelaunch)
        self.assertIn("patch_root=patch_root", prelaunch)
        self.assertIn("reversible_pck_patch=1", prelaunch)
        self.assertNotIn("cache_only=1", prelaunch)
        self.assertIn("patched_scenes <= 0", prelaunch)
        self.assertIn("patched != translated", prelaunch)

    def test_pck_patch_uses_original_scene_and_verified_reversible_backups(self):
        preparation = PREPARATION.read_text(encoding="utf-8")
        patch_start = preparation.index("def _patch_scene_pck(")
        patch_end = preparation.index("\ndef _scene_map_complete(", patch_start)
        patch = preparation[patch_start:patch_end]
        restore_start = preparation.index("def restore_siglus_prelaunch(")
        restore_end = preparation.index("\ndef _safe_map_relative(", restore_start)
        restore = preparation[restore_start:restore_end]

        self.assertIn("_patch_pck_scene_data(original, partial_pck.read_bytes())", patch)
        self.assertIn('"original_sha256": scene_sha', patch)
        self.assertIn('"patched_sha256": patched_sha', patch)
        self.assertIn('entry["state"] = "applied"', patch)
        self.assertIn("_atomic_replace_bytes(scene, patched, original_mode)", patch)
        self.assertNotIn("patched != current_sha", restore)
        self.assertIn("current_sha != patched_sha", restore)
        self.assertIn("_atomic_replace_bytes(scene, backup.read_bytes(), mode)", restore)

    def test_launcher_patches_before_game_and_restores_after_exit(self):
        launcher = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = launcher[launcher.index("int wmain("):]

        restore_before = main.index("RestoreScenePackBackups(worker, engine, patch_root)")
        prepare = main.index("RunSiglusPrelaunch(worker, cli, engine, cache_root, patch_root)")
        start_game = main.index("CreateProcessW(")
        wait_game = main.index("WaitForSingleObject(process_info.hProcess, INFINITE)")
        restore_after = main.index("RestoreScenePackBackups(worker, engine, patch_root)", wait_game)

        self.assertLess(restore_before, prepare)
        self.assertLess(prepare, start_game)
        self.assertLess(start_game, wait_game)
        self.assertLess(wait_game, restore_after)
        self.assertIn("ReadScenePatchCounters(patch_root, pck_patched_scenes, pck_patched_strings)", main)
        self.assertIn("IA_SIGLUS_LIVE_PCK_PATCHED_SCENES", main)
        self.assertIn("IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS", main)
        self.assertIn("SIGLUS_LIVE_PCK_RESTORED", main)

    def test_f10_reports_the_actual_pck_option_patch_counters(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")

        self.assertIn("LoadPckPatchCounters();", hook)
        self.assertIn("SetStatusOverlayPckCounters", hook)
        self.assertIn("SELBTN PCK:", panel)
        self.assertIn("opciones preparadas", panel)

    def test_dialogue_hook_remains_live_and_nonblocking(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("void __fastcall CaptureAddMsg(")
        end = hook.index("void __fastcall CaptureTextRender(", start)
        add_msg = hook[start:end]

        self.assertIn("g_live.Submit(event.sequence, role, event.text, event.length);", add_msg)
        self.assertNotIn("WaitForLiveTranslation", add_msg)
        self.assertNotIn("Sleep(", add_msg)


if __name__ == "__main__":
    unittest.main()
