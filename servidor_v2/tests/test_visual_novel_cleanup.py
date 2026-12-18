"""Regression: session withdrawn does not imply Windows EXE is deletable."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import visual_novel_probe_cleanup as cleanup


class VisualNovelCleanupTests(unittest.TestCase):
    def test_release_waits_for_all_files(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = Path(temp)/"worker.exe", Path(temp)/"worker.log"
            first.write_bytes(b"worker")
            second.write_bytes(b"log")
            with patch.object(cleanup, "_try_exclusive_open",
                              side_effect=[False, True, True, False, True, True]) as probe:
                cleanup.wait_for_file_release((first, second), timeout=1, interval=.001)
                self.assertEqual(probe.call_count, 6)
            self.assertEqual(first.read_bytes(), b"worker")
            self.assertEqual(second.read_bytes(), b"log")

    def test_permanently_busy_file_fails(self):
        with patch.object(cleanup, "_try_exclusive_open", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "IA_VISUAL_NOVEL_FILES_STILL_IN_USE:worker.exe"):
                cleanup.wait_for_file_release(("worker.exe",), timeout=.01, interval=.001)

    def test_delete_retries_without_ignoring_errors(self):
        locked = PermissionError("simulated Windows sharing violation")
        locked.winerror = 5
        real_remove = cleanup.shutil.rmtree
        with tempfile.TemporaryDirectory() as parent:
            root = Path(parent)/"fixture"
            root.mkdir()
            (root/"worker.exe").write_bytes(b"worker")
            def remove_after_retry(path):
                calls.append(path)
                if len(calls) == 1:
                    raise locked
                real_remove(path)
            calls = []
            with patch.object(cleanup.shutil, "rmtree", side_effect=remove_after_retry):
                cleanup.remove_fixture(root, timeout=1, interval=.001)
            self.assertEqual(len(calls), 2)
            self.assertFalse(root.exists())
        with patch.object(cleanup.shutil, "rmtree", side_effect=locked):
            with self.assertRaises(PermissionError):
                cleanup.remove_fixture(Path("synthetic"), timeout=.01, interval=.001)

    @unittest.skipUnless(os.name == "nt", "requires actual Windows file sharing")
    def test_real_windows_open_handle(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"worker.exe"
            path.write_bytes(b"unmodified fixture")
            with path.open("rb") as occupied:
                self.assertFalse(cleanup._try_exclusive_open(path))
                with self.assertRaisesRegex(RuntimeError, "FILES_STILL_IN_USE"):
                    cleanup.wait_for_file_release((path,), timeout=.03, interval=.01)
                timer = threading.Timer(.25, occupied.close)
                timer.start()
                try:
                    cleanup.wait_for_file_release((path,), timeout=5, interval=.05)
                    self.assertTrue(occupied.closed)
                finally:
                    timer.join()
            self.assertEqual(path.read_bytes(), b"unmodified fixture")


if __name__ == "__main__":
    unittest.main()
