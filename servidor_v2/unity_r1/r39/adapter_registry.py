"""R39 metadata-only capability registry for Unity adapters.

This module never opens a game, reads game files, installs a bridge, or authorizes
a patch. Version-family surfaces are candidates, not observations from a game.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r2"))
from unity_pipeline import version_profile

SCHEMA = "ia-unity-r39-capability-registry-v1"
SUPPORTED_BACKENDS = ("mono", "il2cpp")
SUPPORTED_ARCHITECTURES = ("x86", "x64")

SURFACE_DEFINITIONS = (
    {
        "id": "surface.guitext",
        "name": "GUIText",
        "profile_token": "GUIText",
        "package_required": False,
        "scope": "Legacy API; compile only against an SDK that still exposes it.",
        "adapter_state": "owner_opt_in_prototype",
        "source": "r2/NativeSurfaces.cs",
    },
    {
        "id": "surface.textmesh",
        "name": "TextMesh",
        "profile_token": "TextMesh",
        "package_required": False,
        "scope": "Native TextMesh control; owner supplies fit and reveal callbacks.",
        "adapter_state": "owner_opt_in_prototype",
        "source": "r2/NativeSurfaces.cs",
    },
    {
        "id": "surface.imgui",
        "name": "IMGUI",
        "profile_token": "IMGUI",
        "package_required": False,
        "scope": "Must use the game's original OnGUI draw path and preserve its action.",
        "adapter_state": "owner_opt_in_prototype",
        "source": "r2/NativeSurfaces.cs",
    },
    {
        "id": "surface.ugui",
        "name": "uGUI",
        "profile_token": "uGUI",
        "package_required": False,
        "scope": "Native UI Text; editable controls are excluded and reflow is owner-authorized.",
        "adapter_state": "owner_opt_in_prototype",
        "source": "r2/NativeSurfaces.cs",
    },
    {
        "id": "surface.tmp",
        "name": "TextMesh Pro",
        "profile_token": "TMP-if-present",
        "package_required": True,
        "scope": "Candidate only when the actual TextMesh Pro package and control are present.",
        "adapter_state": "owner_opt_in_prototype",
        "source": "r2/NativeSurfaces.cs",
    },
    {
        "id": "surface.ui_toolkit",
        "name": "UI Toolkit",
        "profile_token": "UI-Toolkit-if-present",
        "package_required": True,
        "scope": "Candidate only when the runtime package and supported control are present.",
        "adapter_state": "owner_opt_in_prototype",
        "source": "r2/NativeSurfaces.cs",
    },
)

RESOURCE_READERS = (
    {
        "id": "reader.explicit_localization_json",
        "state": "implemented_explicit_schema",
        "scope": "Only the declared unity-ia-catalog-v1 JSON schema; not arbitrary localization JSON.",
        "source": "r2/unity_pipeline.py",
    },
    {
        "id": "reader.addressables_stringtable",
        "state": "bounded_typed_candidate",
        "scope": "Local Addressables catalog StringTable locations and bounded local bundle dependencies.",
        "source": "r35/r35_catalog.py",
    },
    {
        "id": "reader.assetbundle_header",
        "state": "bounded_unitypy_inventory",
        "scope": "UnityFS, UnityRaw and UnityWeb are identified; bounded UnityPy parsing can inventory TextAsset and known surface objects in an isolated worker. Not all bundle objects or strings are extracted.",
        "source": "r40/readers.py",
    },
    {
        "id": "reader.r19_display_catalog",
        "state": "fixed_game_profile_only",
        "scope": "Pinned Daggerfall Unity display catalog rows; not a general game catalog.",
        "source": "r19_catalog/extended.py",
    },
    {
        "id": "reader.r30_typed_asset_rows",
        "state": "fixed_game_profile_only",
        "scope": "Selected pinned publisher rows with typed roundtrip; not a general asset scanner.",
        "source": "r30/r30_assets.py",
    },
    {
        "id": "reader.r36_streamingassets",
        "state": "fixed_profile_only",
        "scope": "Explicit approved paths and hashes; no generic StreamingAssets discovery.",
        "source": "r36/r36_approval.py",
    },
    {
        "id": "reader.resources_textasset",
        "state": "read_only_structured_textasset_r42",
        "scope": "R40 reads TextAsset m_Script; R41/R42 parse declared JSON/CSV/XML/TSV/YAML/gettext PO schemas or bounded plain text.",
        "source": "r40/readers.py;r41/structured.py;r42/extended.py",
    },
    {
        "id": "reader.generic_streamingassets",
        "state": "bounded_read_only_inventory_with_r42_schemas",
        "scope": "Inventory of StreamingAssets paths; reads R41 JSON/CSV/XML and R42 TSV/YAML/gettext PO schemas. Unknown schemas remain pending.",
        "source": "r40/readers.py;r41/structured.py;r42/extended.py",
    },
    {
        "id": "reader.scene_prefab_component_text",
        "state": "known_fields_plus_r45_semantic_named_collections",
        "scope": "Reads known UI fields and semantically named scalar strings plus direct string collections from MonoBehaviour type trees. Unnamed arrays, arbitrary strings and live runtime values remain unscanned.",
        "source": "r40/readers.py;r42/extended.py;r45/custom_collections.py",
    },
    {
        "id": "reader.streamingassets_structured_formats",
        "state": "explicit_json_csv_xml_tsv_yaml_gettext_po_schemas",
        "scope": "Reads declared R41 JSON/CSV/XML and R42 #unity-ia-tsv-v1 TSV, unity-ia-yaml-v1 YAML and GNU gettext PO/POT syntax. Unknown schemas remain pending.",
        "source": "r41/structured.py;r42/extended.py",
    },
    {
        "id": "reader.contextual_translation_units",
        "state": "context_safe_dedup",
        "scope": "Deduplicates exact source language and text within an explicit context_group; otherwise context is the group. Every occurrence and source location is retained.",
        "source": "r41/structured.py",
    },
    {
        "id": "reader.runtime_generated_text",
        "state": "owner_authored_template_only",
        "scope": "R12 requires an authored stable template and explicit plain values; no arbitrary string inference.",
        "source": "r12/DynamicText.cs",
    },
    {
        "id": "reader.dynamic_template_static_analysis",
        "state": "static_template_evidence_only",
        "scope": "Detects named/numeric placeholders, printf tokens and markup in extracted strings; checks token preservation without substituting or reading live runtime values.",
        "source": "r42/extended.py",
    },
    {
        "id": "reader.surface_coverage_matrix",
        "state": "version_candidate_vs_inventory_evidence",
        "scope": "R43 compares version-family surface candidates with observed serialized component type names, extracted fields and diagnostic codes. It does not certify package presence, runtime discovery or native presentation.",
        "source": "r43/surface_matrix.py;r40/readers.py",
    },
    {
        "id": "reader.surface_specific_component_fields",
        "state": "r44_per_surface_field_allowlists",
        "scope": "R44 reads declared serialized string fields for GUIText, TextMesh, uGUI, TMP and UI Toolkit types. Unknown fields and ambiguous component names are not guessed.",
        "source": "r44/surface_readers.py;r40/readers.py",
    },
    {
        "id": "reader.ui_toolkit_uxml",
        "state": "bounded_uxml_attribute_reader",
        "scope": "R44 reads only allowlisted text/label/tooltip/title/placeholder/value attributes on known UI Toolkit UXML elements. Binding expressions and custom controls remain pending.",
        "source": "r44/surface_readers.py;r40/readers.py",
    },
    {
        "id": "reader.custom_component_string_collections",
        "state": "r45_semantic_named_string_collection_allowlist",
        "scope": "Reads direct string/byte elements only from collections whose own field name passes the semantic player-facing allowlist. Arrays of records are inspected by each record's own field names; arbitrary arrays are not inferred.",
        "source": "r45/custom_collections.py;r40/readers.py",
    },
    {
        "id": "reader.composite_adapter_catalog",
        "state": "r46_exact_profile_manifest_selector",
        "scope": "Selects only exact pinned Mono/IL2CPP resource-transaction profiles after owner receipt, resource inventory and payload verification. Surface candidates and runtime bridges remain separate; no nearby-version fallback.",
        "source": "r46/adapter_catalog.py;r36/r36_router.py;r36/r36_approval.py",
    },
    {
        "id": "reader.visual_ocr",
        "state": "qa_only",
        "scope": "Visual reading for bounded QA; does not install or replace text in the running game.",
        "source": "r25_win/windows_ocr.py",
    },
)

CONTENT_ROLES = (
    {
        "id": "content.dialogue",
        "state": "owner_authored_pagination_only",
        "scope": "R11 pagination requires an authored dialogue owner; not a universal dialogue hook.",
        "source": "r11/DialoguePager.cs",
    },
    {
        "id": "content.dynamic_values",
        "state": "static_template_candidate_analysis",
        "scope": "R12 remains owner-authored runtime binding; R42 only identifies placeholder/markup templates in static extracted strings and never reads live values.",
        "source": "r12/DynamicText.cs;r42/extended.py",
    },
    {
        "id": "content.menus",
        "state": "fixed_game_catalog_only",
        "scope": "R19 menu rows belong to a pinned display catalog.",
        "source": "r19_catalog/extended.py",
    },
    {
        "id": "content.notifications",
        "state": "fixed_game_catalog_only",
        "scope": "R19 notification rows belong to a pinned display catalog.",
        "source": "r19_catalog/extended.py",
    },
    {
        "id": "content.options",
        "state": "fixed_game_catalog_only",
        "scope": "R19 option rows are fixed keys; generic Dropdown and TMP_Dropdown coverage is not established.",
        "source": "r19_catalog/extended.py",
    },
    {
        "id": "content.choices",
        "state": "qa_visual_and_fixed_rows_only",
        "scope": "R30 includes bounded visual QA and selected fixed resource rows; no general runtime choice hook.",
        "source": "r30/choice_reader.py",
    },
    {
        "id": "content.hud",
        "state": "owner_authored_template_only",
        "scope": "Dynamic HUD values require explicit authored templates and owner binding.",
        "source": "r12/DynamicText.cs",
    },
    {
        "id": "content.tooltips",
        "state": "semantic_custom_field_candidates_only",
        "scope": "R42 can inventory semantically named tooltip fields in readable MonoBehaviour type trees; no universal runtime tooltip hook.",
        "source": "r42/extended.py",
    },
    {
        "id": "content.subtitles",
        "state": "semantic_custom_field_candidates_only",
        "scope": "R42 can inventory semantically named subtitle fields in readable MonoBehaviour type trees; no live subtitle discovery or presentation certification.",
        "source": "r42/extended.py",
    },
    {
        "id": "content.custom_components",
        "state": "semantic_string_field_allowlist_only",
        "scope": "R42 scans only semantically named player-facing string fields in readable MonoBehaviour type trees; it does not infer arbitrary fields or install a runtime adapter.",
        "source": "r40/readers.py;r42/extended.py",
    },
)

API_COMPILE_VERSIONS = (
    "5.0.0f4",
    "5.6.2f1",
    "2017.1.0f1",
    "2017.4.6f1",
    "2018.1.7f1",
    "2021.1.0f1",
    "2022.3.5f1",
    "2023.1.4f1",
    "6000.2.0f1",
    "6000.5.10f1",
)

EVIDENCE_SCOPE = {
    "mono_api_compile_matrix": {
        "versions": API_COMPILE_VERSIONS,
        "backend": "mono",
        "architecture": "x64",
        "surface_count": 6,
        "meaning": "Declared reference-assembly compile matrix; not game installation or native render certification.",
    },
    "publisher_matrix": {
        "archive_count": 64,
        "version_count": 28,
        "backend_counts": {"mono": 36, "il2cpp": 28},
        "exact_boot_profiles": 12,
        "meaning": "Read-only publisher archive matrix; native_text_certified remains false.",
    },
    "runtime_bridge": {
        "mono": "Owner integration and exact runtime load path are still required.",
        "il2cpp": "Only bounded pinned-profile routes exist; no general IL2CPP bridge is certified.",
    },
}

def _copy_rows(rows):
    return [dict(row) for row in rows]

def _normalize(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid-" + field)
    return value.strip().lower()

def resolve(version, backend, architecture, steam_detected=False):
    """Resolve a candidate profile without granting installation permission."""
    if not isinstance(version, str) or not version.strip():
        raise ValueError("invalid-version")
    if type(steam_detected) is not bool:
        raise ValueError("invalid-steam-flag")

    backend = _normalize(backend, "backend")
    architecture = _normalize(architecture, "architecture")
    profile = version_profile(version.strip())
    reasons = []

    if profile["group"] == "unclassified":
        reasons.append("UNITY_VERSION_FAMILY_UNCLASSIFIED")
    if profile["group"] == "preview" or profile["prerelease"]:
        reasons.append("UNITY_PREVIEW_OR_PRERELEASE_HELD")
    if backend not in SUPPORTED_BACKENDS:
        reasons.append("UNITY_BACKEND_UNKNOWN_OR_UNSUPPORTED")
    if architecture not in SUPPORTED_ARCHITECTURES:
        reasons.append("UNITY_ARCHITECTURE_NOT_IN_INSTALL_MATRIX")
    if steam_detected:
        reasons.append("UNITY_STORE_ROUTE_REQUIRES_SEPARATE_REVIEW")

    if not reasons:
        reasons.append("UNITY_EXACT_ADAPTER_MANIFEST_REQUIRED")

    surface_rows = []
    for definition in SURFACE_DEFINITIONS:
        candidate = definition["profile_token"] in profile["candidate_surfaces"]
        if candidate and definition["package_required"]:
            state = "candidate_if_package_and_control_present"
        elif candidate:
            state = "candidate_by_version_family"
        else:
            state = "not_a_candidate_in_this_version_profile"
        surface_rows.append({
            "id": definition["id"],
            "name": definition["name"],
            "state": state,
            "version_candidate": candidate,
            "package_presence": "not_scanned" if definition["package_required"] else "not_required_or_not_scanned",
            "control_presence": "not_scanned",
            "bridge_state": definition["adapter_state"],
            "source": definition["source"],
            "automatic_discovery": False,
            "installable": False,
            "scope": definition["scope"],
        })

    if backend == "mono":
        runtime_adapter = {
            "id": "runtime.mono",
            "state": "owner_integration_required",
            "general_install_supported": False,
            "scope": EVIDENCE_SCOPE["runtime_bridge"]["mono"],
        }
    elif backend == "il2cpp":
        runtime_adapter = {
            "id": "runtime.il2cpp",
            "state": "fixed_profile_routes_only",
            "general_install_supported": False,
            "scope": EVIDENCE_SCOPE["runtime_bridge"]["il2cpp"],
        }
    else:
        runtime_adapter = {
            "id": "runtime.unresolved",
            "state": "backend_not_resolved",
            "general_install_supported": False,
            "scope": "A runtime adapter cannot be selected until Mono or IL2CPP is confirmed.",
        }

    held = any(code != "UNITY_EXACT_ADAPTER_MANIFEST_REQUIRED" for code in reasons)
    return {
        "schema": SCHEMA,
        "profile": {
            "version": profile["version"],
            "family": profile["family"],
            "group": profile["group"],
            "backend": backend,
            "architecture": architecture,
            "prerelease": profile["prerelease"],
            "steam_detected": steam_detected,
        },
        "decision": "profile_held" if held else "candidate_profile_only",
        "route": "diagnostic_only",
        "reason_codes": reasons,
        "install_allowed": False,
        "automatic_game_patch_enabled": False,
        "native_render_certified": False,
        "runtime_adapter": runtime_adapter,
        "surface_adapters": surface_rows,
        "resource_readers": _copy_rows(RESOURCE_READERS),
        "content_roles": _copy_rows(CONTENT_ROLES),
        "evidence_scope": {
            "mono_api_compile_matrix": {
                "versions": list(EVIDENCE_SCOPE["mono_api_compile_matrix"]["versions"]),
                "backend": EVIDENCE_SCOPE["mono_api_compile_matrix"]["backend"],
                "architecture": EVIDENCE_SCOPE["mono_api_compile_matrix"]["architecture"],
                "surface_count": EVIDENCE_SCOPE["mono_api_compile_matrix"]["surface_count"],
                "meaning": EVIDENCE_SCOPE["mono_api_compile_matrix"]["meaning"],
            },
            "publisher_matrix": {
                "archive_count": EVIDENCE_SCOPE["publisher_matrix"]["archive_count"],
                "version_count": EVIDENCE_SCOPE["publisher_matrix"]["version_count"],
                "backend_counts": dict(EVIDENCE_SCOPE["publisher_matrix"]["backend_counts"]),
                "exact_boot_profiles": EVIDENCE_SCOPE["publisher_matrix"]["exact_boot_profiles"],
                "meaning": EVIDENCE_SCOPE["publisher_matrix"]["meaning"],
            },
        },
        "interpretation": (
            "Version-family surfaces are candidates only. Package presence, actual controls, "
            "resource readability, runtime bridge, OPUS operation and complete native presentation "
            "have not been proven by this registry."
        ),
    }

def main(argv=None):
    parser = argparse.ArgumentParser(description="Unity R39 metadata-only adapter capability resolver")
    parser.add_argument("--version", required=True)
    parser.add_argument("--backend", required=True)
    parser.add_argument("--arch", required=True)
    parser.add_argument("--steam-detected", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = resolve(args.version, args.backend, args.arch, args.steam_detected)
    except ValueError as error:
        print("UNITY_R39_INVALID_INPUT:" + str(error), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
