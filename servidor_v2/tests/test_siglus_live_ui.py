from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "cmd" / "servidor" / "ui_siglus_windows.go"
INSTALL = ROOT / "cmd" / "servidor" / "siglus_live_install.go"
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
            "[IA_SIGLUS_LIVE_VERIFICANDO]",
        ):
            self.assertIn(marker, source)

    def test_status_does_not_claim_runtime_hook_is_verified_before_launch(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn("[IA_SIGLUS_STATUS_FILES_OK]", source)
        self.assertIn("El hook y OPUS se confirman al iniciar SIGLUS IA.exe.", source)
        self.assertNotIn("[IA_SIGLUS_STATUS_OK] Instalación, launcher, hook y memoria local verificados.", source)

    def test_install_action_only_copies_and_verifies_without_extracting_scenes(self):
        source = UI.read_text(encoding="utf-8")
        start = source.index("func iaStartSiglus(")
        end = source.index("\nfunc iaSiglusFinish(", start)
        install_action = source[start:end]
        self.assertIn("siglusInstallLiveWithProgress(game, pkg", install_action)
        self.assertIn("siglusVerifyLiveInstallation(game, pkg)", install_action)
        self.assertNotIn("siglusWarmLiveCache", install_action)
        self.assertNotIn("siglusDetectProfile", install_action)
        self.assertNotIn("[IA_SIGLUS_PREPARACION_", install_action)
        self.assertIn("no extrae ni traduce escenas", source)
        self.assertIn("[IA_SIGLUS_PROGRESO]", install_action)

    def test_first_dialogue_wait_remains_at_game_start_not_during_install(self):
        source = UI.read_text(encoding="utf-8")
        countdown = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("primer diálogo sin traducción", source)
        self.assertIn("started + 25000", countdown)
        self.assertIn("WaitForFirstDialogueTranslation", hook)

    def test_success_dialog_contains_only_the_success_message(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn('iaUTF16("Se instaló correctamente.")', source)
        self.assertIn('ui.siglusProgress = "Se instaló correctamente."', source)
        self.assertIn('iaSet(ui.siglusStatus, "Se instaló correctamente.")', source)
        self.assertIn("Las traducciones se generarán al aparecer los textos durante el juego.", source)
        self.assertNotIn("memoria previa disponible de Scene*.pck", source)
        self.assertNotIn("Cuando elijas Nueva partida", source)


if __name__ == "__main__":
    unittest.main()
