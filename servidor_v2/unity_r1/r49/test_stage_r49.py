import tempfile
import unittest
from pathlib import Path

from stage_r49 import stage


class R49StageTests(unittest.TestCase):
    def test_disposable_overlay_and_preserved_worker(self):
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
            self.assertIn('"BUTTON", "Estado de IA Traductora"', overlay)
            self.assertNotIn("func iaUnitySelect(", overlay)
            flow = (folder / "unity_r49_flow_windows.go").read_text(encoding="utf8")
            selection = flow.split("func iaUnitySelect(", 1)[1].split("func iaUnityStart(", 1)[0]
            self.assertNotIn("iaUnityInventoryAction", selection)
            self.assertNotIn("iaUnityStart(", flow.split("func iaPilotFinish(", 1)[1])
            self.assertIn('iaUnityPilotAction("status",game,"")', flow)


if __name__ == "__main__":
    unittest.main()
