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
            "[IA_SIGLUS_PREPARACION_INICIADA]",
            "[IA_SIGLUS_PREPARACION_COMPLETA]",
        ):
            self.assertIn(marker, source)

    def test_status_does_not_claim_runtime_hook_is_verified_before_launch(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn("[IA_SIGLUS_STATUS_FILES_OK]", source)
        self.assertIn("El hook y OPUS se confirman al iniciar SIGLUS IA.exe.", source)
        self.assertNotIn("[IA_SIGLUS_STATUS_OK] Instalación, launcher, hook y memoria local verificados.", source)

    def test_install_action_prewarms_scene_text_without_modifying_original_pcks(self):
        source = UI.read_text(encoding="utf-8")
        prepare = PREPARE.read_text(encoding="utf-8")
        start = source.index("func iaStartSiglus(")
        end = source.index("\nfunc iaSiglusFinish(", start)
        install_action = source[start:end]
        self.assertIn("siglusInstallLiveWithProgress(game, pkg", install_action)
        self.assertIn("siglusWarmLiveCache(game, pkg", install_action)
        self.assertIn("[IA_SIGLUS_PREPARACION]", install_action)
        self.assertIn("siglusLiveWarmBudget = 10 * time.Minute", prepare)
        self.assertIn("siglusLiveFallbackUIRecords", prepare)
        self.assertIn("Use something she likes", prepare)
        self.assertIn("Use something she dislikes", prepare)
        self.assertIn("Invert movement direction", prepare)
        self.assertIn("I thought my pockets were full of happiness", prepare)
        self.assertIn("That only made sense; I made no effort", prepare)
        self.assertIn("siglusTranslateMaps(ctx, worker, cacheRoot, fallbackDir", prepare)
        self.assertLess(
            prepare.index("siglusTranslateMaps(ctx, worker, cacheRoot, fallbackDir"),
            prepare.index("siglusDetectProfile(profileCtx"),
        )
        self.assertIn("siglusLiveProfileProbeBudget = 2 * time.Minute", prepare)
        self.assertIn("la memoria de las opciones ya está guardada", prepare)
        siglus = SIGLUS.read_text(encoding="utf-8")
        detector = siglus[siglus.index("func siglusDetectProfile"):
                          siglus.index("\nfunc siglusTranslateGame")]
        self.assertIn('"--const-profile", "0", "test"', detector)
        self.assertIn('args: []string{"test"}', detector)
        self.assertIn("never applies, repacks or publishes a PCK", prepare)
        self.assertNotIn("no extrae ni traduce escenas", source)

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
        self.assertIn("preparación anticipada completadas", source)
        self.assertIn("no se terminó de preparar todas las escenas", source)


if __name__ == "__main__":
    unittest.main()
