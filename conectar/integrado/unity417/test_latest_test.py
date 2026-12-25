"""Neutral tests for the CI-only baseline pin adaptation."""
import hashlib
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch

import prepare_latest_test as gate


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.exe = Path(self.temp.name) / "neutral.exe"
        self.exe.write_bytes(b"neutral synthetic twenty-engine baseline")
        self.pin = hashlib.sha256(self.exe.read_bytes()).hexdigest()

    def test_correct_pinned_input(self):
        self.assertEqual(gate.verify_server(self.exe, self.pin, self.pin), self.pin)

    def test_reject_declared_old_pin(self):
        with self.assertRaisesRegex(ValueError, "DECLARED_EXE_HASH"):
            gate.verify_server(self.exe, gate.OLD_SHA, self.pin)

    def test_reject_changed_bytes(self):
        self.exe.write_bytes(b"modified bytes")
        with self.assertRaisesRegex(ValueError, "ACTUAL_EXE_HASH"):
            gate.verify_server(self.exe, self.pin, self.pin)

    def test_opus_scope_and_restore(self):
        module = ModuleType("preview")
        module.BASE_SHA = gate.OLD_SHA
        def checked_run(path, run_name):
            self.assertEqual(module.BASE_SHA, self.pin)
            self.assertEqual(Path(path).name, "test_extra.py")
            self.assertEqual(run_name, "__main__")
            raise RuntimeError("fixture translation failed")
        before = list(sys.path)
        with patch.dict(sys.modules, {"preview": module}), patch.object(gate.runpy, "run_path", side_effect=checked_run):
            with self.assertRaisesRegex(RuntimeError, "fixture translation failed"):
                gate.run_opus(self.pin)
        self.assertEqual(module.BASE_SHA, gate.OLD_SHA)
        self.assertEqual(sys.path, before)

    def wolf_fixture(self):
        # The fixture uses the same validation expression as WOLF, but
        # contains no game material or real model inputs.
        return (
            "def v30_windows_local_opus(d):\n"
            "    import hashlib\n"
            "    from pathlib import Path\n"
            "    with Path(d).open('rb') as source:\n"
            "        assert hashlib.file_digest(source,'sha256').hexdigest()==" + repr(gate.OLD_SHA) + "\n"
            "    print('neutral fixture verified')\n"
            "def run():\n"
            "    v30_windows_local_opus(" + repr(str(self.exe)) + ")\n"
            "if __name__ == '__main__': run()\n"
        )

    def test_wolf_temporary_copy_runs_and_removes_itself(self):
        f = self.exe.parent / "test_wolf417.py"
        source = self.wolf_fixture()
        f.write_text(source, encoding="utf8")
        gate.run_wolf(self.pin, f)
        self.assertEqual(f.read_text("utf8"), source)
        self.assertEqual(list(f.parent.glob(".r17-wolf-neutral-*")), [])

    def test_wolf_keeps_integrity_check_and_propagates_failure(self):
        f = self.exe.parent / "test_wolf417.py"
        source = self.wolf_fixture()
        f.write_text(source, encoding="utf8")
        self.exe.write_bytes(b"changed")
        with self.assertRaises(gate.subprocess.CalledProcessError):
            gate.run_wolf(self.pin, f)
        self.assertEqual(f.read_text("utf8"), source)
        self.assertEqual(list(f.parent.glob(".r17-wolf-neutral-*")), [])

    def test_wolf_rejects_extra_or_displaced_original_pin(self):
        source = self.wolf_fixture()
        with self.assertRaisesRegex(ValueError, "WOLF_TEST_ORIGINAL_PIN"):
            gate.retarget_wolf_source(source + "# " + gate.OLD_SHA, self.pin)
        changed = source.replace("assert hashlib.file_digest(source,'sha256').hexdigest()", 
                                 "assert str(source)")
        with self.assertRaisesRegex(ValueError, "WOLF_TEST_ORIGINAL_PIN"):
            gate.retarget_wolf_source(changed, self.pin)

    def test_refuses_unexpected_preview_pin(self):
        module = ModuleType("preview")
        module.BASE_SHA = "unknown"
        before = list(sys.path)
        with patch.dict(sys.modules, {"preview": module}):
            with self.assertRaisesRegex(ValueError, "OPUS_TEST_ORIGINAL_PIN"):
                gate.run_opus(self.pin)
        self.assertEqual(sys.path, before)
        self.assertEqual(module.BASE_SHA, "unknown")


if __name__ == "__main__":
    unittest.main()
