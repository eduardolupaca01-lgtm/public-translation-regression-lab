"""Transactional sidecar install/restore. Game executable and assets remain untouched."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path

SIDECAR = Path("IA Traductora") / ".local" / "UnityR1" / "engine"
MANIFEST = "unity-r1-manifest.json"


def _safe_dir(path: Path, create: bool = False) -> None:
    if path.exists() or path.is_symlink():
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise ValueError("UNITY_R1_UNSAFE_DIRECTORY")
    elif create:
        path.mkdir()
    else:
        raise ValueError("UNITY_R1_DIRECTORY_MISSING")


def _ensure_parent_tree(base: Path, parent: Path) -> None:
    relative = parent.relative_to(base)
    current = base
    for part in relative.parts:
        current = current / part
        _safe_dir(current, create=True)


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def install_sidecar(game_root: str | Path, package: dict[str, bytes], profile: dict) -> dict:
    if not profile.get("installable") or profile.get("state") != "certified":
        raise ValueError("UNITY_R1_PROFILE_NOT_CERTIFIED")
    requested_root = Path(game_root).expanduser().absolute()
    if requested_root.is_symlink():
        raise ValueError("UNITY_R1_GAME_ROOT_LINKED")
    root = requested_root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("UNITY_R1_GAME_ROOT_INVALID")
    base = root / SIDECAR
    current = root
    for part in SIDECAR.parts:
        current = current / part
        _safe_dir(current, create=True)
    if (base / MANIFEST).exists() or (base / MANIFEST).is_symlink():
        raise ValueError("UNITY_R1_ALREADY_INSTALLED")
    records = {}
    staged = []
    try:
        for rel, payload in sorted(package.items()):
            rel_path = Path(rel)
            if rel_path.is_absolute() or ".." in rel_path.parts or not rel_path.parts or rel == MANIFEST:
                raise ValueError("UNITY_R1_PACKAGE_PATH_INVALID")
            target = base / rel_path
            _ensure_parent_tree(base, target.parent)
            if target.exists() or target.is_symlink():
                raise ValueError("UNITY_R1_PACKAGE_TARGET_EXISTS")
            fd, temp_name = tempfile.mkstemp(prefix=".r1-", dir=str(target.parent))
            os.close(fd)
            temp = Path(temp_name)
            temp.write_bytes(payload)
            staged.append((temp, target))
            records[rel_path.as_posix()] = {"sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload)}
        for temp, target in staged:
            os.replace(temp, target)
        manifest = {"schema": "unity-r1-install-v1", "profile": profile["key"], "files": records}
        temp_manifest = base / ("." + MANIFEST + ".tmp")
        temp_manifest.write_text(json.dumps(manifest, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        os.replace(temp_manifest, base / MANIFEST)
        return manifest
    except Exception:
        for temp, target in staged:
            try: temp.unlink(missing_ok=True)
            except OSError: pass
        for rel in records:
            try: (base / rel).unlink(missing_ok=True)
            except OSError: pass
        raise


def restore_sidecar(game_root: str | Path) -> dict:
    requested_root = Path(game_root).expanduser().absolute()
    if requested_root.is_symlink():
        raise ValueError("UNITY_R1_GAME_ROOT_LINKED")
    root = requested_root.resolve(strict=True)
    base = root / SIDECAR
    _safe_dir(base)
    manifest_path = base / MANIFEST
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise ValueError("UNITY_R1_MANIFEST_MISSING")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "unity-r1-install-v1" or not isinstance(manifest.get("files"), dict):
        raise ValueError("UNITY_R1_MANIFEST_INVALID")
    conflicts = []
    verified = []
    for rel, record in manifest["files"].items():
        p = Path(rel)
        if p.is_absolute() or ".." in p.parts:
            conflicts.append(rel); continue
        target = base / p
        if target.is_symlink() or not target.is_file():
            conflicts.append(rel); continue
        if _sha(target) != record.get("sha256"):
            conflicts.append(rel); continue
        verified.append((rel, target))
    if conflicts:
        return {"restored": False, "removed": [], "conflicts": conflicts}
    removed = []
    for rel, target in verified:
        target.unlink(); removed.append(rel)
    manifest_path.unlink()
    try: base.rmdir()
    except OSError: pass
    return {"restored": True, "removed": removed, "conflicts": []}
