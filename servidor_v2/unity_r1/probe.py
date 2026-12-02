"""Read-only Unity player detection across PE, ELF and Mach-O executables."""
from __future__ import annotations

import hashlib
import os
import re
import stat
import sys
from pathlib import Path

UNITY_VERSION = re.compile(
    rb"(?<![0-9])((?:[0-9]+\.[0-9]+\.[0-9]+(?:[abfcp][0-9]+)+|"
    rb"[0-9]+\.[0-9]+\.[0-9]+x))(?:[-+][A-Za-z0-9][A-Za-z0-9._+-]*)?(?![A-Za-z0-9])",
    re.I,
)
LOADER_MARKERS = {
    "bepinex": ("BepInEx", "BepInEx/core", "BepInEx/plugins"),
    "melonloader": ("MelonLoader", "MelonLoader/Il2CppAssemblies"),
    "ipa": ("IPA", "Plugins/IPA"),
    "unityinjector": ("UnityInjector",),
    "reipatcher": ("ReiPatcher",),
}
VERSION_SCAN_CHUNK = 4 * 1024 * 1024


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


def _pe_architecture(path: Path) -> tuple[str, str]:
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
        arch = {0x014C: "x86", 0x8664: "x64", 0xAA64: "arm64", 0xA641: "arm64",
                0x01C0: "arm32", 0x01C2: "arm32", 0x01C4: "arm32"}.get(machine, "unknown")
        expected_magic = 0x10B if arch in ("x86", "arm32") else 0x20B if arch in ("x64", "arm64") else None
        if arch == "unknown":
            return arch, f"unsupported-machine-0x{machine:04x}"
        if magic != expected_magic:
            return "unknown", "pe-machine-optional-header-mismatch"
        return arch, "pe-header"
    except OSError:
        return "unknown", "pe-read-failed"


def _elf_architecture(header: bytes) -> tuple[str, str]:
    if len(header) < 20 or header[:4] != b"\x7fELF":
        return "unknown", "missing-elf-header"
    elf_class, data = header[4], header[5]
    endian = "little" if data == 1 else "big" if data == 2 else None
    if endian is None:
        return "unknown", "invalid-elf-endian"
    if elf_class not in (1, 2):
        return "unknown", "invalid-elf-class"
    machine = int.from_bytes(header[18:20], endian)
    arch = {3: "x86", 62: "x64", 40: "arm32", 183: "arm64"}.get(machine, "unknown")
    return arch, "elf-header" if arch != "unknown" else f"unsupported-elf-machine-{machine}"


def _macho_architecture(header: bytes) -> tuple[str, str]:
    if len(header) < 8:
        return "unknown", "short-macho-header"
    magic = header[:4]
    cpu_map = {7: "x86", 12: "arm32", 0x01000007: "x64", 0x0100000C: "arm64"}
    endian_map = {
        b"\xfe\xed\xfa\xce": "big",
        b"\xce\xfa\xed\xfe": "little",
        b"\xfe\xed\xfa\xcf": "big",
        b"\xcf\xfa\xed\xfe": "little",
    }
    if magic in endian_map:
        endian = endian_map[magic]
        cpu = int.from_bytes(header[4:8], endian)
        arch = cpu_map.get(cpu, "unknown")
        return arch, "macho-header" if arch != "unknown" else f"unsupported-macho-cpu-{cpu}"
    fat_endian = {b"\xca\xfe\xba\xbe": "big", b"\xbe\xba\xfe\xca": "little",
                  b"\xca\xfe\xba\xbf": "big", b"\xbf\xba\xfe\xca": "little"}
    if magic not in fat_endian:
        return "unknown", "missing-macho-signature"
    endian = fat_endian[magic]
    is_64 = magic in (b"\xca\xfe\xba\xbf", b"\xbf\xba\xfe\xca")
    count = int.from_bytes(header[4:8], endian)
    entry_size = 32 if is_64 else 20
    if count < 1 or count > 64 or len(header) < 8 + count * entry_size:
        return "unknown", "invalid-macho-fat-header"
    found = []
    for index in range(count):
        start = 8 + index * entry_size
        cpu = int.from_bytes(header[start:start + 4], endian)
        arch = cpu_map.get(cpu)
        if arch and arch not in found:
            found.append(arch)
    if not found:
        return "unknown", "unsupported-macho-fat-cpu"
    if len(found) > 1:
        return "universal", "macho-fat-" + "+".join(sorted(found))
    return found[0], "macho-fat-" + found[0]


