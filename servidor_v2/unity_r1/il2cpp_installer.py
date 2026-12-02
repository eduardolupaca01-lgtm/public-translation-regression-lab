"""Safe plugin-only installation for an already-installed BepInEx 6 IL2CPP loader."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path

from .loader_installer import (
    INSTALL_MANIFEST_RELATIVE, LOADER_MARKER_RELATIVE, MAX_SINGLE_FILE_BYTES,
    _commit_files, _parents_safe, _regular_file, _safe_relative, restore_bepinex5,
)

IL2CPP_LOADER_VERSION = "6.0.0-be.793"
IL2CPP_PLUGIN_RELATIVE = "BepInEx/plugins/IA Traductora/UnityR1.IL2CPP.dll"
MAX_LOG_BYTES = 1024 * 1024


def _existing_loader_version(root: Path) -> str | None:
    log = root / "BepInEx" / "LogOutput.log"
    if not _regular_file(log) or log.stat().st_size > MAX_LOG_BYTES:
        return None
    try:
        raw = log.read_bytes()
    except OSError:
        return None
    matches = re.findall(rb"\bBepInEx\s+([0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-[A-Za-z0-9][A-Za-z0-9.-]*)?)", raw, re.IGNORECASE)
    if not matches:
        return None
    try:
        return matches[-1].decode("ascii")
    except UnicodeDecodeError:
        return None


def _verify_existing_loader(root: Path, platform: str) -> None:
    bepinex, core = root / "BepInEx", root / "BepInEx" / "core"
    if bepinex.is_symlink() or core.is_symlink() or not core.is_dir():
        raise ValueError("UNITY_R1_IL2CPP_LOADER_DIRECTORY_UNSAFE")
    if not _regular_file(core / "BepInEx.Unity.IL2CPP.dll"):
        raise ValueError("UNITY_R1_IL2CPP_RUNTIME_ASSEMBLY_MISSING")
    if not _regular_file(core / "BepInEx.Core.dll"):
        raise ValueError("UNITY_R1_IL2CPP_CORE_ASSEMBLY_MISSING")
    if _existing_loader_version(root) != IL2CPP_LOADER_VERSION:
        raise ValueError("UNITY_R1_IL2CPP_LOADER_VERSION_UNVERIFIED")
    if platform == "windows":
        if not _regular_file(root / "winhttp.dll"):
            raise ValueError("UNITY_R1_IL2CPP_DOORSTOP_MISSING")
    elif platform == "linux":
        if not any(_regular_file(root / name) for name in ("libdoorstop.so", "libdoorstop_x64.so")):
            raise ValueError("UNITY_R1_IL2CPP_DOORSTOP_MISSING")
    else:
        raise ValueError("UNITY_R1_IL2CPP_PLATFORM_UNSUPPORTED")


def _marker_exists(root: Path) -> bool:
    marker = root / LOADER_MARKER_RELATIVE
    if marker.is_symlink():
        raise ValueError("UNITY_R1_IL2CPP_MARKER_LINKED")
    if not marker.exists():
        return False
    if not _regular_file(marker) or marker.stat().st_size > 65536:
        raise ValueError("UNITY_R1_IL2CPP_MARKER_INVALID")
    try:
        value = json.loads(marker.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError("UNITY_R1_IL2CPP_MARKER_INVALID") from exc
    if value.get("schema") != "unity-r1-loader-marker-v1" or value.get("loader") != "bepinex":
        raise ValueError("UNITY_R1_IL2CPP_MARKER_CONFLICT")
    if value.get("version") != IL2CPP_LOADER_VERSION or value.get("runtime") not in (None, "il2cpp"):
        raise ValueError("UNITY_R1_IL2CPP_MARKER_VERSION_MISMATCH")
    return True


def install_bepinex6_il2cpp_plugin(
    game_root: str | Path, platform: str, architecture: str, plugin_dll: bytes, profile: dict,
    *, expected_plugin_sha256: str, allow_pilot: bool = False, selected_copy_confirmed: bool = False,
) -> dict:
    """Install only UnityR1.IL2CPP.dll; never download, replace or update BepInEx 6."""
    certified = bool(profile.get("installable") and profile.get("state") == "certified")
    pilot = bool(allow_pilot is True and selected_copy_confirmed is True and profile.get("pilot_available") and profile.get("state") == "pilot-eligible")
    if not (certified or pilot):
        raise ValueError("UNITY_R1_PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED")
    if platform not in {"windows", "linux"} or architecture != "x64":
        raise ValueError("UNITY_R1_IL2CPP_PLATFORM_OR_ARCHITECTURE_UNSUPPORTED")
    key = str(profile.get("key", ""))
    required = ";backend=il2cpp;arch=x64;loader=bepinex@{}".format(IL2CPP_LOADER_VERSION)
    if not key.startswith("platform={};".format(platform)) or required not in key:
        raise ValueError("UNITY_R1_IL2CPP_PROFILE_LOADER_MISMATCH")
    if not isinstance(plugin_dll, bytes) or len(plugin_dll) < 256 or len(plugin_dll) > MAX_SINGLE_FILE_BYTES or plugin_dll[:2] != b"MZ":
        raise ValueError("UNITY_R1_PLUGIN_PAYLOAD_INVALID")
    if not isinstance(expected_plugin_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_plugin_sha256):
        raise ValueError("UNITY_R1_PLUGIN_HASH_REQUIRED")
    if hashlib.sha256(plugin_dll).hexdigest() != expected_plugin_sha256:
        raise ValueError("UNITY_R1_PLUGIN_HASH_MISMATCH")

    requested = Path(game_root).expanduser().absolute()
    if requested.is_symlink():
        raise ValueError("UNITY_R1_GAME_ROOT_LINKED")
    root = requested.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("UNITY_R1_GAME_ROOT_INVALID")
    _verify_existing_loader(root, platform)
    marker_present = _marker_exists(root)
    manifest_path = root / INSTALL_MANIFEST_RELATIVE
    if manifest_path.is_symlink():
        raise ValueError("UNITY_R1_IL2CPP_INSTALL_MANIFEST_LINKED")
    if manifest_path.exists():
        if not _regular_file(manifest_path) or manifest_path.stat().st_size > 1024 * 1024:
            raise ValueError("UNITY_R1_IL2CPP_INSTALL_MANIFEST_INVALID")
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError("UNITY_R1_IL2CPP_INSTALL_MANIFEST_INVALID") from exc
        if (
            existing.get("schema") == "unity-r1-loader-install-v1"
            and existing.get("profile_key") == key
            and existing.get("loader_version") == IL2CPP_LOADER_VERSION
            and existing.get("plugin_relative") == IL2CPP_PLUGIN_RELATIVE
            and existing.get("plugin_sha256") == expected_plugin_sha256
            and existing.get("loader_installed_by_r1") is False
        ):
            intact = True
            for relative, record in existing.get("files", {}).items():
                try:
                    target = root.joinpath(*_safe_relative(relative).parts)
                    if not _parents_safe(root, target.parent) or not _regular_file(target):
                        intact = False
                        break
                    if target.stat().st_size != record.get("size") or hashlib.sha256(target.read_bytes()).hexdigest() != record.get("sha256"):
                        intact = False
                        break
                except Exception:
                    intact = False
                    break
            if intact:
                return dict(existing, state="already-installed")
        raise ValueError("UNITY_R1_IL2CPP_INSTALL_RECEIPT_CONFLICT")

    plugin_target = root.joinpath(*_safe_relative(IL2CPP_PLUGIN_RELATIVE).parts)
    if plugin_target.exists() or plugin_target.is_symlink():
        raise ValueError("UNITY_R1_INSTALL_TARGET_EXISTS:" + IL2CPP_PLUGIN_RELATIVE)
    files = {IL2CPP_PLUGIN_RELATIVE: plugin_dll}
    if not marker_present:
        marker_value = {
            "schema": "unity-r1-loader-marker-v1", "loader": "bepinex",
            "version": IL2CPP_LOADER_VERSION, "runtime": "il2cpp",
            "owned_by_unity_r1": True, "loader_installed_by_r1": False,
            "plugin_sha256": expected_plugin_sha256,
        }
        files[LOADER_MARKER_RELATIVE] = (json.dumps(marker_value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    return _commit_files(
        root, files, key, "pilot" if pilot else "certified", False, None,
        loader_version=IL2CPP_LOADER_VERSION, plugin_relative=IL2CPP_PLUGIN_RELATIVE,
    )


def restore_bepinex6_il2cpp_plugin(game_root: str | Path, *, game_closed: bool = False) -> dict:
    """Remove only R1-recorded files; keep the pre-existing BepInEx 6 loader intact."""
    return restore_bepinex5(game_root, game_closed=game_closed)
