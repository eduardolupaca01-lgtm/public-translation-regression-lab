import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r51"))
import entry


class R52EntryTests(unittest.TestCase):
    def test_frozen_worker_r52_import_check(self):
        self.assertEqual(entry.check_r52_imports(), 0)


if __name__ == "__main__":
    unittest.main()
