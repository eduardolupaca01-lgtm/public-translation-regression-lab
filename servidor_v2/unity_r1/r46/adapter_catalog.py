"""R46 exact-profile composite adapter catalog for Unity.

This is a selector and evidence contract, not a universal runtime injector.
Only previously approved resource-transaction profiles can become install-ready.
Native surface bridges remain owner-integrated prototypes until compiled and
certified against the exact game SDK/runtime.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r39"))
sys.path.insert(0, str(HERE.parent / "r2"))
from adapter_registry import (
    API_COMPILE_VERSIONS,
    CONTENT_ROLES,
    RESOURCE_READERS,
    SCHEMA as R39_SCHEMA,
    SURFACE_DEFINITIONS,
)
from unity_pipeline import version_profile

SCHEMA = "ia-unity-r46-composite-adapter-catalog-v1"
VERSION_RE = re.compile(r"^\d{1,4}\.\d{1,2}\.\d{1,4}[abfp]\d+(?:c\d+)?$")
HASH_RE = re.compile(r"^[a-f0-9]{64}$")
BACKENDS = ("mono", "il2cpp")
ARCHITECTURES = ("x86", "x64")

# These are the only resource-install routes admitted by the existing R36
# approval package. They are exact game profiles, not Unity-family adapters.
EXACT_RESOURCE_PROFILES = (
    {
        "id": "dfu-2019.4.40f1-cve2025-x64-mono",
        "game": "Daggerfall Unity",
        "executable": "DaggerfallUnity.exe",
        "unity_version": "2019.4.40f1",
        "family_group": "transitional",
        "backend": "mono",
        "architecture": "x64",
        "route": "r36-mono",
        "adapter_kind": "pinned-resource-transaction",
        "resource_contract": "DaggerfallUnity_Data/StreamingAssets/Text",
        "approved_units": 45,
        "approval_schema": "ia-unity-r36-approval-v1",
        "evidence": {
            "r32_run": "46555510047",
            "r34_native_run": "46560956324",
            "r35_run": "46567908180",
            "native_render_certified": False,
        },
    },
    {
        "id": "dfu-2019.4.40f1-cve2025-x86-legacy",
        "game": "Daggerfall Unity",
        "executable": "DaggerfallUnity.exe",
        "unity_version": "2019.4.40f1",
        "family_group": "transitional",
        "backend": "mono",
        "architecture": "x86",
        "route": "r32-mono-legacy",
        "adapter_kind": "legacy-pinned-resource-transaction",
        "resource_contract": "DaggerfallUnity_Data/StreamingAssets/Text",
        "approved_units": 42,
        "approval_schema": "ia-unity-r32-approval-v1",
        "evidence": {
            "r32_run": "46555510047",
            "r34_native_run": None,
            "r35_run": "46567908180",
            "native_render_certified": False,
        },
    },
    {
        "id": "chopchop-2020.3.12f1-08alpha-x64-il2cpp",
        "game": "Chop Chop",
        "executable": "Chop Chop.exe",
        "unity_version": "2020.3.12f1",
        "family_group": "transitional",
        "backend": "il2cpp",
        "architecture": "x64",
        "route": "r36-il2cpp",
        "adapter_kind": "pinned-addressables-resource-transaction",
        "resource_contract": "Chop Chop_Data/StreamingAssets/aa/catalog.json + approved bundles",
        "approved_units": 30,
        "approval_schema": "ia-unity-r36-approval-v1",
        "evidence": {
            "r29_run": "46511673646",
            "r28_native_run": "46530166287",
            "r30_run": "46541930993",
            "r31_run": "46546873550",
            "r35_run": "46567908180",
            "native_render_certified": False,
        },
    },
)

SURFACE_TOKENS = {
    "surface.guitext": "GUIText",
    "surface.textmesh": "TextMesh",
    "surface.imgui": "IMGUI",
    "surface.ugui": "uGUI",
    "surface.tmp": "TMP-if-present",
    "surface.ui_toolkit": "UI-Toolkit-if-present",
}

def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

def catalog_sha256():
    return hashlib.sha256(_canonical({
        "schema": SCHEMA,
        "profiles": list(EXACT_RESOURCE_PROFILES),
        "r39_schema": R39_SCHEMA,
    })).hexdigest()

def validate_catalog():
    seen = set()
    for row in EXACT_RESOURCE_PROFILES:
        required = {
            "id", "game", "executable", "unity_version", "family_group",
            "backend", "architecture", "route", "adapter_kind",
            "resource_contract", "approved_units", "approval_schema", "evidence",
        }
        if set(row) != required:
            raise ValueError("UNITY_R46_PROFILE_FIELDS")
        if row["id"] in seen:
            raise ValueError("UNITY_R46_DUPLICATE_PROFILE")
        seen.add(row["id"])
        profile = version_profile(row["unity_version"])
        if profile["group"] != row["family_group"] or profile["prerelease"]:
            raise ValueError("UNITY_R46_PROFILE_VERSION")
        if row["backend"] not in BACKENDS or row["architecture"] not in ARCHITECTURES:
            raise ValueError("UNITY_R46_PROFILE_TARGET")
        if row["route"] not in ("r36-mono", "r32-mono-legacy", "r36-il2cpp"):
            raise ValueError("UNITY_R46_PROFILE_ROUTE")
        if type(row["approved_units"]) is not int or row["approved_units"] <= 0:
            raise ValueError("UNITY_R46_PROFILE_UNITS")
        if row["evidence"].get("native_render_certified") is not False:
            raise ValueError("UNITY_R46_FALSE_NATIVE_CERTIFICATION")
    return True

def _strict_bool(value, name):
    if type(value) is not bool:
        raise ValueError("UNITY_R46_INVALID_" + name.upper())
    return value

def _profile_match(version, backend, architecture, executable_name):
    matches = [
        row for row in EXACT_RESOURCE_PROFILES
        if (row["unity_version"], row["backend"], row["architecture"], row["executable"].casefold())
        == (version, backend, architecture, executable_name.casefold())
    ]
    if len(matches) > 1:
        raise ValueError("UNITY_R46_PROFILE_AMBIGUOUS")
    return matches[0] if matches else None

def _surface_rows(profile, package_presence, control_presence):
    candidate_tokens = set(profile["candidate_surfaces"]) if profile else set()
    rows = []
    for definition in SURFACE_DEFINITIONS:
        surface_id = definition["id"]
        candidate = definition["profile_token"] in candidate_tokens
        package = package_presence.get(surface_id)
        control = control_presence.get(surface_id)
        if not candidate:
            state = "not_candidate_in_version_profile"
        elif definition["package_required"] and package is None:
            state = "candidate_package_not_verified"
        elif definition["package_required"] and package is False:
            state = "package_not_present"
        elif control is True:
            state = "control_observed"
        elif control is False:
            state = "package_or_surface_present_control_not_observed"
        else:
            state = "candidate_not_observed"
        rows.append({
            "id": surface_id,
            "name": definition["name"],
            "version_candidate": candidate,
            "package_required": definition["package_required"],
            "package_presence": "unknown" if package is None else ("present" if package else "absent"),
            "control_presence": "unknown" if control is None else ("observed" if control else "not_observed"),
            "state": state,
            "bridge_state": definition["adapter_state"],
            "native_render_certified": False,
            "installable_surface_adapter": False,
        })
    return rows

def resolve_adapter(
    unity_version,
    backend,
    architecture,
    executable_name,
    *,
    steam_detected=False,
    owner_receipt_verified=False,
    resource_inventory_verified=False,
    adapter_payload_verified=False,
    installation_conflict=False,
    package_presence=None,
    control_presence=None,
):
    """Resolve exact profile and surface modules without guessing or patching."""
    validate_catalog()
    if not isinstance(unity_version, str) or not VERSION_RE.fullmatch(unity_version):
        raise ValueError("UNITY_R46_INVALID_VERSION")
    if not isinstance(backend, str) or backend.strip().lower() not in BACKENDS:
        raise ValueError("UNITY_R46_INVALID_BACKEND")
    if not isinstance(architecture, str) or architecture.strip().lower() not in ("x86", "x64", "arm64"):
        raise ValueError("UNITY_R46_INVALID_ARCHITECTURE")
    if not isinstance(executable_name, str) or not executable_name.strip() or len(executable_name) > 260:
        raise ValueError("UNITY_R46_INVALID_EXECUTABLE_NAME")

    backend = backend.strip().lower()
    architecture = architecture.strip().lower()
    steam = _strict_bool(steam_detected, "steam_detected")
    owner = _strict_bool(owner_receipt_verified, "owner_receipt_verified")
    inventory = _strict_bool(resource_inventory_verified, "resource_inventory_verified")
    payload = _strict_bool(adapter_payload_verified, "adapter_payload_verified")
    conflict = _strict_bool(installation_conflict, "installation_conflict")
    package_presence = {} if package_presence is None else package_presence
    control_presence = {} if control_presence is None else control_presence
    if not isinstance(package_presence, dict) or not isinstance(control_presence, dict):
        raise ValueError("UNITY_R46_SURFACE_EVIDENCE_INVALID")
    for mapping in (package_presence, control_presence):
        for key, value in mapping.items():
            if key not in SURFACE_TOKENS or type(value) is not bool:
                raise ValueError("UNITY_R46_SURFACE_EVIDENCE_INVALID")

    profile = version_profile(unity_version)
    exact = _profile_match(unity_version, backend, architecture, executable_name)
    reasons = []
    if profile["group"] in ("preview", "unclassified") or profile["prerelease"]:
        reasons.append("UNITY_R46_VERSION_FAMILY_HELD")
    if architecture == "arm64":
        reasons.append("UNITY_R46_ARCHITECTURE_NOT_SUPPORTED")
    if steam:
        reasons.append("UNITY_R46_STORE_ROUTE_REQUIRES_SEPARATE_REVIEW")
    if conflict:
        reasons.append("UNITY_R46_INSTALLATION_CONFLICT")
    if exact is None:
        reasons.append("UNITY_R46_NO_EXACT_RESOURCE_ADAPTER")
    else:
        if not owner:
            reasons.append("UNITY_R46_OWNER_RECEIPT_REQUIRED")
        if not inventory:
            reasons.append("UNITY_R46_RESOURCE_INVENTORY_REQUIRED")
        if not payload:
            reasons.append("UNITY_R46_APPROVED_PAYLOAD_NOT_VERIFIED")

    surfaces = _surface_rows(profile, package_presence, control_presence)

    install_allowed = bool(
        exact is not None and owner and inventory and payload
        and not steam and not conflict and not reasons
    )
    hard_hold = any(code in {
        "UNITY_R46_VERSION_FAMILY_HELD",
        "UNITY_R46_ARCHITECTURE_NOT_SUPPORTED",
        "UNITY_R46_STORE_ROUTE_REQUIRES_SEPARATE_REVIEW",
        "UNITY_R46_INSTALLATION_CONFLICT",
    } for code in reasons)
    if hard_hold:
        decision = "profile_held"
    elif exact is None:
        decision = "candidate_profile_only"
    elif install_allowed:
        decision = "exact_resource_profile_ready"
    else:
        decision = "exact_profile_evidence_incomplete"
    route = exact["route"] if exact and not hard_hold else "diagnostic_only"

    if backend == "mono":
        runtime = {
            "id": "runtime.mono",
            "state": "owner_native_adapter_required",
            "route": exact["route"] if exact else "none",
            "runtime_hook_installed": False,
            "general_install_supported": False,
        }
    else:
        runtime = {
            "id": "runtime.il2cpp",
            "state": "fixed_profile_routes_only",
            "route": exact["route"] if exact else "none",
            "runtime_hook_installed": False,
            "general_install_supported": False,
        }

    return {
        "schema": SCHEMA,
        "catalog_sha256": catalog_sha256(),
        "profile": {
            "version": unity_version,
            "family": profile["family"],
            "group": profile["group"],
            "backend": backend,
            "architecture": architecture,
            "executable_name": executable_name,
            "steam_detected": steam,
        },
        "decision": decision,
        "route": route,
        "exact_adapter": dict(exact) if exact else None,
        "reason_codes": reasons,
        "runtime_adapter": runtime,
        "surface_adapters": surfaces,
        "resource_readers": [
            {"id": row["id"], "state": row["state"], "scope": row["scope"]}
            for row in RESOURCE_READERS
        ],
        "content_roles": [
            {"id": row["id"], "state": row["state"], "scope": row["scope"]}
            for row in CONTENT_ROLES
        ],
        "compile_evidence": {
            "mono_x64_reference_versions": list(API_COMPILE_VERSIONS),
            "il2cpp_general_compile_certified": False,
            "surface_count": len(SURFACE_DEFINITIONS),
        },
        "install_allowed": install_allowed,
        "automatic_game_patch_enabled": False,
        "native_render_certified": False,
        "general_install_supported": False,
        "interpretation": (
            "The catalog selects only exact pinned resource profiles. Version-family surfaces are "
            "candidates, not installed controls. Mono/IL2CPP runtime hooks and native presentation "
            "remain separate owner-authorized gates. No adapter is selected by a nearby version."
        ),
    }

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="Unity R46 exact-profile composite adapter resolver")
    parser.add_argument("--version", required=True)
    parser.add_argument("--backend", required=True)
    parser.add_argument("--arch", required=True)
    parser.add_argument("--exe-name", required=True)
    parser.add_argument("--steam-detected", action="store_true")
    parser.add_argument("--owner-receipt-verified", action="store_true")
    parser.add_argument("--resource-inventory-verified", action="store_true")
    parser.add_argument("--adapter-payload-verified", action="store_true")
    parser.add_argument("--installation-conflict", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = resolve_adapter(
            args.version, args.backend, args.arch, args.exe_name,
            steam_detected=args.steam_detected,
            owner_receipt_verified=args.owner_receipt_verified,
            resource_inventory_verified=args.resource_inventory_verified,
            adapter_payload_verified=args.adapter_payload_verified,
            installation_conflict=args.installation_conflict,
        )
    except ValueError as error:
        print("UNITY_R46_INVALID_INPUT:" + str(error), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
