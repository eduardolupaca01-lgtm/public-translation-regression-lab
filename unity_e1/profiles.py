"""Evidence-based compatibility profiles. Detection is never certification."""

SUPPORTED_MONO_LOADER = "bepinex@5.4.23.6"


def profile_key(report: dict) -> str:
    version = report.get("unity_version") or "unknown"
    platform = report.get("platform") or "unknown"
    backend = report.get("backend") or "unknown"
    arch = report.get("architecture") or "unknown"
    loaders = "+".join(sorted(
        "{}@{}".format(x.get("id", "unknown"), x.get("version") or "unknown")
        for x in report.get("loaders", [])
    )) or "none"
    return "platform={};unity={};backend={};arch={};loader={}".format(platform, version, backend, arch, loaders)


def evaluate_profile(report: dict, certified_profiles: set[str] | None = None) -> dict:
    key = profile_key(report)
    certified = certified_profiles or set()
    base_evidence = (
        report.get("platform") in {"windows", "linux", "macos"}
        and report.get("unity_version") is not None
        and report.get("backend") in {"mono", "il2cpp"}
        and report.get("architecture") in {"x86", "x64", "arm64", "universal"}
    )
    loaders = report.get("loaders", [])
    has_supported_loader = any(
        "{}@{}".format(item.get("id"), item.get("version")) == SUPPORTED_MONO_LOADER
        for item in loaders
    )
    implementation_match = (
        report.get("backend") == "mono"
        and report.get("platform") in {"windows", "linux", "macos"}
        and report.get("architecture") in {"x86", "x64", "universal"}
        and has_supported_loader
    )
    installable = bool(base_evidence and implementation_match and key in certified)
    if not base_evidence:
        state = "incomplete-evidence"
    elif installable:
        state = "certified"
    else:
        state = "detected-not-certified"
    reasons = []
    if not base_evidence:
        reasons.append("Unity version, platform, runtime or executable architecture is not fully identified.")
    if base_evidence and not has_supported_loader:
        reasons.append("The initial native adapter requires the exact BepInEx 5.4.23.6 Mono loader profile.")
    if base_evidence and implementation_match and key not in certified:
        reasons.append("No real-game acceptance receipt exists for this exact version/runtime/architecture/loader profile.")
    if report.get("backend") == "il2cpp":
        reasons.append("IL2CPP is detected but its separate native adapter has not passed acceptance.")
    return {
        "schema": "unity-e1-profile-v1",
        "key": key,
        "state": state,
        "installable": installable,
        "reasons": reasons,
    }
