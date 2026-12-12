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

    def test_success_dialog_contains_only_the_success_message(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn('iaUTF16("Se instaló correctamente.")', source)
        self.assertIn('ui.siglusProgress = "Se instaló correctamente."', source)
        self.assertIn('iaSet(ui.siglusStatus, "Se instaló correctamente.")', source)
        self.assertNotIn("Cuando elijas Nueva partida", source)


if __name__ == "__main__":
    unittest.main()
