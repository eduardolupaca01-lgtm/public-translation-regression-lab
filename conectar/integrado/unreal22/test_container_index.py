from hashlib import sha1
from pathlib import Path
from struct import pack, pack_into
from tempfile import TemporaryDirectory
import unittest

from catalogs import fstring, FormatError
from container_index import IoIndex, PakIndex


def synthetic_pak():
    idx = fstring("../../../") + pack("<IQIIII", 0, 0, 0, 0, 0, 0)
    footer = b"\0" + bytes.fromhex("e1126f5a") + pack("<IQQ", 11, 0, len(idx))
    footer += sha1(idx).digest() + bytes(160)
    return idx + footer


def synthetic_toc():
    # Minimal unsigned, uncompressed one-file directory; index-only test fixture.
    directory = fstring("../../../Project/Content/") + pack("<I4I", 1, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0)
    directory += pack("<I3I", 1, 0, 0xFFFFFFFF, 0) + pack("<I", 1) + fstring("test.uasset")
    header = bytearray(144)
    header[:16] = b"-==--==--==--==-"
    header[16] = 5
    pack_into("<9I", header, 20, 144, 1, 1, 12, 0, 32, 65536, len(directory), 1)
    header[80] = 8
    chunk = bytes(12) + bytes(5) + (5).to_bytes(5, "big")
    block = bytes(5) + (5).to_bytes(3, "little") * 2 + b"\0"
    return header + chunk + block + directory


class IndexTests(unittest.TestCase):
    def test_pak_hash_and_empty(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"empty.pak"
            data = synthetic_pak()
            p.write_bytes(data)
            self.assertEqual(PakIndex(p).resources, {})
            p.write_bytes(bytes([data[0]^1])+data[1:])
            with self.assertRaises(FormatError):
                PakIndex(p)

    def test_iostore_directory_and_payload(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"demo.utoc"
            b = synthetic_toc()
            p.write_bytes(b)
            p.with_suffix(".ucas").write_bytes(b"hello")
            index = IoIndex(p)
            self.assertEqual(len(index.resources), 1)
            self.assertEqual(index.read("../../../Project/Content/test.uasset"), b"hello")
            p.write_bytes(b[:-6])
            with self.assertRaises(FormatError):
                IoIndex(p)


if __name__ == "__main__":
    unittest.main()
