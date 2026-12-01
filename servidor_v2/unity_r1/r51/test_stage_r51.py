import tempfile
import unittest
from pathlib import Path

from stage_r51 import stage


class R51StageTests(unittest.TestCase):
    def test_r51_overlay_preserves_frozen_worker_and_adds_compact_catalog_report(self):
        from source_audit import verify
        source = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            worker = root / "worker.exe"
            worker.write_bytes(b"MZ" + b"W" * 4096)
            dest = root / "staged"
            stage(source, dest, worker)
            folder = dest / "cmd" / "servidor"
            self.assertEqual(verify(source), 318)
            self.assertEqual(verify(dest, staged=True), 315)
            self.assertEqual((folder / "unity_r10_runtime.exe").read_bytes(), worker.read_bytes())
            main = (folder / "ui_windows.go").read_text(encoding="utf8")
            overlay = (folder / "unity_ui_windows.go").read_text(encoding="utf8")
            self.assertIn("Servidor R47 — Unity R51", main)
            self.assertIn("unityR51ResourcePlan", overlay)
            self.assertIn('json:"catalog_status"', overlay)
            self.assertIn('json:"unitypy_parsed_by_priority"', overlay)
            self.assertIn("PLAN DE LECTURA R51", overlay)
            self.assertIn("Dependencias StringTable Addressables:", overlay)
            start = overlay.index("func unityR47Report(")
            end = overlay.index("\nfunc unityR37Report(", start)
            compact = overlay[start:end]
            self.assertNotIn("SUPERFICIES Y LECTORES", compact)
            self.assertNotIn("DIAGNÓSTICOS Y MOTIVOS", compact)
            self.assertIn("Motivo del perfil: %s", compact)
            self.assertIn("[IA_UNITY_R47_INVENTARIO_NO_VERIFICADO]", compact)
            self.assertIn("inventoryComplete := inventory.InventoryComplete && !inventoryFailed", compact)
            ui_tests = (folder / "unity_ui_windows_test.go").read_text(encoding="utf8")
            self.assertIn("Motivo del perfil: no-verified-installation-interface", ui_tests)
            self.assertIn("inventario: parcial.", ui_tests)
            self.assertNotIn("Plantillas dinámicas: 1 (2 apariciones)", ui_tests)
            self.assertFalse((folder / "unity_r50_resource_plan_test.go").exists())
            self.assertTrue((folder / "unity_r51_resource_plan_test.go").is_file())


if __name__ == "__main__":
    unittest.main()
