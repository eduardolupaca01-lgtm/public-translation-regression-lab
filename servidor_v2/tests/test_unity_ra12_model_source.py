"""Portable model-source verification regression; never launch a previous EXE."""
from __future__ import annotations
import hashlib
import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from extract_ra12_verified_models import MODELS, FILES, MAGIC, SCHEMA, extract_verified_models


def make_source(path, *, incorrect_member=False, missing_license=False,
                bad_footer=False, extra_duplicate=False):
    files = {f"models/{locale}/{name}": (locale + "/" + name).encode()
             for locale in MODELS for name in FILES}
    files["IATraductora.exe"] = b"previous worker never executed"
    if missing_license:
        del files["models/opus_ja_es/OPUS_LICENSE.txt"]
    manifest = {"schema": SCHEMA, "files": {
        n: hashlib.sha256(b).hexdigest() for n, b in files.items()
    }}
    if incorrect_member:
        manifest["files"]["models/opus_en_es/model.bin"] = "0" * 64
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for n, b in files.items():
            z.writestr(n, b)
        if extra_duplicate:
            z.writestr("MODELS/opus_ja_es/model.bin", b"duplicate")
        z.writestr("manifest.json", json.dumps(manifest))
    payload = data.getvalue()
    digest = b"\x00" * 32 if bad_footer else hashlib.sha256(payload).digest()
    path.write_bytes(b"MZ test bootstrap" + payload + struct.pack("<Q32s16s", len(payload), digest, MAGIC))
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestModelSource(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.source = root / "Servidor.exe"
        self.output = root / "models"

    def extract(self, pin):
        extract_verified_models(self.source, self.output, expected_sha=pin,
                                minimum_model_size=1)

    def test_extracts_exact_models_and_licenses_only(self):
        self.extract(make_source(self.source))
        actual = {p.relative_to(self.output).as_posix()
                  for p in self.output.rglob("*") if p.is_file()}
        self.assertEqual(actual, {f"{m}/{f}" for m in MODELS for f in FILES})

    def test_outer_binary_hash(self):
        make_source(self.source)
        with self.assertRaisesRegex(RuntimeError, "EXE_HASH"):
            self.extract("0" * 64)
        self.assertFalse(self.output.exists())

    def test_payload_hash(self):
        with self.assertRaisesRegex(RuntimeError, "PAYLOAD_HASH"):
            self.extract(make_source(self.source, bad_footer=True))
        self.assertFalse(self.output.exists())

    def test_failed_model_hash_leaves_no_partial_models(self):
        with self.assertRaisesRegex(RuntimeError, "MEMBER_HASH"):
            self.extract(make_source(self.source, incorrect_member=True))
        self.assertFalse(self.output.exists())

    def test_missing_license_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "REQUIRED_MEMBER_MISSING"):
            self.extract(make_source(self.source, missing_license=True))
        self.assertFalse(self.output.exists())

    def test_case_duplicate_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "DUPLICATE_OR_EXCESS_MEMBERS"):
            self.extract(make_source(self.source, extra_duplicate=True))
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
