"""R47 copyable read-only Unity diagnostic report.

Combines R40-R45 inventory evidence with the R46 exact-profile selector.
It never translates, installs, writes to game files, or certifies rendering.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r40"))
sys.path.insert(0, str(HERE.parent / "r46"))
from readers import scan
from adapter_catalog import resolve_adapter

SCHEMA = "ia-unity-r47-diagnostic-v1"
SAFE_DIAGNOSTIC_PREFIXES = (
    "UNITY_R40_", "UNITY_R41_", "UNITY_R42_", "UNITY_R43_",
    "UNITY_R44_", "UNITY_R45_", "UNITY_R46_", "UNITY_R47_",
)

def _safe_inventory_error(error):
    code = str(error)
    if (len(code) <= 128 and code.startswith(SAFE_DIAGNOSTIC_PREFIXES) and
            all(char in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_" for char in code)):
        return code
    return "UNITY_R47_DIAGNOSTIC_FAILED"
SURFACE_STATES = {
    "observed_with_text_candidates": "LEIBLE",
    "observed_without_extracted_text": "DETECTADO_SIN_TEXTO_LEIBLE",
    "candidate_not_observed_in_scanned_resources": "CANDIDATO_NO_OBSERVADO",
    "candidate_not_observable_by_serialized_object_reader": "CANDIDATO_NO_OBSERVABLE_POR_LECTOR_ESTATICO",
    "not_candidate_in_version_family": "NO_CANDIDATO_EN_FAMILIA",
    "profile_not_supplied": "PERFIL_NO_INDICADO",
    "profile_input_invalid_or_incomplete": "PERFIL_INVALIDO_O_INCOMPLETO",
}

EXTRA_DIAGNOSTICS = {
    "UNITY_R45_CUSTOM_TREE_NOT_MAPPING": "El árbol serializado del componente personalizado no tiene una estructura de objeto válida.",
    "UNITY_R45_CUSTOM_FIELD_PATH_LIMIT": "La ruta de un campo personalizado superó el límite seguro.",
    "UNITY_R45_CUSTOM_COMPONENT_DEPTH_LIMIT": "El árbol del componente personalizado superó la profundidad permitida.",
    "UNITY_R45_CUSTOM_COMPONENT_NODE_BUDGET_LIMIT": "El lector alcanzó el presupuesto de nodos del componente personalizado.",
    "UNITY_R45_CUSTOM_COMPONENT_ENTRY_LIMIT": "El componente personalizado superó el límite de textos extraídos.",
    "UNITY_R46_VERSION_FAMILY_HELD": "La versión es preliminar o no está clasificada; no se selecciona un adaptador.",
    "UNITY_R46_ARCHITECTURE_NOT_SUPPORTED": "La arquitectura no tiene una ruta de instalación aprobada.",
    "UNITY_R46_STORE_ROUTE_REQUIRES_SEPARATE_REVIEW": "La distribución protegida requiere una ruta autorizada independiente.",
    "UNITY_R46_INSTALLATION_CONFLICT": "Hay un conflicto de instalación; no se permite continuar.",
    "UNITY_R46_NO_EXACT_RESOURCE_ADAPTER": "No existe un adaptador de recursos aprobado para esta combinación exacta.",
    "UNITY_R46_OWNER_RECEIPT_REQUIRED": "Falta verificar el recibo independiente del propietario.",
    "UNITY_R46_RESOURCE_INVENTORY_REQUIRED": "Falta verificar el inventario exacto de recursos.",
    "UNITY_R46_APPROVED_PAYLOAD_NOT_VERIFIED": "Falta verificar el contenido del adaptador aprobado.",
}

def _relative(value, root):
    if not isinstance(value, str) or not value:
        return None
    try:
        path = Path(value)
        if path.is_absolute():
            return path.relative_to(root).as_posix()
    except (OSError, ValueError):
        return value[:512]
    return value[:512]

def _diagnostics(inventory, root):
    source = (inventory.get("surface_coverage") or {}).get("diagnostic_summary") or []
    issues = inventory.get("issues") or []
    by_code = {}
    for row in source:
        if not isinstance(row, dict) or not isinstance(row.get("code"), str):
            continue
        by_code[row["code"]] = {
            "code": row["code"],
            "count": int(row.get("count", 0) or 0),
            "message": row.get("message") or EXTRA_DIAGNOSTICS.get(row["code"], "Revisar el código y la ruta del diagnóstico."),
            "example_paths": [_relative(p, root) for p in row.get("example_paths", []) if isinstance(p, str)][:5],
            "reasons": [str(v)[:160] for v in row.get("reasons", [])][:5],
        }
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        code = issue.get("code")
        if not isinstance(code, str) or not code:
            continue
        row = by_code.setdefault(code, {
            "code": code,
            "count": 0,
            "message": EXTRA_DIAGNOSTICS.get(code, "Revisar el código y los detalles del diagnóstico."),
            "example_paths": [],
            "reasons": [],
        })
        row["count"] = max(row["count"], sum(1 for item in issues if isinstance(item, dict) and item.get("code") == code))
        path = _relative(issue.get("path") or issue.get("source_location"), root)
        if path and path not in row["example_paths"] and len(row["example_paths"]) < 5:
            row["example_paths"].append(path)
        reason = issue.get("reason")
        if reason and str(reason) not in row["reasons"] and len(row["reasons"]) < 5:
            row["reasons"].append(str(reason)[:160])
    return [by_code[key] for key in sorted(by_code)]

def _surface_report(surface_coverage):
    result = []
    for row in surface_coverage.get("surfaces", []):
        evidence = row.get("evidence") or {}
        reader_status = row.get("reader_status", "profile_not_supplied")
        result.append({
            "id": row.get("id"),
            "name": row.get("name"),
            "version_candidate": row.get("version_candidate"),
            "state": SURFACE_STATES.get(reader_status, "BLOQUEADO"),
            "reader_status": reader_status,
            "objects_observed": int(evidence.get("object_count", 0) or 0),
            "objects_with_text": int(evidence.get("objects_with_text", 0) or 0),
            "text_entries": int(evidence.get("text_entries", 0) or 0),
            "component_types": list(evidence.get("component_types", []))[:20],
            "fields": list(evidence.get("fields", []))[:50],
            "example_locations": list(evidence.get("example_locations", []))[:5],
            "translation_state": "NO_EJECUTADA",
            "presentation_state": "NO_CERTIFICADA",
            "installable": False,
        })
    return result

def build_diagnostic(
    root,
    unity_version=None,
    backend=None,
    architecture=None,
    executable_name="Unknown.exe",
    *,
    parse_unity_objects=True,
    steam_detected=False,
    worker_timeout=45,
):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("UNITY_R47_ROOT_NOT_DIRECTORY")
    if type(parse_unity_objects) is not bool or type(steam_detected) is not bool:
        raise ValueError("UNITY_R47_BOOLEAN_ARGUMENT_INVALID")

    supplied = (unity_version is not None, backend is not None, architecture is not None)
    if any(supplied) and not all(supplied):
        profile_issue = "UNITY_R47_PROFILE_INPUT_INCOMPLETE"
        adapter = {
            "decision": "profile_not_supplied",
            "route": "diagnostic_only",
            "reason_codes": [profile_issue],
            "install_allowed": False,
            "native_render_certified": False,
            "general_install_supported": False,
            "exact_adapter": None,
        }
    elif all(supplied):
        try:
            adapter = resolve_adapter(
                unity_version, backend, architecture, executable_name,
                steam_detected=steam_detected,
                owner_receipt_verified=False,
                resource_inventory_verified=False,
                adapter_payload_verified=False,
                installation_conflict=False,
            )
            profile_issue = None
        except ValueError as error:
            profile_issue = "UNITY_R47_PROFILE_INPUT_INVALID"
            adapter = {
                "decision": "profile_held",
                "route": "diagnostic_only",
                "reason_codes": [profile_issue, str(error)[:128]],
                "install_allowed": False,
                "native_render_certified": False,
                "general_install_supported": False,
                "exact_adapter": None,
            }
    else:
        profile_issue = None
        adapter = {
            "decision": "profile_not_supplied",
            "route": "diagnostic_only",
            "reason_codes": [],
            "install_allowed": False,
            "native_render_certified": False,
            "general_install_supported": False,
            "exact_adapter": None,
        }

    inventory_error = None
    try:
        inventory = scan(
            root,
            parse_unity_objects=parse_unity_objects,
            worker_timeout=worker_timeout,
            unity_version=unity_version if all(supplied) else None,
            backend=backend if all(supplied) else None,
            architecture=architecture if all(supplied) else None,
        )
    except Exception as error:
        # Keep the exact-profile decision and a useful report even when a reader
        # stops safely. Never turn a failed read into an empty successful inventory.
        inventory_error = _safe_inventory_error(error)
        message = "No se pudo completar el inventario estático; el lector se detuvo de forma segura."
        inventory = {
            "surface_coverage": {
                "diagnostic_summary": [{
                    "code": inventory_error, "count": 1, "message": message,
                    "example_paths": [], "reasons": [],
                }],
                "surfaces": [], "format_coverage": {},
                "counts": {"surface_objects_observed": 0, "surface_text_entries": 0},
            },
            "counts": {}, "issues": [{"code": inventory_error, "reason": message}],
            "dynamic_templates": [], "complete": False,
        }
    surface_coverage = inventory.get("surface_coverage") or {}
    counts = inventory.get("counts") or {}
    diagnostics = _diagnostics(inventory, root)
    issue_codes = sorted({row["code"] for row in diagnostics})
    surfaces = _surface_report(surface_coverage)
    formats = surface_coverage.get("format_coverage") or {}
    formats = {
        extension: {
            "files": int(row.get("files", 0) or 0),
            "parsed": int(row.get("parsed", 0) or 0),
            "pending": int(row.get("pending", 0) or 0),
            "failed": int(row.get("failed", 0) or 0),
            "entries": int(row.get("entries", 0) or 0),
            "schemas": list(row.get("schemas", [])),
        }
        for extension, row in sorted(formats.items())
    }
    dynamic_templates = inventory.get("dynamic_templates") or []
    custom_collection_values = int(counts.get("custom_collection_values_extracted", 0) or 0)

    return {
        "schema": SCHEMA,
        "read_only": True,
        "game_executed": False,
        "game_files_modified": False,
        "translation_performed": False,
        "install_allowed": False,
        "native_render_certified": False,
        "coverage_complete": False,
        "inventory_complete": inventory.get("complete") is True,
        "inventory_error": inventory_error,
        "profile_issue": profile_issue,
        "profile": adapter.get("profile"),
        "adapter": adapter,
        "worker": {
            "embedded_binary_status": "NOT_COMPROBADO_POR_INVENTARIO",
            "local_sidecar_status": "NO_VERIFICADO",
            "opus_models_status": "NO_COMPROBADOS",
            "local_protocol_status": "NO_COMPROBADO",
            "runtime_bridge_status": adapter.get("runtime_adapter", {}).get("state", "NO_VERIFICADO"),
            "native_presentation_status": "NO_CERTIFICADA",
        },
        "counts": {
            "files_scanned": int(counts.get("files_scanned", 0) or 0),
            "text_entries": int(counts.get("text_entries", 0) or 0),
            "translation_units": int(counts.get("translation_units", 0) or 0),
            "dynamic_template_units": len(dynamic_templates),
            "dynamic_template_occurrences": int(counts.get("dynamic_template_occurrences", 0) or 0),
            "custom_monobehaviours_seen": int(counts.get("custom_monobehaviours_seen", 0) or 0),
            "custom_monobehaviours_with_text": int(counts.get("custom_monobehaviours_with_text", 0) or 0),
            "custom_collection_fields_seen": int(counts.get("custom_collection_fields_seen", 0) or 0),
            "custom_collection_values_seen": int(counts.get("custom_collection_values_seen", 0) or 0),
            "custom_collection_values_extracted": custom_collection_values,
            "custom_collection_values_ignored": int(counts.get("custom_collection_values_ignored", 0) or 0),
            "structured_documents": int(counts.get("structured_documents", 0) or 0),
            "structured_documents_parsed": int(counts.get("structured_documents_parsed", 0) or 0),
            "surface_objects_observed": int((surface_coverage.get("counts") or {}).get("surface_objects_observed", 0) or 0),
            "surface_text_entries": int((surface_coverage.get("counts") or {}).get("surface_text_entries", 0) or 0),
            "diagnostic_codes": len(issue_codes),
        },
        "surfaces": surfaces,
        "format_coverage": formats,
        "diagnostics": diagnostics,
        "diagnostic_codes": issue_codes,
        "interpretation": (
            "LEIBLE significa que el lector extrajo candidatos de texto estático; no significa que "
            "se hayan traducido o mostrado. El trabajador, los modelos OPUS, el protocolo y la "
            "presentación nativa tienen estados independientes. El instalador R36/R32 sigue siendo "
            "la autoridad de la transacción y no se habilita desde este diagnóstico."
        ),
    }

def main(argv=None):
    parser = argparse.ArgumentParser(description="Unity R47 read-only diagnostic report")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--unity-version")
    parser.add_argument("--backend", choices=("mono", "il2cpp"))
    parser.add_argument("--arch", choices=("x86", "x64", "arm64"))
    parser.add_argument("--exe-name", default="Unknown.exe")
    parser.add_argument("--steam-detected", action="store_true")
    parser.add_argument("--no-unitypy", action="store_true")
    parser.add_argument("--timeout", type=int, default=45)
    args = parser.parse_args(argv)
    try:
        report = build_diagnostic(
            args.root,
            unity_version=args.unity_version,
            backend=args.backend,
            architecture=args.arch,
            executable_name=args.exe_name,
            parse_unity_objects=not args.no_unitypy,
            steam_detected=args.steam_detected,
            worker_timeout=args.timeout,
        )
    except Exception as error:
        code = str(error)
        code = _safe_inventory_error(error)
        print(json.dumps({"schema": SCHEMA, "state": "failed", "code": code}), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
