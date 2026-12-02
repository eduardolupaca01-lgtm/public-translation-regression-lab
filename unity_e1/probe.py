"""Read-only Unity player detection. Detection is not a compatibility claim."""
from __future__ import annotations

import hashlib
import os
import re
import stat
from pathlib import Path

UNITY_VERSION = re.compile(rb"(?<![0-9])([0-9]{1,4}\.[0-9]{1,3}\.[0-9]{1,4}[abfp][0-9]{1,5})(?![0-9])", re.I)
LOADER_MARKERS = {
    "bepinex": ("BepInEx", "BepInEx/core", "BepInEx/plugins"),
    "melonloader": ("MelonLoader", "MelonLoader/Il2CppAssemblies"),
    "ipa": ("IPA", "Plugins/IPA"),
    "unityinjector": ("UnityInjector",),
    "reipatcher": ("ReiPatcher",),
}
MAX_VERSION_SCAN = 64 * 1024 * 1024


def _regular_file(path: Path) -> bool:
    try:
        st = path.lstat()
        return stat.S_ISREG(st.st_mode) and not path.is_symlink()
    except OSError:
        return False


def _directory(path: Path) -> bool:
    try:
        st = path.lstat()
        return stat.S_ISDIR(st.st_mode) and not path.is_symlink()
    except OSError:
        return False


def pe_architecture(path: Path) -> tuple[str, str]:
    """Return (architecture, reason); never execute the target executable."""
    try:
        if not _regular_file(path) or path.stat().st_size < 256:
            return "unknown", "not-a-regular-pe-file"
        with path.open("rb") as stream:
            header = stream.read(4096)
            if len(header) < 64 or header[:2] != b"MZ":
                return "unknown", "missing-dos-header"
            pe_offset = int.from_bytes(header[0x3C:0x40], "little")
            if pe_offset < 64 or pe_offset > 1024 * 1024:
                return "unknown", "invalid-pe-offset"
            stream.seek(pe_offset)
            pe = stream.read(26)
        if len(pe) < 26 or pe[:4] != b"PE\0\0":
            return "unknown", "missing-pe-signature"
        machine = int.from_bytes(pe[4:6], "little")
        magic = int.from_bytes(pe[24:26], "little")
        arch = {0x014C: "x86", 0x8664: "x64", 0xAA64: "arm64"}.get(machine, "unknown")
        expected_magic = 0x10B if arch == "x86" else 0x20B if arch in ("x64", "arm64") else None
        if arch == "unknown":
            return arch, f"unsupported-machine-0x{machine:04x}"
        if magic != expected_magic:
            return "unknown", "pe-machine-optional-header-mismatch"
        return arch, "pe-header"
    except OSError:
        return "unknown", "pe-read-failed"


def _candidate_version_files(root: Path, data_dir: Path, exe: Path) -> list[Path]:
    candidates = [data_dir / "globalgamemanagers", data_dir / "boot.config", root / "UnityPlayer.dll", exe]
    return [p for p in candidates if _regular_file(p)]


def _read_version(path: Path) -> list[str]:
    try:
        size = path.stat().st_size
        if size <= 0 or size > MAX_VERSION_SCAN:
            return []
        with path.open("rb") as stream:
            raw = stream.read(MAX_VERSION_SCAN + 1)
        if len(raw) > MAX_VERSION_SCAN:
            return []
        found = [m.group(1).decode("ascii", "strict") for m in UNITY_VERSION.finditer(raw)]
        # Unity player metadata and Windows version resources may be UTF-16LE.
        try:
            decoded = raw.decode("utf-16le", "ignore")
            text_pattern = re.compile(r"(?<![0-9])([0-9]{1,4}\.[0-9]{1,3}\.[0-9]{1,4}[abfp][0-9]{1,5})(?![0-9])", re.I)
            found.extend(m.group(1) for m in text_pattern.finditer(decoded))
        except UnicodeError:
            pass
        return list(dict.fromkeys(found))
    except (OSError, UnicodeError):
        return []


