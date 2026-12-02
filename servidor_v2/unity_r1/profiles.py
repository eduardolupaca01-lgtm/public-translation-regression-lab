"""Evidence-based Unity compatibility profiles and explicit pilot eligibility."""
from __future__ import annotations
SUPPORTED_LOADER = "bepinex"
SUPPORTED_MONO_LOADER_VERSION = "5.4.23.6"
SUPPORTED_IL2CPP_LOADER_VERSION = "6.0.0-be.793"
IDENTIFIABLE_PLATFORMS = {"windows", "linux", "macos"}
IDENTIFIABLE_BACKENDS = {"mono", "il2cpp"}
IDENTIFIABLE_ARCHITECTURES = {"x86", "x64", "arm32", "arm64", "universal"}


def profile_key(report: dict) -> str:
    version = report.get("unity_version") or "unknown"
    platform = report.get("platform") or "unknown"
    backend = report.get("backend") or "unknown"
    arch = report.get("architecture") or "unknown"
    loaders = report.get("loaders") or []
    if loaders:
        loader_key = "+".join(sorted("{}@{}".format(x.get("id", "unknown"), x.get("version") or "unknown") for x in loaders))
    elif backend == "mono":
        loader_key = "{}@{}".format(SUPPORTED_LOADER, SUPPORTED_MONO_LOADER_VERSION)
    else:
        loader_key = "{}@unknown".format(SUPPORTED_LOADER)
    return "platform={};unity={};backend={};arch={};loader={}".format(platform, version, backend, arch, loader_key)


def evaluate_profile(report: dict, certified_profiles: set[str] | None = None) -> dict:
    key = profile_key(report)
    certified = certified_profiles or set()
    digest = report.get("executable_sha256")
    digest_valid = (
        isinstance(digest, str) and len(digest) == 64
        and all(c in "0123456789abcdef" for c in digest)
    )
    platform_valid = report.get("platform") in IDENTIFIABLE_PLATFORMS
    backend_valid = report.get("backend") in IDENTIFIABLE_BACKENDS
    architecture_valid = report.get("architecture") in IDENTIFIABLE_ARCHITECTURES
    core_evidence = platform_valid and backend_valid and architecture_valid and digest_valid

    unity_version = report.get("unity_version")
    version_confidence = report.get("version_confidence")
    version_exact = isinstance(unity_version, str) and bool(unity_version) and version_confidence == "exact"
    version_major = None
    if isinstance(unity_version, str):
        try:
            version_major = int(unity_version.split(".", 1)[0])
        except (ValueError, IndexError):
            pass

    loaders = report.get("loaders") or []
    ids = {x.get("id") for x in loaders}
    other_loader = any(x != SUPPORTED_LOADER for x in ids)
    mono_loader = any(
        x.get("id") == SUPPORTED_LOADER and x.get("version") == SUPPORTED_MONO_LOADER_VERSION
        for x in loaders
    )
    il2cpp_loader = any(
        x.get("id") == SUPPORTED_LOADER and x.get("version") == SUPPORTED_IL2CPP_LOADER_VERSION
        for x in loaders
    )
    version_conflict = version_confidence in {"authoritative-conflict", "secondary-conflicts"}
    legacy_mono = (
        report.get("backend") == "mono"
        and version_confidence in {"exact", "secondary-only"}
        and version_major is not None
        and version_major < 5
    )
    mono_version_floor_proven = mono_loader or (
        version_confidence in {"exact", "secondary-only"}
        and version_major is not None
        and version_major >= 5
    )
    mono = (
        report.get("platform") == "windows"
        and report.get("backend") == "mono"
        and report.get("architecture") in {"x86", "x64"}
        and not other_loader
        and (not loaders or mono_loader)
        and mono_version_floor_proven
        and not legacy_mono
    )
    il2cpp = (
        report.get("platform") in {"windows", "linux"}
        and report.get("backend") == "il2cpp"
        and report.get("architecture") == "x64"
        and not other_loader
        and il2cpp_loader
    )
    match = mono or il2cpp
    pilot = bool(core_evidence and match and not version_conflict)
    is_certified = bool(pilot and version_exact and key in certified)

    if is_certified:
        state = "certified"
    elif pilot:
        state = "pilot-eligible"
    elif not core_evidence or version_conflict or (
        report.get("backend") == "mono" and not mono_version_floor_proven and not legacy_mono
    ):
        state = "incomplete-evidence"
    else:
        state = "detected-not-supported-by-current-adapter"

    reasons = []
    if not platform_valid:
        reasons.append("The executable platform could not be identified reliably.")
    if not backend_valid:
        reasons.append("Mono or IL2CPP could not be identified unambiguously.")
    if not architecture_valid:
        reasons.append("The executable architecture could not be identified reliably.")
    if not digest_valid:
        reasons.append("A complete executable SHA-256 is required before any pilot.")
    if version_confidence == "authoritative-conflict":
        reasons.append("Authoritative Unity version sources conflict; installation is blocked until the conflict is resolved.")
    elif version_confidence == "secondary-conflicts":
        reasons.append("Secondary Unity version sources conflict; installation is blocked until the version can be established.")
    elif report.get("backend") == "mono" and legacy_mono:
        reasons.append(
            "This Mono game reports Unity older than 5.0; the current BepInEx 5 adapter is not enabled for that legacy generation."
        )
    elif report.get("backend") == "mono" and not mono_version_floor_proven:
        reasons.append(
            "The Unity version could not be established as 5.0 or newer, and no verified BepInEx 5 loader is present. Mono installation is blocked to avoid applying an incompatible loader."
        )
    elif not version_exact:
        if unity_version:
            reasons.append(
                "Unity version evidence is secondary; this profile is pilot-only and cannot be certified."
            )
        else:
            reasons.append(
                "The exact Unity version was not found. A reversible pilot is allowed only when the existing loader independently proves the runtime is supported."
            )
    if core_evidence and not match and not legacy_mono:
        reasons.append(
            "Native scope: Windows Mono x86/x64 with BepInEx 5.4.23.6; Windows/Linux IL2CPP x64 with existing BepInEx 6.0.0-be.793."
        )
    if pilot and not is_certified:
        reasons.append(
            "This exact runtime profile is not certified; installation requires explicit confirmation of a separate reversible pilot copy."
        )
    if is_certified:
        reasons.append("This exact runtime profile has a complete real-game acceptance receipt.")

    return {
        "schema": "unity-r1-profile-v1",
        "key": key,
        "state": state,
        "installable": is_certified,
        "pilot_available": pilot,
        "requires_pilot_confirmation": bool(pilot and not is_certified),
        "reasons": reasons,
    }
