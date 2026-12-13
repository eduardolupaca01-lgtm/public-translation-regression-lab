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

    def test_options_and_dialogue_share_the_same_on_demand_live_pipeline(self):
        source = UI.read_text(encoding="utf-8")
        start = source.index("func iaStartSiglus(")
        end = source.index("\nfunc iaSiglusFinish(", start)
        install_action = source[start:end]
        self.assertIn("siglusInstallLiveWithProgress(game, pkg", install_action)
        self.assertNotIn("siglusWarmLiveCache(game, pkg", install_action)
        self.assertIn("No se modifican el ejecutable original, los Scene*.pck", install_action)

        launcher = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = launcher[launcher.index("int wmain("):]
        self.assertNotIn("RunSiglusPrelaunch(", launcher)
        self.assertIn("RestoreScenePackBackups(worker, engine, patch_root)", main)
        self.assertLess(
            main.index("RestoreScenePackBackups(worker, engine, patch_root)"),
            main.index("CreateProcessW("),
        )
        self.assertNotIn("IA_SIGLUS_LIVE_PATCHED_SCENES", launcher)
        self.assertNotIn("IA_SIGLUS_LIVE_PATCHED_STRINGS", launcher)

        worker = (ROOT / "worker" / "IATraductora.py").read_text(encoding="utf-8")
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
        self.assertNotIn("--siglus-live-prelaunch", worker)
        self.assertNotIn("siglusLiveFallbackUIRecords", prepare_go)
        self.assertNotIn("siglusWarmLiveCache", prepare_go)
        self.assertNotIn("prewarm_siglus_scenes", runtime)
        self.assertNotIn("run_siglus_prelaunch", runtime)
        self.assertIn("run_named_pipe_client(pipe_name, translate_one", runtime)

        self.assertNotIn("priority", bridge.lower())
        self.assertIn("queue_.push_back({static_cast<DWORD>(sequence), key});", bridge)
        self.assertIn("RecordSelectionSourceSeen", hook)
        self.assertIn("RecordSelectionTranslationDisplayed", hook)
        self.assertNotIn("TryFixedChoiceTranslation", hook)
        self.assertIn("g_live.Submit(event.sequence, ia::siglus_live::TextRole::ui", hook)
        self.assertIn("SELBTN: detectados ", panel)
        self.assertNotIn("SELBTN PCK:", panel)
        self.assertNotIn("SetStatusOverlayScenePatchCounters", hook)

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
        self.assertIn("Instalación completada. Abre SIGLUS IA.exe para probar la traducción LIVE de diálogos y opciones.", source)
        self.assertIn("El adaptador quedó instalado parcialmente. Repite la instalación desde el Servidor", source)


if __name__ == "__main__":
    unittest.main()
