import tempfile
import unittest
from pathlib import Path

from stage_r50 import stage


class R50StageTests(unittest.TestCase):
    def test_r50_overlay_preserves_r49_worker_and_adds_validated_resource_plan(self):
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
            overlay = (folder / "unity_ui_windows.go").read_text(encoding="utf8")
            self.assertIn("Servidor R47 — Unity R50", (folder / "ui_windows.go").read_text(encoding="utf8"))
            self.assertIn('json:"resource_plan,omitempty"', overlay)
            self.assertIn("PLAN DE LECTURA R50", overlay)
            self.assertTrue((folder / "unity_r50_resource_plan_test.go").is_file())


if __name__ == "__main__":
    unittest.main()
