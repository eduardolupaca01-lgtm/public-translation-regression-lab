#!/usr/bin/env python3
"""Verify the VNM runtime payload inside a completed single-file Servidor.exe."""
from __future__ import annotations
import hashlib
import json
import struct
import sys
import zipfile
from pathlib import Path

MAGIC = b"SERVIDOR2ZIPSHA1"
FOOTER = 56
REQUIRED = {
    "IATraductora.exe",
    "visual-novel/visual_novel_live.js",
    "visual-novel/Visual Novel IA.exe",
}
for language in ("opus_ja_es", "opus_en_es"):
    for filename in (
        "model.bin", "source.spm", "target.spm", "config.json",
        "shared_vocabulary.json", "source_vocabulary.json",
        "target_vocabulary.json", "OPUS_LICENSE.txt",
    ):
        REQUIRED.add(f"models/{language}/{filename}")


def verify(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError("IA_VISUAL_NOVEL_EXE_INVALID")
    size = path.stat().st_size
    if size < FOOTER + 1024:
        raise ValueError("IA_VISUAL_NOVEL_EXE_TRUNCATED")
    with path.open("rb") as stream:
        stream.seek(-FOOTER, 2)
        footer = stream.read(FOOTER)
        if len(footer) != FOOTER or footer[40:] != MAGIC:
            raise ValueError("IA_VISUAL_NOVEL_PACKAGE_FOOTER_INVALID")
        archive_size = struct.unpack("<Q", footer[:8])[0]
        expected_archive_sha = footer[8:40].hex()
        if not 0 < archive_size <= 900 * 1024 * 1024 or archive_size > size - FOOTER:
            raise ValueError("IA_VISUAL_NOVEL_PACKAGE_SIZE_INVALID")
        stream.seek(size - FOOTER - archive_size)
        archive = stream.read(archive_size)
    if hashlib.sha256(archive).hexdigest() != expected_archive_sha:
        raise ValueError("IA_VISUAL_NOVEL_PACKAGE_SHA_INVALID")
    import io
    with zipfile.ZipFile(io.BytesIO(archive), "r") as zf:
        names = zf.namelist()
        if len(names) != len(set(names)) or "manifest.json" not in names:
            raise ValueError("IA_VISUAL_NOVEL_PACKAGE_MANIFEST_INVALID")
        manifest = json.loads(zf.read("manifest.json"))
        if manifest.get("schema") != "ia-traductora-package-v1":
            raise ValueError("IA_VISUAL_NOVEL_PACKAGE_SCHEMA_INVALID")
        pins = manifest.get("files")
        if not isinstance(pins, dict) or not REQUIRED.issubset(pins):
            raise ValueError("IA_VISUAL_NOVEL_REQUIRED_ASSET_MISSING")
        if not REQUIRED.issubset(names):
            raise ValueError("IA_VISUAL_NOVEL_ZIP_ASSET_MISSING")
        for name in REQUIRED:
            digest = hashlib.sha256(zf.read(name)).hexdigest()
            if pins.get(name) != digest:
                raise ValueError("IA_VISUAL_NOVEL_ASSET_SHA_INVALID:" + name)
    print("IA_VISUAL_NOVEL_PACKAGE_VERIFIED", len(REQUIRED), "assets")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: verify_visual_novel_package.py Servidor.exe")
    try:
        verify(Path(sys.argv[1]))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
