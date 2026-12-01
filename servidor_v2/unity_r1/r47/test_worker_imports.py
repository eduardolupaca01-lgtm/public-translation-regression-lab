"""Mixed import graph regression for the R47 worker, without game writes."""
import subprocess
import sys
import unittest
from pathlib import Path


class R47WorkerImportTests(unittest.TestCase):
    def test_legacy_installer_and_inventory_use_distinct_modules_in_both_orders(self):
        entry = Path(__file__).resolve().with_name("entry.py")
        for order in ("installer-first", "inventory-first"):
            with self.subTest(order=order):
                proc = subprocess.run(
                    [sys.executable, "-I", str(entry), "--r47-import-check", order],
                    capture_output=True, text=True, timeout=90,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(),
                                 "UNITY_R47_WORKER_IMPORTS_PASS:" + order)


if __name__ == "__main__":
    unittest.main()
