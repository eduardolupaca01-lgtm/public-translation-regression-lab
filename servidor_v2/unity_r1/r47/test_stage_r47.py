"""Regression for the real R47 overlay chain (no executable launched)."""
import tempfile
import unittest
from pathlib import Path


class R47StageTests(unittest.TestCase):
    def test_real_stage_reuses_shared_copy_route_and_preserves_sources(self):
        from stage_r47 import stage, verify_copy_route
        from source_audit import verify

        source = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            worker = root / "worker.exe"
            worker.write_bytes(b"MZ" + b"W" * 4096)
            dest = root / "staged"
            stage(source, dest, worker)
            folder = dest / "cmd" / "servidor"
            verify_copy_route((folder / "ui_windows.go").read_text(encoding="utf8"))
            self.assertEqual((folder / "unity_r10_runtime.exe").read_bytes(), worker.read_bytes())
            self.assertEqual(verify(source), 318)
            self.assertEqual(verify(dest, staged=True), 315)
            overlay = (folder / "unity_ui_windows.go").read_text(encoding="utf8")
            self.assertIn('"--timeout", "45"', overlay)
            refresh = overlay.split("func iaRefreshUnity(", 1)[1].split("func iaUnitySelect(", 1)[0]
            self.assertNotIn("ui.copyBtn", refresh)

    def test_copy_route_missing_or_duplicated_is_rejected(self):
        from stage_r47 import verify_copy_route

        command = "case iaCmdCopy:\n if ui.unityActive{\n iaCopyDiagnostics(hwnd,ui.unityLogText)\n }\n case iaCmdClose:"
        verify_copy_route(command)
        for text in ("case iaCmdCopy:\ncase iaCmdClose:", command + command):
            with self.assertRaisesRegex(ValueError, "UNITY_R47_STAGED_COPY_"):
                verify_copy_route(text)


if __name__ == "__main__":
    unittest.main()