def _backend(root: Path, data_dir: Path) -> tuple[str, list[str]]:
    evidence: list[str] = []
    mono_markers = [
        data_dir / "Managed" / "UnityEngine.CoreModule.dll",
        data_dir / "Managed" / "UnityEngine.dll",
        root / "MonoBleedingEdge" / "EmbedRuntime" / "mono-2.0-bdwgc.dll",
        root / "MonoBleedingEdge" / "EmbedRuntime" / "mono.dll",
    ]
    il2cpp_markers = [
        root / "GameAssembly.dll",
        data_dir / "il2cpp_data" / "Metadata" / "global-metadata.dat",
    ]
    mono = any(_regular_file(p) for p in mono_markers)
    il2cpp = any(_regular_file(p) for p in il2cpp_markers)
    if mono:
        evidence.extend(str(p.relative_to(root)).replace("\\", "/") for p in mono_markers if _regular_file(p))
    if il2cpp:
        evidence.extend(str(p.relative_to(root)).replace("\\", "/") for p in il2cpp_markers if _regular_file(p))
    if mono and il2cpp:
        return "ambiguous", evidence
    if mono:
        return "mono", evidence
    if il2cpp:
        return "il2cpp", evidence
    return "unknown", evidence


def _loaders(root: Path) -> list[dict[str, str]]:
    found = []
    for name, markers in LOADER_MARKERS.items():
        matched = next((m for m in markers if _directory(root / m)), None)
        if matched:
            found.append({"id": name, "evidence": matched})
    return found


def _game_data_dir(root: Path, exe: Path) -> Path | None:
    expected = root / f"{exe.stem}_Data"
    if _directory(expected):
        return expected
    try:
        for p in root.iterdir():
            if p.name.casefold() == f"{exe.stem}_data".casefold() and _directory(p):
                return p
    except OSError:
        pass
    return None


def inspect_game(executable: str | os.PathLike[str]) -> dict:
    """Inspect an installed Unity player without launching or modifying it."""
    exe = Path(executable).expanduser().absolute()
    if not _regular_file(exe) or exe.suffix.casefold() != ".exe":
        raise ValueError("UNITY_E1_EXECUTABLE_INVALID")
    root = exe.parent
    data_dir = _game_data_dir(root, exe)
    if data_dir is None:
        raise ValueError("UNITY_E1_DATA_DIRECTORY_NOT_FOUND")
    arch, arch_source = pe_architecture(exe)
    backend, backend_evidence = _backend(root, data_dir)
    versions = []
    version_sources = []
    authoritative_version = None
    authoritative_source = None
    for candidate in _candidate_version_files(root, data_dir, exe):
        found = _read_version(candidate)
        if found and authoritative_version is None and len(set(found)) == 1:
            authoritative_version = found[0]
            authoritative_source = str(candidate.relative_to(root)).replace("\\", "/")
        for version in found:
            if version not in versions:
                versions.append(version)
                version_sources.append(str(candidate.relative_to(root)).replace("\\", "/"))
    unity_version = authoritative_version
    loaders = _loaders(root)
    try:
        digest = hashlib.sha256()
        with exe.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        exe_sha256 = digest.hexdigest()
    except OSError:
        exe_sha256 = None
    version_major = None
    if unity_version:
        try:
            version_major = int(unity_version.split(".", 1)[0])
        except ValueError:
            pass
    return {
        "schema": "unity-e1-probe-v1",
        "executable": str(exe),
        "game_root": str(root),
        "data_directory": str(data_dir),
        "unity_version": unity_version,
        "unity_versions_found": versions,
        "version_sources": version_sources,
        "version_confidence": "exact" if unity_version and len(versions) == 1 else "exact-with-secondary-conflicts" if unity_version else "unknown-or-ambiguous",
        "authoritative_version_source": authoritative_source,
        "generation": "legacy" if version_major is not None and version_major < 2017 else "modern-or-unknown",
        "backend": backend,
        "backend_evidence": backend_evidence,
        "architecture": arch,
        "architecture_evidence": arch_source,
        "loaders": loaders,
        "executable_sha256": exe_sha256,
        "detection": "identified" if unity_version and backend != "unknown" and arch != "unknown" else "partial",
        "compatibility": "detected-not-certified",
        "installable": False,
        "limitations": ["Detection does not certify loader, runtime, text capture, or rendering compatibility."],
    }
