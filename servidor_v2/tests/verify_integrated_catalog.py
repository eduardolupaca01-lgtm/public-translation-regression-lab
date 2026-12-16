"""Give the independent Go test binary the exact catalog embedded at build time.

Run in the disposable CI checkout only. The SHA of the entire approved EXE is
checked before reading its catalog, then both adapter archives must match it.
"""
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from unity_ra_experimental import read_experimental_catalog


def verify(exe):
    expected = json.loads((ROOT / "tools/rpg_model_pins.json").read_bytes())
    with exe.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected["package_sha256"]:
            raise ValueError("IA_DELIVERY_SHA_INVALID")
        stream.seek(-56, 2)
        size, digest, magic = struct.unpack("<Q32s16s", stream.read(56))
        prefix_size = stream.tell() - 56 - size
        if magic != b"SERVIDOR2ZIPSHA1" or not 0 < prefix_size <= 128 << 20:
            raise ValueError("IA_DELIVERY_FOOTER_INVALID")
        stream.seek(0)
        host = stream.read(prefix_size)
        payload_hash = hashlib.sha256()
        while size:
            chunk = stream.read(min(size, 1 << 20))
            if not chunk:
                raise ValueError("IA_DELIVERY_TRUNCATED")
            payload_hash.update(chunk)
            size -= len(chunk)
        if payload_hash.digest() != digest:
            raise ValueError("IA_DELIVERY_PAYLOAD_INVALID")
    # build_unity_ra08.write_json emits sorted keys and a single LF.
    key = b'[{"Arch":"x86","ArchiveSHA256":'
    if host.count(key) != 1:
        raise ValueError("IA_DELIVERY_CATALOG_COUNT")
    start = host.index(key)
    stop = host.index(b"]\n", start, start + 4096)
    catalog = host[start:stop+2]
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "experimental_profiles.json").write_bytes(catalog)
        profiles = read_experimental_catalog(Path(folder))
    with zipfile.ZipFile(exe) as package:
        for profile in profiles:
            name = "unity-ra/" + profile["ID"] + ".zip"
            with package.open(name) as member:
                if hashlib.file_digest(member, "sha256").hexdigest() != profile["ArchiveSHA256"]:
                    raise ValueError("IA_DELIVERY_UNITY_ARCHIVE_INVALID")
    path = ROOT / "unity_ra/experimental_profiles.json"
    if json.loads(path.read_bytes()) != []:
        raise ValueError("IA_DELIVERY_CATALOG_ALREADY_PRESENT")
    path.write_bytes(catalog)
    print("IA_DELIVERY_EMBEDDED_UNITY_CATALOG_VERIFIED", len(profiles))


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
