import tempfile
import unittest
from pathlib import Path

from stage_r49 import remove_test, stage


class R49StageTests(unittest.TestCase):

    def test_removing_obsolete_test_prunes_only_unused_file_imports(self):
        source = '''package main
import (
    "os"
    "path/filepath"
    "strings"
    "testing"
    "time"
)
func TestObsolete(t *testing.T) {
    _ = os.Getpid()
    _ = filepath.Base("Game.exe")
    _ = time.Now()
}
func TestKept(t *testing.T) {
    _ = strings.TrimSpace(" ok ")
    _ = testing.Short()
}
'''
        result = remove_test(source, "TestObsolete")
        self.assertNotIn('"os"', result)
        self.assertNotIn('"path/filepath"', result)
        self.assertNotIn('"time"', result)
        self.assertIn('"strings"', result)
        self.assertIn('"testing"', result)
        self.assertIn("func TestKept(", result)

    def test_removing_obsolete_test_prunes_single_line_imports(self):
        source = '''package main
import("os";"path/filepath";"strings";"testing";"time")
func TestObsolete(t *testing.T) {
    _ = os.Getpid()
    _ = filepath.Base("Game.exe")
    _ = time.Now()
}
func TestKept(t *testing.T) {
    _ = strings.TrimSpace(" ok ")
    _ = testing.Short()
}
'''
        result = remove_test(source, "TestObsolete")
        self.assertNotIn('"os"', result)
        self.assertNotIn('"path/filepath"', result)
        self.assertNotIn('"time"', result)
        self.assertIn('"strings"', result)
        self.assertIn('"testing"', result)
        self.assertIn("func TestKept(", result)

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
            ui_tests = (folder / "unity_ui_windows_test.go").read_text(encoding="utf8")
            self.assertNotIn('"os"', ui_tests)
            self.assertNotIn('"path/filepath"', ui_tests)
            self.assertIn('"time"', ui_tests)
            pilot_tests = (folder / "pilot_ui_windows_test.go").read_text(encoding="utf8")
            self.assertNotIn('"time"', pilot_tests)
            self.assertIn('"time"', ui_tests)


if __name__ == "__main__":
    unittest.main()
