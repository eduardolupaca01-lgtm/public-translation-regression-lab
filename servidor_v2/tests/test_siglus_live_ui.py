from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "cmd" / "servidor" / "ui_siglus_windows.go"


class SiglusLiveInstallUiTests(unittest.TestCase):
    def test_installation_writes_progress_stages_before_completion(self):
        source = UI.read_text(encoding="utf-8")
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

    def test_install_action_prewarms_scene_packages_before_success(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn("siglusWarmLiveCache(game, pkg", source)
        self.assertIn("[IA_SIGLUS_PREPARACION_PARCIAL]", source)
        self.assertIn("[IA_SIGLUS_PREPARACION_COMPLETA]", source)
        self.assertIn("La traducción LIVE seguirá atendiendo los textos restantes.", source)

    def test_success_dialog_contains_only_the_success_message(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn('iaUTF16("Se instaló correctamente.")', source)
        self.assertIn('ui.siglusProgress = "Se instaló correctamente."', source)
        self.assertIn('iaSet(ui.siglusStatus, "Se instaló correctamente.")', source)
        self.assertNotIn("Cuando elijas Nueva partida", source)


if __name__ == "__main__":
    unittest.main()
