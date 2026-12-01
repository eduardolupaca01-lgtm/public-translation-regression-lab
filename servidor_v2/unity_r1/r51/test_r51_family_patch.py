import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r35"))
sys.path.insert(0, str(HERE.parent / "r40"))

from catalog_discovery import install_r35_family_patch


class R51FamilyPatchTests(unittest.TestCase):
    def test_patch_uses_cross_version_catalog_summary_before_owner_diagnosis(self):
        import r35_family
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "Game_Data/StreamingAssets").mkdir(parents=True)
            with patch("readers._walk", return_value=[]), patch(
                "catalog_discovery.discover_catalogs_from_rows",
                return_value={
                    "stringtable_addresses": 3,
                    "catalogs_recognized": 1,
                    "catalog_status": "recognized-stringtables",
                },
            ):
                self.assertTrue(install_r35_family_patch())
                status, count = r35_family.catalog_summary(temp, "Game_Data")
        self.assertEqual(status, "local-json-stringtable-candidate")
        self.assertEqual(count, 3)


if __name__ == "__main__":
    unittest.main()
