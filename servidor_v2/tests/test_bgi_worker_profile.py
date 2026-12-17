import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

WORKER = Path(__file__).resolve().parents[1] / "worker"
sys.path.insert(0, str(WORKER))
import IATraductora as worker


def fake_pe():
    raw = bytearray(0x300)
    raw[0:2] = b"MZ"
    raw[0x3c:0x40] = (0x80).to_bytes(4, "little")
    raw[0x80:0x84] = b"PE\0\0"
    raw[0x84:0x86] = (0x14c).to_bytes(2, "little")
    raw[0x86:0x88] = (1).to_bytes(2, "little")
    raw[0x94:0x96] = (0xe0).to_bytes(2, "little")
    raw[0x98:0x9a] = (0x10b).to_bytes(2, "little")
    marker = b"Ethornell - Buriko General Interpreter ver 1.69 ( build : 480 )\0gdi32.dll\0TextOutA\0"
    raw[0x100:0x100+len(marker)] = marker
    return bytes(raw)


def fake_arc():
    count = 1
    base = 0x10 + 0x20 * count
    raw = bytearray(base + 16)
    raw[:12] = b"PackFile    "
    raw[12:16] = count.to_bytes(4, "little")
    raw[0x10:0x20] = b"scenario\0" + bytes(7)
    raw[0x20:0x24] = (0).to_bytes(4, "little")
    raw[0x24:0x28] = (16).to_bytes(4, "little")
    raw[base:base+15] = b"DSC FORMAT 1.00"
    return bytes(raw)


class BGIWorkerProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.exe = self.root / "shuffle.exe"
        raw = fake_pe()
        self.exe.write_bytes(raw)
        (self.root / "data01000.arc").write_bytes(fake_arc())
        receipt = {
            "schema": "ia-bgi-install-v1",
            "game_exe": self.exe.name,
            "game_sha256": hashlib.sha256(raw).hexdigest(),
        }
        (self.root / ".ia-bgi-install-v1").write_text(json.dumps(receipt), "utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_accepts_reference_ethornell_profile(self):
        self.assertEqual(worker._bgi_worker_root(self.root), self.root.resolve())

    def test_rejects_changed_game_executable(self):
        self.exe.write_bytes(self.exe.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "IA_BGI_GAME_EXE_CHANGED"):
            worker._bgi_worker_root(self.root)

    def test_rejects_missing_archive(self):
        (self.root / "data01000.arc").unlink()
        with self.assertRaisesRegex(ValueError, "IA_BGI_ARC_ARCHIVE_MISSING"):
            worker._bgi_worker_root(self.root)

    def test_rejects_path_traversal_receipt(self):
        receipt = json.loads((self.root / ".ia-bgi-install-v1").read_text("utf-8"))
        receipt["game_exe"] = "../outside.exe"
        (self.root / ".ia-bgi-install-v1").write_text(json.dumps(receipt), "utf-8")
        with self.assertRaisesRegex(ValueError, "IA_BGI_GAME_EXE_INVALID"):
            worker._bgi_worker_root(self.root)


if __name__ == "__main__":
    unittest.main()
