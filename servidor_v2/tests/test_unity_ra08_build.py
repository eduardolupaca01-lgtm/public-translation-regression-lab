import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import build_unity_ra08 as build


class LoaderLicenseTests(unittest.TestCase):
    def test_official_license(self):
        raw=build.verified_loader_license()
        self.assertTrue(raw.startswith(b"MIT License\n"))
        self.assertIn(b"Copyright (c) 2018 Bepis",raw)

    def test_windows_checkout_newlines(self):
        raw=build.verified_loader_license()
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"LICENSE"
            p.write_bytes(raw.replace(b"\n",b"\r\n"))
            self.assertEqual(build.verified_loader_license(p),raw)

    def test_missing_or_changed_license_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"LICENSE"
            with self.assertRaisesRegex(RuntimeError,"RA08_LOADER_LICENSE_MISSING"):
                build.verified_loader_license(p)
            p.write_bytes(b"MIT License\nnot the upstream license\n")
            with self.assertRaisesRegex(RuntimeError,"RA08_LOADER_LICENSE_HASH"):
                build.verified_loader_license(p)

    def test_dependency_notice_does_not_replace_loader_license(self):
        z=io.BytesIO()
        with zipfile.ZipFile(z,"w") as f:
            f.writestr("LICENSE-dependency.txt",b"separate dependency notice")
        payload={"BepInEx/core/LICENSE-other.txt":b"other notice"}
        build.add_loader_notices(payload,z.getvalue())
        self.assertEqual(payload["BepInEx/core/RA08-BepInEx-LICENSE.txt"],build.verified_loader_license())
        self.assertEqual(payload["BepInEx/core/RA08-Upstream-LICENSE-dependency.txt"],b"separate dependency notice")
        self.assertEqual(payload["BepInEx/core/LICENSE-other.txt"],b"other notice")
        self.assertIn(b"BepInEx 5.4.23.5 (MIT)",payload["BepInEx/core/RA08-THIRD-PARTY-NOTICES.txt"])
