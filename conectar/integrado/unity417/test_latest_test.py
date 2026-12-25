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