def binary_architecture(path: Path) -> tuple[str, str]:
    """Detect PE, ELF or Mach-O architecture without launching the executable."""
    try:
        if not _regular_file(path):
            return "unknown", "not-a-regular-file"
        with path.open("rb") as stream:
            header = stream.read(4096)
        if header.startswith(b"MZ"):
            return _pe_architecture(path)
        if header.startswith(b"\x7fELF"):
            return _elf_architecture(header)
        if header[:4] in (b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe",
                          b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe",
                          b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca",
                          b"\xca\xfe\xba\xbf", b"\xbf\xba\xfe\xca"):
            return _macho_architecture(header)
        return "unknown", "unsupported-executable-format"
    except OSError:
        return "unknown", "binary-read-failed"


# Backward-compatible alias for earlier tests and call sites.
def pe_architecture(path: Path) -> tuple[str, str]:
    return binary_architecture(path)


def _read_version(path: Path) -> list[str]:
    """Find Unity version metadata across the entire candidate file.

    Read in chunks so large player executables do not get skipped or loaded
    wholly into memory. A small overlap preserves signatures crossing chunks.
    """
    try:
        if path.stat().st_size <= 0:
            return []
        found: list[str] = []
        overlap = b""
        text_pattern = re.compile(
            r"(?<![0-9])((?:[0-9]+\.[0-9]+\.[0-9]+(?:[abfcp][0-9]+)+|"
            r"[0-9]+\.[0-9]+\.[0-9]+x))(?:[-+][A-Za-z0-9][A-Za-z0-9._+-]*)?(?![A-Za-z0-9])",
            re.I,
        )
        with path.open("rb") as stream:
            while True:
                chunk = stream.read(VERSION_SCAN_CHUNK)
                if not chunk:
                    break
                raw = overlap + chunk
                found.extend(match.group(1).decode("ascii", "strict") for match in UNITY_VERSION.finditer(raw))
                for encoding in ("utf-16le", "utf-16be"):
                    decoded = raw.decode(encoding, "ignore")
                    found.extend(match.group(1) for match in text_pattern.finditer(decoded))
                overlap = raw[-512:]
        return list(dict.fromkeys(found))
    except (OSError, UnicodeError):
        return []


def _evidence_path(path: Path, root: Path) -> str:
    """Return a game-relative evidence path; never disclose a user's absolute path."""
    try:
        return Path(os.path.relpath(str(path), str(root))).as_posix()
    except (OSError, ValueError):
        return "[external]/" + path.name


def _has_unity_data_markers(candidate: Path) -> bool:
    if not _directory(candidate):
        return False
    markers = (
        candidate / "globalgamemanagers",
        candidate / "globalgamemanagers.assets",
        candidate / "Managed" / "UnityEngine.CoreModule.dll",
        candidate / "Managed" / "UnityEngine.dll",
        candidate / "il2cpp_data" / "Metadata" / "global-metadata.dat",
    )
    return any(_regular_file(marker) for marker in markers)


def _candidate_version_files(root: Path, data_dir: Path, exe: Path) -> list[Path]:
    runtime_root = exe.parent
    candidates = [
        data_dir / "globalgamemanagers",
        data_dir / "boot.config",
        data_dir / "globalgamemanagers.assets",
        runtime_root / "UnityPlayer.dll",
        runtime_root / "UnityPlayer.so",
        runtime_root / "UnityPlayer.dylib",
        exe,
    ]
    return [p for p in candidates if _regular_file(p)]


def _version_source_role(path: Path, data_dir: Path) -> str:
    """Mark game-level metadata as authoritative; player binaries are secondary evidence."""
    if path.parent == data_dir and path.name.casefold() == "globalgamemanagers":
        return "authoritative"
    return "secondary"


