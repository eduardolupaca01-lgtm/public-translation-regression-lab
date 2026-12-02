"""Evidence-based Unity compatibility profiles and explicit pilot eligibility."""
from __future__ import annotations


SUPPORTED_LOADER = "bepinex"
SUPPORTED_LOADER_VERSION = "5.4.23.6"
SUPPORTED_BACKEND = "mono"
SUPPORTED_PLATFORMS = {"windows"}
SUPPORTED_ARCHITECTURES = {"x86", "x64"}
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
        loader_key = "+".join(sorted(
            "{}@{}".format(item.get("id", "unknown"), item.get("version") or "unknown")
            for item in loaders
        ))
    else:
        # The first E1 native profile installs this pinned loader when absent.
        loader_key = "{}@{}".format(SUPPORTED_LOADER, SUPPORTED_LOADER_VERSION)
    return "platform={};unity={};backend={};arch={};loader={}".format(platform, version, backend, arch, loader_key)


def evaluate_profile(report: dict, certified_profiles: set[str] | None = None) -> dict:
    key = profile_key(report)
    certified = certified_profiles or set()
    game_hash = report.get("executable_sha256")
    base_evidence = (
        isinstance(report.get("unity_version"), str)
        and bool(report.get("unity_version"))
        and report.get("version_confidence") == "exact"
        and report.get("platform") in IDENTIFIABLE_PLATFORMS
        and report.get("backend") in IDENTIFIABLE_BACKENDS
        and report.get("architecture") in IDENTIFIABLE_ARCHITECTURES
        and isinstance(game_hash, str)
        and len(game_hash) == 64
        and all(char in "0123456789abcdef" for char in game_hash)
    )
    loaders = report.get("loaders") or []
    loader_ids = {item.get("id") for item in loaders}
    has_other_loader = any(item not in {SUPPORTED_LOADER} for item in loader_ids)
    has_supported_loader = any(
        item.get("id") == SUPPORTED_LOADER and item.get("version") == SUPPORTED_LOADER_VERSION
        for item in loaders
    )
    no_loader = not loaders
    implementation_match = (
        report.get("platform") in SUPPORTED_PLATFORMS
        and report.get("backend") == SUPPORTED_BACKEND
        and report.get("architecture") in SUPPORTED_ARCHITECTURES
        and (no_loader or has_supported_loader)
        and not has_other_loader
    )
    pilot_available = bool(base_evidence and implementation_match)
    is_certified = bool(pilot_available and key in certified)
    if is_certified:
        state = "certified"
    elif pilot_available:
        state = "pilot-eligible"
    elif base_evidence:
        state = "detected-not-supported-by-current-adapter"
    else:
        state = "incomplete-evidence"

    reasons = []
    if not base_evidence:
        reasons.append("Exact Unity version, platform, runtime, architecture and executable hash evidence is required.")
    if base_evidence and not implementation_match:
        reasons.append("The first native adapter supports Windows Mono x86/x64 with BepInEx 5.4.23.6; this detected profile needs a separate adapter and acceptance.")
    if pilot_available and not is_certified:
        reasons.append("This profile is not certified. Installation is allowed only through an explicit, reversible pilot confirmation.")
    if is_certified:
        reasons.append("This exact runtime profile has a complete real-game acceptance receipt.")

    return {
        "schema": "unity-e1-profile-v1",
        "key": key,
        "state": state,
        "installable": is_certified,
        "pilot_available": pilot_available,
        "requires_pilot_confirmation": bool(pilot_available and not is_certified),
        "reasons": reasons,
    }
