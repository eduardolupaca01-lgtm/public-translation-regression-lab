from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "cmd" / "servidor" / "ui_siglus_windows.go"
INSTALL = ROOT / "cmd" / "servidor" / "siglus_live_install.go"
PREPARE = ROOT / "cmd" / "servidor" / "siglus_live_prepare.go"
SIGLUS = ROOT / "cmd" / "servidor" / "siglus.go"
NATIVE = ROOT / "siglus_live"


class SiglusLiveInstallUiTests(unittest.TestCase):
    def test_installation_writes_progress_stages_before_completion(self):
        source = UI.read_text(encoding="utf-8")
        install = INSTALL.read_text(encoding="utf-8")
        self.assertIn("siglusInstallLiveWithProgress", source)
        self.assertIn("Verificando SiglusEngine.exe", install)
        self.assertIn("Preparando runtime OPUS", install)
        self.assertIn("Copiando launcher, hook y licencia", install)
        self.assertIn("Verificando archivos instalados", install)
        for marker in (
            "[IA_SIGLUS_INSTALACION_INICIADA]",
            "[IA_SIGLUS_PAQUETE]",
            "[IA_SIGLUS_LIVE_INSTALANDO]",
            "[IA_SIGLUS_INSTALACION_LISTA]",
        ):
            self.assertIn(marker, source)

    def test_status_does_not_claim_runtime_hook_is_verified_before_launch(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn("[IA_SIGLUS_STATUS_FILES_OK]", source)
        self.assertIn("El hook y OPUS se confirman al iniciar SIGLUS IA.exe.", source)
        self.assertNotIn("[IA_SIGLUS_STATUS_OK] Instalación, launcher, hook y memoria local verificados.", source)

    def test_options_use_reversible_type3_prelaunch_and_dialogue_remains_live(self):
        source = UI.read_text(encoding="utf-8")
        start = source.index("func iaStartSiglus(")
        end = source.index("\\nfunc iaSiglusFinish(", start)
        install_action = source[start:end]
        self.assertIn("siglusInstallLiveWithProgress(game, pkg", install_action)
        self.assertNotIn("siglusWarmLiveCache(game, pkg", install_action)
        self.assertIn("registros tipo 3 en Scene*.pck", install_action)
        self.assertIn("restaurándolas al cerrar el juego", install_action)

        launcher = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = launcher[launcher.index("int wmain("):]
        self.assertIn("RunSiglusPrelaunch(worker, cli, engine, cache_root, patch_root)", launcher)
        self.assertIn("RestoreScenePackBackups(worker, engine, patch_root)", main)
        self.assertLess(
            main.index("RestoreScenePackBackups(worker, engine, patch_root)"),
            main.index("RunSiglusPrelaunch(worker, cli, engine, cache_root, patch_root)"),
        )
        self.assertIn("SIGLUS_LIVE_PCK_RESTORED", launcher)
        self.assertIn("IA_SIGLUS_LIVE_PCK_PATCHED_SCENES", launcher)
        self.assertIn("IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS", launcher)

        worker = (ROOT / "worker" / "IATraductora.py").read_text(encoding="utf-8")
        preparation = (ROOT / "worker" / "siglus_live_preparation.py").read_text(encoding="utf-8")
        runtime = (ROOT / "worker" / "siglus_live_runtime.py").read_text(encoding="utf-8")
        bridge = (NATIVE / "pipe_bridge.h").read_text(encoding="utf-8")
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        prepare_go = (ROOT / "cmd" / "servidor" / "siglus_live_prepare.go").read_text(encoding="utf-8")

        self.assertIn("SIGLUS_CACHE_SCHEMA='siglus-v2'", worker)
        self.assertIn("legacy_cache_schema=SIGLUS_LEGACY_FIXED_UI_CACHE_SCHEMA", worker)
        self.assertIn("legacy_excluded_sources=SIGLUS_LEGACY_FIXED_UI_CACHE_SOURCES", worker)
        self.assertNotIn("_SIGLUS_FIXED_EN_UI_TRANSLATIONS", worker)
        self.assertNotIn("ui_seed_texts", worker)
        self.assertIn("--siglus-live-prelaunch", worker)
        self.assertIn("only_kinds={3}", worker)
        self.assertIn("patch_scene_pcks=True", worker)
        self.assertIn("choice_pending_total", preparation)
        self.assertNotIn("siglusLiveFallbackUIRecords", prepare_go)
        self.assertNotIn("siglusWarmLiveCache", prepare_go)
        self.assertIn("run_named_pipe_client(pipe_name, translate_one", runtime)

        self.assertNotIn("priority", bridge.lower())
        self.assertIn("queue_.push_back({static_cast<DWORD>(sequence), key});", bridge)
        self.assertIn("RecordSelectionSourceSeen", hook)
        self.assertIn("RecordSelectionTranslationDisplayed", hook)
        self.assertNotIn("TryFixedChoiceTranslation", hook)
        self.assertIn("g_live.Submit(event.sequence, ia::siglus_live::TextRole::ui", hook)
        self.assertIn("SetStatusOverlayPckCounters", hook)
        self.assertIn("SELBTN LIVE: detectados ", panel)
        self.assertIn("SELBTN PCK:", panel)

    def test_first_and_later_dialogue_never_wait_for_opus(self):
        countdown = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        capture = hook[hook.index("void __fastcall CaptureAddMsg"):
                       hook.index("void __fastcall CaptureTextRender")]
        self.assertNotIn("WaitForFirstDialogueTranslation", hook)
        self.assertNotIn("WaitForLiveTranslation", capture)
        self.assertNotIn("IsPending(", capture)
        self.assertNotIn("Sleep(", capture)
        self.assertNotIn("minimum_visible_until", countdown)
        self.assertNotIn("started + 25000", countdown)
        self.assertNotIn("WaitForFirstDialogueTranslation", countdown)

    def test_success_and_partial_preparation_are_reported_separately(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn('if result == "IA_SIGLUS_LIVE_INSTALLED_PARTIAL" {', source)
        self.assertIn('if result == "IA_SIGLUS_LIVE_INSTALLED" {', source)
        self.assertIn("Instalación completada. Abre SIGLUS IA.exe para preparar las opciones y activar la traducción LIVE de diálogos.", source)
        self.assertIn("El adaptador quedó instalado parcialmente. Repite la instalación desde el Servidor", source)


if __name__ == "__main__":
    unittest.main()
