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
    evidence = (
        isinstance(report.get("unity_version"), str) and bool(report.get("unity_version"))
        and report.get("version_confidence") == "exact"
        and report.get("platform") in IDENTIFIABLE_PLATFORMS
        and report.get("backend") in IDENTIFIABLE_BACKENDS
        and report.get("architecture") in IDENTIFIABLE_ARCHITECTURES
        and isinstance(digest, str) and len(digest) == 64
        and all(c in "0123456789abcdef" for c in digest)
    )
    loaders = report.get("loaders") or []
    ids = {x.get("id") for x in loaders}
    other_loader = any(x != SUPPORTED_LOADER for x in ids)
    mono_loader = any(x.get("id") == SUPPORTED_LOADER and x.get("version") == SUPPORTED_MONO_LOADER_VERSION for x in loaders)
    il2cpp_loader = any(x.get("id") == SUPPORTED_LOADER and x.get("version") == SUPPORTED_IL2CPP_LOADER_VERSION for x in loaders)
    mono = report.get("platform") == "windows" and report.get("backend") == "mono" and report.get("architecture") in {"x86", "x64"} and not other_loader and (not loaders or mono_loader)
    il2cpp = report.get("platform") in {"windows", "linux"} and report.get("backend") == "il2cpp" and report.get("architecture") == "x64" and not other_loader and il2cpp_loader
    match = mono or il2cpp
    pilot = bool(evidence and match)
    is_certified = bool(pilot and key in certified)
    state = "certified" if is_certified else "pilot-eligible" if pilot else "detected-not-supported-by-current-adapter" if evidence else "incomplete-evidence"
    reasons = []
    if not evidence:
        reasons.append("Exact Unity version, platform, runtime, architecture and executable hash evidence is required.")
    if evidence and not match:
        reasons.append("Native scope: Windows Mono x86/x64 with BepInEx 5.4.23.6; Windows/Linux IL2CPP x64 with existing BepInEx 6.0.0-be.793.")
    if pilot and not is_certified:
        reasons.append("This profile is not certified; installation requires an explicit reversible pilot confirmation.")
    if is_certified:
        reasons.append("This exact runtime profile has a complete real-game acceptance receipt.")
    return {
        "schema": "unity-e1-profile-v1", "key": key, "state": state,
        "installable": is_certified, "pilot_available": pilot,
        "requires_pilot_confirmation": bool(pilot and not is_certified), "reasons": reasons,
    }