def _backend(root: Path, data_dir: Path) -> tuple[str, list[str]]:
    runtime_root = root
    mono_markers = [
        data_dir / "Managed" / "UnityEngine.CoreModule.dll",
        data_dir / "Managed" / "UnityEngine.dll",
        runtime_root / "MonoBleedingEdge" / "EmbedRuntime" / "mono-2.0-bdwgc.dll",
        runtime_root / "MonoBleedingEdge" / "EmbedRuntime" / "mono.dll",
        runtime_root / "MonoBleedingEdge" / "EmbedRuntime" / "libmonobdwgc-2.0.so",
        runtime_root / "MonoBleedingEdge" / "EmbedRuntime" / "libmono-2.0.so",
        runtime_root / "MonoBleedingEdge" / "EmbedRuntime" / "libmonosgen-2.0.so",
    ]
    il2cpp_markers = [
        runtime_root / "GameAssembly.dll",
        runtime_root / "GameAssembly.so",
        runtime_root / "GameAssembly.dylib",
        data_dir / "il2cpp_data" / "Metadata" / "global-metadata.dat",
    ]
    mono = any(_regular_file(p) for p in mono_markers)
    il2cpp = any(_regular_file(p) for p in il2cpp_markers)
    evidence = [_evidence_path(p, root) for p in mono_markers + il2cpp_markers if _regular_file(p)]
    if mono and il2cpp:
        return "ambiguous", evidence
    if mono:
        return "mono", evidence
    if il2cpp:
        return "il2cpp", evidence
    return "unknown", evidence


def _loader_version(root: Path, loader_id: str) -> str | None:
    marker = root / "BepInEx" / "UnityR1.loader.json"
    if loader_id == "bepinex" and _regular_file(marker):
        try:
            import json
            value = json.loads(marker.read_text(encoding="utf-8"))
            if value.get("loader") == "bepinex" and isinstance(value.get("version"), str):
                return value["version"]
        except Exception:
            pass
    log = root / "BepInEx" / "LogOutput.log"
    if loader_id == "bepinex" and _regular_file(log):
        try:
            raw = log.read_bytes()[:1024 * 1024]
            match = re.search(rb"BepInEx\s+([0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-[A-Za-z0-9][A-Za-z0-9.-]*)?)", raw, re.I)
            if match:
                return match.group(1).decode("ascii")
        except OSError:
            pass
    return None


def _loaders(root: Path) -> list[dict[str, str]]:
    found = []
    for name, markers in LOADER_MARKERS.items():
        matched = next((m for m in markers if _directory(root / m)), None)
        if matched:
            item = {"id": name, "evidence": matched}
            version = _loader_version(root, name)
            if version:
                item["version"] = version
            found.append(item)
    return found


def _game_data_dir(root: Path, exe: Path) -> Path | None:
    # Prefer conventional locations, but require actual Unity markers before
    # accepting a folder. A launcher may be renamed independently of the
    # product's <ProductName>_Data directory.
    preferred = (
        root / f"{exe.stem}_Data",
        root.parent / f"{exe.stem}_Data",
        root.parent / "Resources" / "Data",
        root.parent.parent / "Resources" / "Data",
        root.parent.parent / f"{exe.stem}_Data",
    )
    for candidate in preferred:
        if _has_unity_data_markers(candidate):
            return candidate

    discovered: dict[str, Path] = {}
    for parent in (root, root.parent, root.parent.parent):
        if not _directory(parent):
            continue
        try:
            children = list(parent.iterdir())
        except OSError:
            continue
        for candidate in children:
            if not candidate.name.casefold().endswith("_data"):
                continue
            if _has_unity_data_markers(candidate):
                discovered[str(candidate.absolute()).casefold()] = candidate

    if len(discovered) == 1:
        return next(iter(discovered.values()))
    if len(discovered) > 1:
        raise ValueError("UNITY_R1_DATA_DIRECTORY_AMBIGUOUS")
    return None


def _platform_for(path: Path, arch_source: str) -> str:
    if arch_source.startswith("pe-"):
        return "windows"
    if arch_source.startswith("elf-"):
        return "linux"
    if arch_source.startswith("macho-"):
        return "macos"
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "darwin":
        return "macos"
    return "unknown"


def _resolve_executable(value: str | os.PathLike[str]) -> Path:
    path = Path(value).expanduser().absolute()
    if _regular_file(path):
        return path
    if _directory(path) and path.suffix.casefold() == ".app":
        macos = path / "Contents" / "MacOS"
        if _directory(macos):
            for candidate in sorted(macos.iterdir(), key=lambda p: p.name.casefold()):
                if _regular_file(candidate) and binary_architecture(candidate)[0] != "unknown":
                    return candidate
    raise ValueError("UNITY_R1_EXECUTABLE_INVALID")


