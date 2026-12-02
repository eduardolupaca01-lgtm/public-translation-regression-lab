"""Transactional BepInEx 5.4.23.6 install for certified or explicitly confirmed pilot profiles."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import stat
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

LOADER_VERSION = "5.4.23.6"
PLUGIN_RELATIVE = "BepInEx/plugins/IA Traductora/UnityR1.Mono.dll"
LOADER_MARKER_RELATIVE = "BepInEx/UnityR1.loader.json"
MARKER_NAME = "UnityR1.loader.json"
INSTALL_MANIFEST_RELATIVE = "IA Traductora/.local/UnityR1/loader-install.json"
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_EXTRACTED_BYTES = 32 * 1024 * 1024
MAX_SINGLE_FILE_BYTES = 8 * 1024 * 1024


def _manifest() -> dict:
    path = Path(__file__).resolve().parent / "loader" / "bepinex5-assets.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != "unity-r1-loader-assets-v1" or value.get("version") != LOADER_VERSION:
        raise ValueError("UNITY_R1_LOADER_MANIFEST_INVALID")
    assets = value.get("assets")
    if not isinstance(assets, dict):
        raise ValueError("UNITY_R1_LOADER_MANIFEST_INVALID")
    for key in ("windows-x86", "windows-x64"):
        asset = assets.get(key)
        if not isinstance(asset, dict):
            raise ValueError("UNITY_R1_LOADER_ASSET_MISSING")
        if not isinstance(asset.get("url"), str) or not asset["url"].startswith(
            "https://github.com/BepInEx/BepInEx/releases/download/v{}/".format(LOADER_VERSION)
        ):
            raise ValueError("UNITY_R1_LOADER_ASSET_URL_UNTRUSTED")
        if not isinstance(asset.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]):
            raise ValueError("UNITY_R1_LOADER_ASSET_HASH_INVALID")
    return value


def _regular_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink()
    except OSError:
        return False


def _safe_relative(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise ValueError("UNITY_R1_ARCHIVE_PATH_INVALID")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError("UNITY_R1_ARCHIVE_PATH_INVALID")
    return path


def _safe_directory(path: Path, create: bool = False) -> None:
    if path.exists() or path.is_symlink():
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            raise ValueError("UNITY_R1_UNSAFE_DIRECTORY")
    elif create:
        path.mkdir()
    else:
        raise ValueError("UNITY_R1_DIRECTORY_MISSING")


def _ensure_parents(root: Path, parent: Path, created: list[Path] | None = None) -> None:
    relative = parent.relative_to(root)
    current = root
    for part in relative.parts:
        current = current / part
        existed = current.exists() or current.is_symlink()
        _safe_directory(current, create=True)
        if not existed and created is not None:
            created.append(current)


def _parents_safe(root: Path, parent: Path) -> bool:
    try:
        relative = parent.relative_to(root)
        current = root
        for part in relative.parts:
            current = current / part
            if current.is_symlink() or not current.is_dir():
                return False
        return True
    except (ValueError, OSError):
        return False


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unlink_owned_file(path: Path) -> None:
    """Single indirection keeps restore failure injection deterministic on all OSes."""
    path.unlink()


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "UnityR1-Installer/0.1"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(MAX_ARCHIVE_BYTES + 1)
    if not data or len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError("UNITY_R1_LOADER_ARCHIVE_SIZE_INVALID")
    return data


def _extract_archive(data: bytes) -> dict[str, bytes]:
    if not data or len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError("UNITY_R1_LOADER_ARCHIVE_SIZE_INVALID")
    result = {}
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                relative = _safe_relative(info.filename)
                mode = (info.external_attr >> 16) & 0o170000
                if mode == stat.S_IFLNK:
                    raise ValueError("UNITY_R1_LOADER_ARCHIVE_SYMLINK")
                if info.file_size < 0 or info.file_size > MAX_SINGLE_FILE_BYTES:
                    raise ValueError("UNITY_R1_LOADER_FILE_SIZE_INVALID")
                total += info.file_size
                if total > MAX_EXTRACTED_BYTES:
                    raise ValueError("UNITY_R1_LOADER_EXTRACTED_SIZE_INVALID")
                payload = archive.read(info)
                if len(payload) != info.file_size:
                    raise ValueError("UNITY_R1_LOADER_ARCHIVE_TRUNCATED")
                name = relative.as_posix()
                if name in result:
                    raise ValueError("UNITY_R1_LOADER_DUPLICATE_ARCHIVE_PATH")
                result[name] = payload
    except zipfile.BadZipFile as exc:
        raise ValueError("UNITY_R1_LOADER_ARCHIVE_INVALID") from exc
    required = {"BepInEx/core/BepInEx.dll", "winhttp.dll", "doorstop_config.ini"}
    if not required.issubset(set(result)):
        raise ValueError("UNITY_R1_LOADER_ARCHIVE_LAYOUT_UNSUPPORTED")
    return result


def _read_existing_loader_version(root: Path) -> str | None:
    loader_root = root / "BepInEx"
    core = loader_root / "core" / "BepInEx.dll"
    injector = root / "winhttp.dll"
    # A marker or log is not enough: the loader's core and native entry point
    # must both exist before an existing installation can be trusted.
    if not (_parents_safe(root, core.parent) and _regular_file(core) and _regular_file(injector)):
        return None
    marker = loader_root / MARKER_NAME
    if _regular_file(marker):
        try:
            value = json.loads(marker.read_text(encoding="utf-8-sig"))
            if value.get("schema") == "unity-r1-loader-marker-v1" and value.get("loader") == "bepinex":
                return value.get("version")
        except Exception:
            return None
    log = loader_root / "LogOutput.log"
    if _regular_file(log) and log.stat().st_size <= 1024 * 1024:
        try:
            raw = log.read_bytes()
            match = re.search(rb"BepInEx\s+([0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?)", raw, re.I)
            if match:
                return match.group(1).decode("ascii")
        except OSError:
            pass
    return None


def _commit_files(root: Path, files: dict[str, bytes], profile_key: str,
                  certification: str, loader_installed_by_r1: bool, archive_sha256: str | None,
                  *, loader_version: str = LOADER_VERSION, plugin_relative: str = PLUGIN_RELATIVE) -> dict:
    sidecar_manifest = root / INSTALL_MANIFEST_RELATIVE
    created_dirs: list[Path] = []
    _ensure_parents(root, sidecar_manifest.parent, created_dirs)
    if sidecar_manifest.exists() or sidecar_manifest.is_symlink():
        if sidecar_manifest.is_file() and not sidecar_manifest.is_symlink():
            try:
                previous = json.loads(sidecar_manifest.read_text(encoding="utf-8"))
                intact = previous.get("schema") == "unity-r1-loader-install-v1" and previous.get("profile_key") == profile_key and previous.get("plugin_sha256") == _sha(files[plugin_relative]) and previous.get("loader_version", LOADER_VERSION) == loader_version and previous.get("plugin_relative", PLUGIN_RELATIVE) == plugin_relative
                for relative, record in previous.get("files", {}).items():
                    safe = _safe_relative(relative)
                    target = root.joinpath(*safe.parts)
                    if not _parents_safe(root, target.parent) or target.is_symlink() or not target.is_file() or _sha_file(target) != record.get("sha256"):
                        intact = False
                        break
                if intact:
                    return {"schema": "unity-r1-loader-install-v1", "state": "already-installed", "files": previous.get("files", {})}
            except Exception:
                pass
        raise ValueError("UNITY_R1_INSTALL_MANIFEST_CONFLICT")

    records = {}
    staged = []
    installed = []
    temp_manifest = None
    try:
        for relative, payload in sorted(files.items()):
            safe = _safe_relative(relative)
            target = root.joinpath(*safe.parts)
            _ensure_parents(root, target.parent, created_dirs)
            if target.exists() or target.is_symlink():
                raise ValueError("UNITY_R1_INSTALL_TARGET_EXISTS:" + relative)
            fd, temp_name = tempfile.mkstemp(prefix=".unity-r1-", dir=str(target.parent))
            temp = Path(temp_name)
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            staged.append((temp, target))
            records[relative] = {"sha256": _sha(payload), "size": len(payload)}

        for temp, target in staged:
            os.replace(temp, target)
            installed.append(target)

        value = {
            "schema": "unity-r1-loader-install-v1",
            "loader": "bepinex",
            "loader_version": loader_version,
            "loader_installed_by_r1": bool(loader_installed_by_r1),
            "profile_key": profile_key,
            "certification": certification,
            "archive_sha256": archive_sha256,
            "plugin_sha256": records[plugin_relative]["sha256"],
            "plugin_relative": plugin_relative,
            "files": records,
        }
        raw = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        fd, temp_name = tempfile.mkstemp(prefix=".unity-r1-manifest-", dir=str(sidecar_manifest.parent))
        temp_manifest = Path(temp_name)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_manifest, sidecar_manifest)
        return value
    except Exception:
        for temp, _target in staged:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
        if temp_manifest is not None:
            try:
                temp_manifest.unlink(missing_ok=True)
            except OSError:
                pass
        for target in reversed(installed):
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
        for directory in sorted(set(created_dirs), key=lambda p: len(p.parts), reverse=True):
            try:
                directory.rmdir()
            except OSError:
                pass
        raise


def install_bepinex5(game_root: str | Path, architecture: str, plugin_dll: bytes,
                    profile: dict, *, expected_plugin_sha256: str,
                    archive_bytes: bytes | None = None, fetcher=None,
                    allow_pilot: bool = False, selected_copy_confirmed: bool = False) -> dict:
    certified = bool(profile.get("installable") and profile.get("state") == "certified")
    pilot = bool(allow_pilot is True and selected_copy_confirmed is True and profile.get("pilot_available") and profile.get("state") == "pilot-eligible")
    if not (certified or pilot):
        raise ValueError("UNITY_R1_PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED")
    profile_key = str(profile.get("key", ""))
    if not profile_key.startswith("platform=windows;"):
        raise ValueError("UNITY_R1_PROFILE_PLATFORM_UNSUPPORTED")
    if ";arch={};".format(architecture) not in profile_key or "loader=bepinex@{}".format(LOADER_VERSION) not in profile_key:
        raise ValueError("UNITY_R1_PROFILE_LOADER_MISMATCH")
    if not isinstance(plugin_dll, bytes) or len(plugin_dll) < 256 or len(plugin_dll) > MAX_SINGLE_FILE_BYTES or plugin_dll[:2] != b"MZ":
        raise ValueError("UNITY_R1_PLUGIN_PAYLOAD_INVALID")
    if not isinstance(expected_plugin_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_plugin_sha256):
        raise ValueError("UNITY_R1_PLUGIN_HASH_REQUIRED")
    if _sha(plugin_dll) != expected_plugin_sha256:
        raise ValueError("UNITY_R1_PLUGIN_HASH_MISMATCH")
    requested_root = Path(game_root).expanduser().absolute()
    if requested_root.is_symlink():
        raise ValueError("UNITY_R1_GAME_ROOT_LINKED")
    root = requested_root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("UNITY_R1_GAME_ROOT_INVALID")

    manifest = _manifest()
    asset_key = "windows-" + architecture
    asset = manifest["assets"].get(asset_key)
    if asset is None or architecture not in {"x86", "x64"}:
        raise ValueError("UNITY_R1_LOADER_ARCHITECTURE_UNSUPPORTED")

    bepinex_dir = root / "BepInEx"
    if bepinex_dir.is_symlink():
        raise ValueError("UNITY_R1_EXISTING_LOADER_LINKED")
    loader_installed_by_r1 = not _directory_exists(bepinex_dir)
    archive_sha256 = None
    files: dict[str, bytes] = {}

    if loader_installed_by_r1:
        data = archive_bytes if archive_bytes is not None else (fetcher or _download)(asset["url"])
        archive_sha256 = _sha(data)
        if archive_sha256 != asset["sha256"]:
            raise ValueError("UNITY_R1_LOADER_ARCHIVE_HASH_MISMATCH")
        files.update(_extract_archive(data))
    else:
        existing_version = _read_existing_loader_version(root)
        if existing_version != LOADER_VERSION:
            raise ValueError("UNITY_R1_EXISTING_LOADER_VERSION_UNVERIFIED")
        marker = root / LOADER_MARKER_RELATIVE
        if not marker.exists():
            files[LOADER_MARKER_RELATIVE] = (json.dumps({
                "schema": "unity-r1-loader-marker-v1", "loader": "bepinex",
                "version": LOADER_VERSION, "owned_by_unity_r1": False,
                "plugin_sha256": _sha(plugin_dll)
            }, sort_keys=True) + "\n").encode("utf-8")

    marker_relative = LOADER_MARKER_RELATIVE
    if marker_relative not in files and loader_installed_by_r1:
        files[marker_relative] = (json.dumps({
            "schema": "unity-r1-loader-marker-v1", "loader": "bepinex",
            "version": LOADER_VERSION, "owned_by_unity_r1": True,
            "plugin_sha256": _sha(plugin_dll)
        }, sort_keys=True) + "\n").encode("utf-8")

    if PLUGIN_RELATIVE in files:
        raise ValueError("UNITY_R1_LOADER_ARCHIVE_CONTAINS_PLUGIN_PATH")
    files[PLUGIN_RELATIVE] = plugin_dll
    return _commit_files(root, files, profile["key"], "pilot" if pilot else "certified", loader_installed_by_r1, archive_sha256)


def _directory_exists(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def restore_bepinex5(game_root: str | Path, *, game_closed: bool = False) -> dict:
    if not game_closed:
        return {"restored": False, "removed": [], "conflicts": ["UNITY_R1_GAME_MUST_BE_CLOSED"]}
    requested_root = Path(game_root).expanduser().absolute()
    if requested_root.is_symlink():
        return {"restored": False, "removed": [], "conflicts": ["UNITY_R1_GAME_ROOT_LINKED"]}
    root = requested_root.resolve(strict=True)
    manifest_path = root / INSTALL_MANIFEST_RELATIVE
    if not _parents_safe(root, manifest_path.parent) or manifest_path.is_symlink() or not manifest_path.is_file():
        return {"restored": False, "removed": [], "conflicts": ["UNITY_R1_INSTALL_MANIFEST_MISSING_OR_UNSAFE"]}
    try:
        if manifest_path.stat().st_size > 1024 * 1024:
            return {"restored": False, "removed": [], "conflicts": ["UNITY_R1_INSTALL_MANIFEST_TOO_LARGE"]}
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return {"restored": False, "removed": [], "conflicts": ["UNITY_R1_INSTALL_MANIFEST_INVALID"]}
    if manifest.get("schema") != "unity-r1-loader-install-v1" or not isinstance(manifest.get("files"), dict) or len(manifest["files"]) > 1000:
        return {"restored": False, "removed": [], "conflicts": ["UNITY_R1_INSTALL_MANIFEST_INVALID"]}

    verified = []
    conflicts = []
    for relative, record in manifest["files"].items():
        try:
            if not isinstance(record, dict) or not isinstance(record.get("sha256"), str):
                conflicts.append(relative)
                continue
            safe = _safe_relative(relative)
            target = root.joinpath(*safe.parts)
            if not _parents_safe(root, target.parent) or target.is_symlink() or not target.is_file():
                conflicts.append(relative)
                continue
            st = target.stat()
            expected_size = record.get("size")
            if not isinstance(expected_size, int) or expected_size < 0 or expected_size > MAX_SINGLE_FILE_BYTES or st.st_size != expected_size:
                conflicts.append(relative)
                continue
            data = target.read_bytes()
            if _sha(data) != record["sha256"]:
                conflicts.append(relative)
                continue
            verified.append((relative, target, data, record["sha256"], stat.S_IMODE(st.st_mode), st.st_atime_ns, st.st_mtime_ns))
        except (OSError, ValueError):
            conflicts.append(relative)
    if conflicts:
        return {"restored": False, "removed": [], "conflicts": conflicts}

    removed = []
    try:
        for relative, target, _data, expected_sha, _mode, _atime_ns, _mtime_ns in sorted(
            verified, key=lambda item: len(PurePosixPath(item[0]).parts), reverse=True
        ):
            if not _parents_safe(root, target.parent) or target.is_symlink() or not target.is_file():
                raise ValueError("UNITY_R1_RESTORE_PATH_CHANGED:" + relative)
            if _sha_file(target) != expected_sha:
                raise ValueError("UNITY_R1_RESTORE_FILE_CHANGED:" + relative)
            _unlink_owned_file(target)
            removed.append(relative)

        if not _parents_safe(root, manifest_path.parent) or manifest_path.is_symlink() or not manifest_path.is_file():
            raise ValueError("UNITY_R1_RESTORE_MANIFEST_CHANGED")
        _unlink_owned_file(manifest_path)
    except (OSError, ValueError) as exc:
        rollback_errors = []
        removed_set = set(removed)
        for relative, target, data, _expected_sha, mode, atime_ns, mtime_ns in reversed(verified):
            if relative not in removed_set:
                continue
            try:
                if not _parents_safe(root, target.parent) or target.exists() or target.is_symlink():
                    raise ValueError("restore target changed: " + relative)
                fd, temp_name = tempfile.mkstemp(prefix=".unity-r1-restore-", dir=str(target.parent))
                temp = Path(temp_name)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.chmod(str(temp), mode)
                os.utime(str(temp), ns=(atime_ns, mtime_ns))
                os.replace(temp, target)
            except Exception as rollback_exc:
                rollback_errors.append(relative + ":" + type(rollback_exc).__name__)
        conflict = str(exc)
        if rollback_errors:
            conflict += ";ROLLBACK_INCOMPLETE:" + ",".join(rollback_errors)
        return {"restored": False, "removed": [], "conflicts": [conflict]}

    candidate_dirs = set()
    for relative, _target, _data, _expected_sha, _mode, _atime_ns, _mtime_ns in verified:
        parent = root.joinpath(*PurePosixPath(relative).parts).parent
        while parent != root:
            candidate_dirs.add(parent)
            parent = parent.parent
    candidate_dirs.add(manifest_path.parent)
    candidate_dirs.add(manifest_path.parent.parent)
    candidate_dirs.add(manifest_path.parent.parent.parent)
    for directory in sorted(candidate_dirs, key=lambda p: len(p.parts), reverse=True):
        try:
            if _parents_safe(root, directory.parent):
                directory.rmdir()
        except OSError:
            pass
    return {"restored": True, "removed": removed, "conflicts": []}
