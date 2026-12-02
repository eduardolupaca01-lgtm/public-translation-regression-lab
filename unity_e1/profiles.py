"""Evidence-based compatibility profiles. Detection is never certification."""

def profile_key(report: dict) -> str:
    version = report.get("unity_version") or "unknown"
    backend = report.get("backend") or "unknown"
    arch = report.get("architecture") or "unknown"
    loaders = "+".join(sorted(x.get("id", "unknown") for x in report.get("loaders", []))) or "none"
    return "unity={};backend={};arch={};loader={}".format(version, backend, arch, loaders)


def evaluate_profile(report: dict, certified_profiles: set[str] | None = None) -> dict:
    key = profile_key(report)
    certified = certified_profiles or set()
    valid = report.get("unity_version") is not None and report.get("backend") in {"mono", "il2cpp"} and report.get("architecture") in {"x86", "x64", "arm64"}
    return {
        "schema": "unity-e1-profile-v1",
        "key": key,
        "state": "certified" if valid and key in certified else "detected-not-certified" if valid else "incomplete-evidence",
        "installable": bool(valid and key in certified),
        "reasons": [] if valid and key in certified else ["No real-game acceptance receipt exists for this exact version/runtime/architecture/loader profile."],
    }
