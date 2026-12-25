#!/usr/bin/env python3
"""Extract only the original OPUS assets from an authenticated portable Servidor.

Do not execute the previous installer, install a game, or download models.
The verified 17-engine reference is also the input to the approved WOLF V35.1
build. The encrypted outer archive is verified by the CI workflow.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import struct
import tempfile
import zipfile
from pathlib import Path

SOURCE_EXE_SHA256 = "371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8"
MAGIC = b"SERVIDOR2ZIPSHA1"
SCHEMA = "ia-traductora-package-v1"
MODELS = ("opus_ja_es", "opus_en_es")
FILES = (
    "model.bin", "source.spm", "target.spm", "config.json",
    "shared_vocabulary.json", "source_vocabulary.json",
    "target_vocabulary.json", "OPUS_LICENSE.txt",
)
MAX_PAYLOAD = 900 * 1024 * 1024
MIN_MODEL = 50_000_000


def fail(reason: str):
    raise RuntimeError("RA12_MODEL_SOURCE_" + reason)


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            fail("MANIFEST_DUPLICATE_KEY")
        obj[key] = value
    return obj


def check_footer(source: Path):
    length = source.stat().st_size
    if length <= 56:
        fail("FOOTER_LENGTH")
    with source.open("rb") as stream:
        stream.seek(-56, 2)
        size, expected, magic = struct.unpack("<Q32s16s", stream.read(56))
        if magic != MAGIC or not 0 < size <= MAX_PAYLOAD or length <= size + 56:
            fail("FOOTER_FORMAT")
        stream.seek(length - size - 56)
        remaining = size
        h = hashlib.sha256()
        while remaining:
            chunk = stream.read(min(remaining, 1024 * 1024))
            if not chunk:
                fail("FOOTER_TRUNCATED")
            remaining -= len(chunk)
            h.update(chunk)
        if h.digest() != expected:
            fail("PAYLOAD_HASH")


def extract_verified_models(source: Path, destination: Path, *,
                            expected_sha: str = SOURCE_EXE_SHA256,
                            minimum_model_size: int = MIN_MODEL):
    source, destination = Path(source), Path(destination)
    if not source.is_file() or source.is_symlink():
        fail("EXE_MISSING")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        fail("EXPECTED_HASH_FORMAT")
    if sha256_file(source) != expected_sha:
        fail("EXE_HASH")
    check_footer(source)
    if destination.exists():
        fail("DESTINATION_ALREADY_EXISTS")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        names = [i.filename for i in entries]
        if len(entries) > 20000 or len({n.casefold() for n in names}) != len(names):
            fail("DUPLICATE_OR_EXCESS_MEMBERS")
        if sum(i.file_size for i in entries) > MAX_PAYLOAD:
            fail("UNPACKED_LIMIT")
        if "manifest.json" not in names:
            fail("MANIFEST_MISSING")
        mi = archive.getinfo("manifest.json")
        if not 0 < mi.file_size <= 256 * 1024:
            fail("MANIFEST_LIMIT")
        manifest = json.loads(archive.read(mi), object_pairs_hook=unique_object)
        if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
            fail("MANIFEST_SCHEMA")
        hashes = manifest.get("files")
        if not isinstance(hashes, dict) or set(hashes) | {"manifest.json"} != set(names):
            fail("MANIFEST_MEMBERS")
        if "manifest.json" in hashes or any(
            not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h)
            for h in hashes.values()
        ):
            fail("MANIFEST_HASH_FORMAT")

        # An allowlist, never extractall. The staging directory is removed on
        # failure, so a partial model cannot be passed to the packer.
        with tempfile.TemporaryDirectory(prefix="ra12-opus-", dir=destination.parent) as td:
            staging = Path(td) / "models"
            staging.mkdir()
            for locale in MODELS:
                (staging / locale).mkdir()
                for filename in FILES:
                    name = f"models/{locale}/{filename}"
                    if name not in hashes:
                        fail("REQUIRED_MEMBER_MISSING:" + name)
                    info = archive.getinfo(name)
                    if info.is_dir() or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
                        fail("MEMBER_TYPE:" + name)
                    if info.file_size <= 0 or (
                        filename == "model.bin" and info.file_size < minimum_model_size
                    ):
                        fail("MEMBER_SIZE:" + name)
                    h = hashlib.sha256()
                    written = 0
                    output = staging / locale / filename
                    with archive.open(info) as src, output.open("xb") as dst:
                        while chunk := src.read(1024 * 1024):
                            written += len(chunk)
                            if written > info.file_size:
                                fail("MEMBER_OVERFLOW:" + name)
                            h.update(chunk)
                            dst.write(chunk)
                    if written != info.file_size or h.hexdigest() != hashes[name]:
                        fail("MEMBER_HASH:" + name)
            staging.rename(destination)

    print("RA12_MODELOS_OPUS_ORIGINALES_VERIFICADOS archivos=16", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    extract_verified_models(args.source, args.out)


if __name__ == "__main__":
    main()