def inspect_game(executable: str | os.PathLike[str]) -> dict:
    """Inspect an installed Unity player without launching or modifying it."""
    exe = _resolve_executable(executable)
    runtime_root = exe.parent
    arch, arch_source = binary_architecture(exe)
    if arch == "unknown":
        raise ValueError("UNITY_R1_EXECUTABLE_FORMAT_UNSUPPORTED")
    platform = _platform_for(exe, arch_source)
    data_dir = _game_data_dir(runtime_root, exe)
    if data_dir is None:
        raise ValueError("UNITY_R1_DATA_DIRECTORY_NOT_FOUND")
    backend, backend_evidence = _backend(runtime_root, data_dir)
    versions = []
    version_sources = []
    version_evidence = []
    authoritative_versions = []
    secondary_versions = []
    authoritative_source = None
    for candidate in _candidate_version_files(runtime_root, data_dir, exe):
        found = _read_version(candidate)
        if not found:
            continue
        relative = _evidence_path(candidate, runtime_root)
        role = _version_source_role(candidate, data_dir)
        version_evidence.append({"source": relative, "role": role, "versions": found})
        target = authoritative_versions if role == "authoritative" else secondary_versions
        for version in found:
            if version not in versions:
                versions.append(version)
                version_sources.append(relative)
            if version not in target:
                target.append(version)

    if authoritative_versions:
        if len(authoritative_versions) == 1:
            unity_version = authoritative_versions[0]
            version_confidence = "exact"
            authoritative_source = next(
                (item["source"] for item in version_evidence
                 if item["role"] == "authoritative" and unity_version in item["versions"]),
                None,
            )
        else:
            unity_version = None
            version_confidence = "authoritative-conflict"
    elif secondary_versions:
        if len(secondary_versions) == 1:
            unity_version = secondary_versions[0]
            version_confidence = "secondary-only"
        else:
            unity_version = None
            version_confidence = "secondary-conflicts"
    else:
        unity_version = None
        version_confidence = "unknown-or-ambiguous"
    loaders = _loaders(runtime_root)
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
    detection_reasons = []
    if version_confidence == "unknown-or-ambiguous":
        detection_reasons.append("unity-version-not-found")
    elif version_confidence == "secondary-only":
        detection_reasons.append("unity-version-secondary-evidence-only")
    elif version_confidence == "secondary-conflicts":
        detection_reasons.append("unity-version-secondary-conflict")
    elif version_confidence == "authoritative-conflict":
        detection_reasons.append("unity-version-authoritative-conflict")
    if backend == "unknown":
        detection_reasons.append("runtime-not-found")
    elif backend == "ambiguous":
        detection_reasons.append("runtime-conflict")
    if arch == "unknown":
        detection_reasons.append("architecture-not-found")
    if platform == "unknown":
        detection_reasons.append("platform-not-found")
    if not exe_sha256:
        detection_reasons.append("executable-hash-unavailable")

    exact_detection = bool(
        unity_version and version_confidence == "exact"
        and backend in {"mono", "il2cpp"} and arch != "unknown"
        and platform != "unknown" and exe_sha256
    )
    return {
        "schema": "unity-r1-probe-v1",
        "executable": str(exe),
        "game_root": str(runtime_root),
        "data_directory": str(data_dir),
        "platform": platform,
        "unity_version": unity_version,
        "unity_versions_found": versions,
        "version_sources": version_sources,
        "version_evidence": version_evidence,
        "version_confidence": version_confidence,
        "authoritative_version_source": authoritative_source,
        "detection_reasons": detection_reasons,
        "generation": "legacy" if version_major is not None and version_major < 2017 else "modern-or-unknown",
        "backend": backend,
        "backend_evidence": backend_evidence,
        "architecture": arch,
        "architecture_evidence": arch_source,
        "loaders": loaders,
        "executable_sha256": exe_sha256,
        "detection": "identified" if exact_detection else "partial",
        "compatibility": "detected-not-certified",
        "installable": False,
        "limitations": ["Detection does not certify loader, runtime, text capture, or rendering compatibility."],
    }
