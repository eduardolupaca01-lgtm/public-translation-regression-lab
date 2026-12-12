#!/usr/bin/env python3
"""Verify and exercise the Siglus worker and OPUS models inside the final Servidor EXE."""
from __future__ import annotations
import argparse, hashlib, json, subprocess, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tests" / "probe_siglus_real_worker.py"
REQUIRED = (
    "siglus/IATraductoraSiglus.exe", "siglus/siglus-ssu.exe",
    "siglus/LICENSE.txt", "siglus/NOTICE.txt",
    "siglus-live/SIGLUS-LIVE-PROBE.exe",
    "siglus-live/siglus-live-hook.dll",
    "siglus-live/MINHOOK-LICENSE.txt",
    "models/opus_ja_es/model.bin", "models/opus_ja_es/config.json",
    "models/opus_ja_es/source.spm", "models/opus_ja_es/target.spm",
    "models/opus_ja_es/OPUS_LICENSE.txt",
    "models/opus_en_es/model.bin", "models/opus_en_es/config.json",
    "models/opus_en_es/source.spm", "models/opus_en_es/target.spm",
    "models/opus_en_es/OPUS_LICENSE.txt",
)
def is_x86_pe(raw: bytes) -> bool:
    if len(raw) < 0x40 or raw[:2] != b"MZ":
        return False
    offset = int.from_bytes(raw[0x3C:0x40], "little")
    return (offset + 6 <= len(raw) and raw[offset:offset + 4] == b"PE\0\0"
            and int.from_bytes(raw[offset + 4:offset + 6], "little") == 0x14C)

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    package = args.package.resolve()
    if not package.is_file() or package.is_symlink():
        raise SystemExit("IA_SIGLUS_PACKAGED_EXE_INVALID")
    with zipfile.ZipFile(package) as archive:
        try:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        except Exception as exc:
            raise SystemExit("IA_SIGLUS_PACKAGED_MANIFEST_INVALID") from exc
        if manifest.get("schema") != "ia-traductora-package-v1":
            raise SystemExit("IA_SIGLUS_PACKAGED_SCHEMA_INVALID")
        hashes = manifest.get("files")
        if not isinstance(hashes, dict):
            raise SystemExit("IA_SIGLUS_PACKAGED_HASHES_INVALID")
        payload = {}
        for name in REQUIRED:
            try:
                raw = archive.read(name)
            except KeyError as exc:
                raise SystemExit("IA_SIGLUS_PACKAGED_ASSET_MISSING") from exc
            if hashlib.sha256(raw).hexdigest() != hashes.get(name):
                raise SystemExit("IA_SIGLUS_PACKAGED_ASSET_SHA_INVALID")
            payload[name] = raw
        for name in ("siglus-live/SIGLUS-LIVE-PROBE.exe",
                     "siglus-live/siglus-live-hook.dll"):
            if not is_x86_pe(payload[name]):
                raise SystemExit("IA_SIGLUS_PACKAGED_NATIVE_X86_INVALID")
        model_names = [name for name in archive.namelist()
                       if name.startswith(("models/opus_ja_es/", "models/opus_en_es/"))]
        for name in model_names:
            raw = archive.read(name)
            if hashlib.sha256(raw).hexdigest() != hashes.get(name):
                raise SystemExit("IA_SIGLUS_MODEL_SHA_INVALID")
            payload[name] = raw
    with tempfile.TemporaryDirectory(prefix="siglus-packaged-") as temporary:
        root = Path(temporary)
        worker = root / "IATraductoraSiglus.exe"
        worker.write_bytes(payload["siglus/IATraductoraSiglus.exe"])
        cli = root / "siglus-ssu.exe"
        cli.write_bytes(payload["siglus/siglus-ssu.exe"])
        version = subprocess.run([str(cli), "--version"], capture_output=True,
                                 text=True, timeout=30, check=False)
        if version.returncode != 0 or "0.5.10" not in (version.stdout + version.stderr):
            raise SystemExit("IA_SIGLUS_PACKAGED_CLI_VERSION_INVALID")
        # Keep extracted sources separate from worker.parent/"models";
        # the real-worker probe copies them into the worker-owned model directory.
        models = root / "source-models"
        for name, raw in payload.items():
            if name.startswith("models/"):
                destination = models / Path(*Path(name).parts[1:])
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(raw)
        result = subprocess.run(
            [sys.executable, str(PROBE), "--worker", str(worker),
             "--models", str(models), "--cache", str(args.cache.resolve())],
            timeout=240, check=False)
        if result.returncode != 0:
            raise SystemExit("IA_SIGLUS_PACKAGED_REAL_OPUS_WORKER_FAIL")
    print("IA_SIGLUS_PACKAGED_WORKER_JA_EN_OPUS_AND_NATIVE_X86_ADAPTER_PASS")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
