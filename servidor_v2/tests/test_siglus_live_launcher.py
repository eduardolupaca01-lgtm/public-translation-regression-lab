from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"
WORKER = ROOT / "worker" / "IATraductora.py"


class SiglusLiveLauncherTests(unittest.TestCase):
    def test_launcher_does_not_pretranslate_or_patch_scene_pcks(self):
        launcher = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = launcher[launcher.index("int wmain("):]
        self.assertNotIn("RunSiglusPrelaunch", launcher)
        self.assertNotIn("ReadScenePatchCounters", launcher)
        self.assertNotIn("IA_SIGLUS_LIVE_PCK_PATCHED_SCENES", launcher)
        self.assertNotIn("SIGLUS_LIVE_PRELAUNCH_PREPARING_OPTIONS", launcher)
        self.assertIn("IA_SIGLUS_LIVE_CLI", launcher)
        self.assertIn("IA_SIGLUS_LIVE_GAME_ENGINE", launcher)
        self.assertIn("RestoreScenePackBackups(worker, engine, patch_root)", main)
        wait_game = main.index("WaitForSingleObject(process_info.hProcess, INFINITE)")
        self.assertNotIn("RestoreScenePackBackups", main[wait_game:])

    def test_worker_receives_scene_extractor_and_game_engine_paths(self):
        bridge = (NATIVE / "pipe_bridge.h").read_text(encoding="utf-8")
        self.assertIn("IA_SIGLUS_LIVE_CLI", bridge)
        self.assertIn("IA_SIGLUS_LIVE_GAME_ENGINE", bridge)
        self.assertIn("--siglus-live-cli", bridge)
        self.assertIn("--siglus-live-engine", bridge)

        worker = WORKER.read_text(encoding="utf-8")
        self.assertNotIn("--siglus-live-prelaunch", worker)
        self.assertNotIn("_run_siglus_live_prelaunch", worker)
        live_start = worker.index("        if args.siglus_live:")
        live_end = worker.index("        if (args.siglus_live_pipe is not None", live_start)
        live = worker[live_start:live_end]
        self.assertIn("args.siglus_live_cli is None", live)
        self.assertIn("args.siglus_live_engine is None", live)
        self.assertIn("args.siglus_live_cli, args.siglus_live_engine", live)
        self.assertIn("def _run_siglus_live(pipe_name, cache_root, live_root, nonce, engine, cli, game_engine)", worker)

    def test_worker_warming_or_failure_does_not_block_original_game(self):
        launcher = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = launcher[launcher.index("int wmain("):]
        self.assertIn("if (!injected || !hook_installed)", main)
        self.assertNotIn("!worker_started_ok || !worker_is_ready", main)
        self.assertIn("SIGLUS_LIVE_WORKER_WARMING", main)
        self.assertIn("SIGLUS_LIVE_WORKER_START_FAILED", main)
        self.assertIn("CloseHandle(process_info.hProcess)", main)

        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("WorkerReadyMonitorThread", hook)
        self.assertIn("g_live.WaitReady(120000)", hook)
        self.assertNotIn("g_live.WaitReady(15000)", hook)

        go = (ROOT / "cmd" / "servidor" / "siglus_live.go").read_text(encoding="utf-8")
        self.assertIn("return s.hookInstalled", go)
        self.assertNotIn('return errors.New("IA_SIGLUS_LIVE_WORKER_NOT_READY")', go)

    def test_distribution_docs_do_not_describe_prelaunch_or_pck_patching(self):
        workflow = (ROOT.parent / ".github" / "workflows" /
                    "servidor-v2-real-ia-windows.yml").read_text(encoding="utf-8")
        readme = (NATIVE / "README.md").read_text(encoding="utf-8")
        for content in (workflow, readme):
            self.assertNotIn("preparación previa de Scene*.pck", content)
            self.assertNotIn("el prelaunch", content)
            self.assertNotIn("SELBTN PCK", content)
            self.assertIn("patch_scene_pcks=False", content)
            self.assertIn("mismo botón", content)

    def test_installer_messages_match_nonblocking_live_startup(self):
        ui = (ROOT / "cmd" / "servidor" / "ui_siglus_windows.go").read_text(encoding="utf-8")
        self.assertNotIn("Las opciones se prepararán antes de iniciar el motor", ui)
        self.assertNotIn("preparará las opciones tipo 3 y restaurará Scene*.pck al cerrar el juego", ui)
        self.assertNotIn("las opciones tipo 3 se prepararán con OPUS antes de iniciar el motor", ui)
        self.assertIn("el motor abrirá sin esperar a OPUS", ui)
        self.assertIn("las opciones, diálogos y textos visibles usarán la cola OPUS LIVE", ui)
        self.assertIn('iaUTF16("Se instaló correctamente.")', ui)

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
