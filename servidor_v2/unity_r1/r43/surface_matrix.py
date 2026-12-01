"""R43 Unity surface and content-role coverage diagnostics.

The matrix combines version-family candidates with read-only inventory evidence.
It never infers that a candidate surface is installed, translated or certified.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r39"))
sys.path.insert(0, str(HERE.parent / "r2"))
from adapter_registry import CONTENT_ROLES, RESOURCE_READERS, resolve
from unity_pipeline import version_profile

SCHEMA = "ia-unity-r43-surface-coverage-diagnostics-v1"
FAMILY_REPRESENTATIVES = (
    ("legacy", "3.5.7f1"),
    ("classic", "5.6.2f1"),
    ("transitional", "2019.4.40f1"),
    ("modern", "6000.3.17f1"),
    ("preview", "7000.0.0a1"),
    ("unclassified", "2024.1.0f1"),
)

SURFACE_ORDER = (
    "surface.guitext",
    "surface.textmesh",
    "surface.imgui",
    "surface.ugui",
    "surface.tmp",
    "surface.ui_toolkit",
)

ROLE_TERMS = {
    "content.dialogue": ("dialogue", "dialog"),
    "content.menus": ("menu", "mainmenu"),
    "content.notifications": ("notification", "notifications", "toast", "alert"),
    "content.options": ("option", "options", "dropdown", "inputfield"),
    "content.choices": ("choice", "choices", "selection"),
    "content.hud": ("hud", "statusbar"),
    "content.tooltips": ("tooltip", "tooltips", "hint", "help"),
    "content.subtitles": ("subtitle", "subtitles", "caption"),
}

DIAGNOSTIC_MESSAGES = {
    "UNITY_R40_UNITYPY_PARSE_DISABLED": "La inspección de objetos UnityPy estaba desactivada; los contenedores binarios no se inspeccionaron.",
    "UNITY_R40_UNITYPY_UNAVAILABLE": "UnityPy no está disponible en el entorno lector.",
    "UNITY_R40_UNITYPY_PARSE_FAILED": "UnityPy no pudo interpretar el contenedor binario.",
    "UNITY_R40_UNITYPY_TIMEOUT": "El lector UnityPy agotó su tiempo máximo.",
    "UNITY_R40_OBJECT_TYPETREE_FAILED": "No se pudo leer el árbol de campos de un objeto serializado.",
    "UNITY_R40_YAML_FIELD_SKIPPED": "Un campo YAML no se pudo interpretar con el lector limitado.",
    "UNITY_R40_COMPONENT_ENTRY_LIMIT": "El límite de entradas de un componente impidió seguir extrayendo textos.",
    "UNITY_R40_CONTAINER_ENTRY_LIMIT": "Se alcanzó el límite de entradas del contenedor.",
    "UNITY_R40_CONTAINER_TEXT_SIZE_LIMIT": "Se alcanzó el límite de caracteres del contenedor.",
    "UNITY_R40_UNITYPY_CONTAINER_BUDGET_LIMIT": "Se alcanzó el máximo de contenedores UnityPy por análisis.",
    "UNITY_R40_UNITYPY_TOTAL_BYTES_BUDGET_LIMIT": "Se alcanzó el presupuesto total de bytes para UnityPy.",
    "UNITY_R40_UNITYPY_TIME_BUDGET_LIMIT": "Se alcanzó el presupuesto total de tiempo para UnityPy.",
    "UNITY_R41_JSON_SCHEMA_PENDING": "El JSON no coincide con el esquema de localización declarado.",
    "UNITY_R41_CSV_SCHEMA_PENDING": "El CSV no contiene el marcador de esquema declarado.",
    "UNITY_R41_XML_SCHEMA_PENDING": "El XML no coincide con el esquema de localización declarado.",
    "UNITY_R42_TSV_SCHEMA_PENDING": "El TSV no contiene el marcador de esquema declarado.",
    "UNITY_R42_YAML_SCHEMA_PENDING": "El YAML no coincide con el subconjunto de esquema declarado.",
    "UNITY_R42_TEMPLATE_STRUCTURE_REVIEW": "La estructura de marcadores dinámicos es ambigua y requiere revisión.",
    "UNITY_R44_UXML_DTD_FORBIDDEN": "El documento UXML contiene una declaración DTD o ENTITY no permitida.",
    "UNITY_R44_UXML_PARSE_FAILED": "El documento UXML no se pudo interpretar como XML válido.",
    "UNITY_R44_UXML_ROOT_UNRECOGNIZED": "El documento tiene una raíz XML que no corresponde al formato UXML esperado.",
    "UNITY_R44_UXML_BINDING_EXPRESSION_PENDING": "El atributo de interfaz usa un binding dinámico; no se puede resolver con lectura estática.",
    "UNITY_R44_UXML_CUSTOM_NAMESPACE_ELEMENT_PENDING": "UXML contiene un elemento de namespace personalizado que necesita un lector declarado.",
    "UNITY_R44_UXML_CHOICES_PARSE_FAILED": "La lista de opciones UXML no se pudo interpretar con las reglas CSV seguras.",
    "UNITY_R44_UXML_ELEMENT_UNSUPPORTED": "UXML contiene un control personalizado o no soportado por el lector actual.",
    "UNITY_R44_UXML_IMGUI_CONTAINER_NOT_SCANNED": "UXML incluye un contenedor IMGUI cuyo contenido de dibujo no se inspecciona estáticamente.",
    "UNITY_R44_UXML_ELEMENT_LIMIT": "Se alcanzó el límite de elementos UXML inspeccionables.",
    "UNITY_R44_UXML_DEPTH_LIMIT": "La profundidad del árbol UXML superó el límite seguro de lectura.",
    "UNITY_R44_UXML_SIZE_LIMIT": "El documento UXML supera el límite de tamaño.",
    "UNITY_R44_UXML_ENCODING_UNSUPPORTED": "La codificación del documento UXML no está soportada.",
    "UNITY_R44_UXML_CONTEXT_LIMIT": "La ruta contextual del elemento UXML superó el límite seguro.",
    "UNITY_R44_SURFACE_DEPTH_LIMIT": "El árbol serializado de un componente superó la profundidad de lectura.",
    "UNITY_R44_SURFACE_NODE_BUDGET_LIMIT": "El lector de superficie alcanzó el presupuesto de nodos por componente.",
    "UNITY_R44_SURFACE_ENTRY_LIMIT": "El componente superó el límite de campos de texto extraídos.",
    "UNITY_R45_CUSTOM_TREE_NOT_MAPPING": "El árbol serializado del componente personalizado no tiene una estructura de objeto válida.",
    "UNITY_R45_CUSTOM_FIELD_PATH_LIMIT": "La ruta de un campo personalizado superó el límite seguro.",
    "UNITY_R45_CUSTOM_COMPONENT_DEPTH_LIMIT": "El árbol de un componente personalizado superó la profundidad de lectura.",
    "UNITY_R45_CUSTOM_COMPONENT_NODE_BUDGET_LIMIT": "El lector de componentes personalizados alcanzó su presupuesto de nodos.",
    "UNITY_R45_CUSTOM_COMPONENT_ENTRY_LIMIT": "El componente personalizado superó el límite de textos extraídos.",
}

def _normal_type(value):
    return re.sub(r"\s+", "", str(value or "")).casefold()

def classify_component_type(type_name):
    """Classify only unambiguous serialized component type names."""
    folded = _normal_type(type_name)
    if not folded:
        return None
    if folded.endswith("guitext") or folded == "guitext":
        return "surface.guitext"
    if "textmeshpro" in folded or folded.startswith("tmp_") or ".tmp_" in folded:
        return "surface.tmp"
    if folded.endswith("textmesh") or folded == "textmesh":
        return "surface.textmesh"
    if "uielements" in folded or "uitoolkit" in folded:
        return "surface.ui_toolkit"
    if folded.startswith("unityengine.ui."):
        return "surface.ugui"
    if folded in {"text", "dropdown", "inputfield", "button"}:
        return "ambiguous"
    return None

def version_family_matrix():
    """Return representative family candidates, not API/install certifications."""
    rows = []
    for expected_group, version in FAMILY_REPRESENTATIVES:
        profile = version_profile(version)
        rows.append({
            "family_group": expected_group,
            "representative_version": version,
            "resolved_group": profile["group"],
            "candidate_surfaces": list(profile["candidate_surfaces"]),
            "native_certified": False,
            "meaning": "Candidato de familia únicamente; no demuestra paquete, control, lector ni instalación.",
        })
    return rows

def _format_coverage(files):
    groups = {}
    for row in files:
        path = row.get("path", "")
        suffix = PurePosixPath(path).suffix.casefold() or "[sin extensión]"
        group = groups.setdefault(suffix, {
            "files": 0, "parsed": 0, "pending": 0, "failed": 0,
            "entries": 0, "schemas": [],
        })
        group["files"] += 1
        state = row.get("structured_state")
        if state == "parsed":
            group["parsed"] += 1
        elif state == "pending":
            group["pending"] += 1
        elif state == "failed":
            group["failed"] += 1
        group["entries"] += int(row.get("structured_entries", 0) or 0)
        schema = row.get("structured_schema")
        if schema and schema not in group["schemas"]:
            group["schemas"].append(schema)
    for group in groups.values():
        group["schemas"].sort()
    return {key: groups[key] for key in sorted(groups)}

def _diagnostic_summary(issues):
    groups = {}
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        code = issue.get("code") or "UNITY_UNKNOWN_DIAGNOSTIC"
        group = groups.setdefault(code, {
            "count": 0,
            "message": DIAGNOSTIC_MESSAGES.get(code, "Revisar el código y los detalles del diagnóstico."),
            "example_paths": [],
            "reasons": [],
        })
        group["count"] += 1
        path = issue.get("path") or issue.get("source_location")
        if isinstance(path, str) and path and path not in group["example_paths"] and len(group["example_paths"]) < 5:
            group["example_paths"].append(path)
        reason = issue.get("reason")
        if isinstance(reason, str) and reason and reason not in group["reasons"] and len(group["reasons"]) < 5:
            group["reasons"].append(reason)
    return [
        {"code": code, **groups[code]}
        for code in sorted(groups)
    ]

def _surface_observations(files, entries):
    object_counts = Counter()
    object_text_counts = Counter()
    for file_row in files:
        for type_name, count in (file_row.get("surface_type_counts") or {}).items():
            if isinstance(type_name, str) and type(type_name) is str and type(count) is int and count > 0:
                object_counts[type_name] += count
        for type_name, count in (file_row.get("surface_type_text_counts") or {}).items():
            if isinstance(type_name, str) and type(count) is int and count > 0:
                object_text_counts[type_name] += count

    entry_counts = Counter()
    fields = defaultdict(set)
    locations = defaultdict(set)
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        component_type = entry.get("component_type")
        if not isinstance(component_type, str):
            continue
        surface_id = classify_component_type(component_type)
        if surface_id:
            entry_counts[surface_id] += 1
            if entry.get("field"):
                fields[surface_id].add(str(entry["field"]))
            location = entry.get("source_location") or entry.get("context")
            if isinstance(location, str) and location:
                locations[surface_id].add(location)

    by_surface = {surface_id: {
        "object_count": 0,
        "objects_with_text": 0,
        "text_entries": entry_counts[surface_id],
        "component_types": [],
        "fields": sorted(fields[surface_id]),
        "example_locations": sorted(locations[surface_id])[:5],
    } for surface_id in SURFACE_ORDER}
    ambiguous = {}
    unclassified = {}
    for type_name, count in sorted(object_counts.items(), key=lambda item: item[0].casefold()):
        surface_id = classify_component_type(type_name)
        if surface_id in by_surface:
            by_surface[surface_id]["object_count"] += count
            by_surface[surface_id]["component_types"].append(type_name)
        elif surface_id == "ambiguous":
            ambiguous[type_name] = {
                "object_count": count,
                "objects_with_text": object_text_counts[type_name],
                "reason": "El nombre de tipo no distingue uGUI de UI Toolkit u otra superficie.",
            }
        else:
            unclassified[type_name] = count
    for type_name, count in object_text_counts.items():
        surface_id = classify_component_type(type_name)
        if surface_id in by_surface:
            by_surface[surface_id]["objects_with_text"] += count
    for row in by_surface.values():
        row["component_types"].sort(key=str.casefold)
    return by_surface, ambiguous, unclassified

def _role_evidence(entries, dynamic_templates):
    counts = Counter()
    examples = defaultdict(list)
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        metadata = " ".join(str(entry.get(key) or "") for key in (
            "context", "source_location", "field", "component_type", "source_kind",
        ))
        metadata = re.sub(r"([a-z0-9])([A-Z])", r"\\1 \\2", metadata)
        metadata = re.sub(r"([A-Z])([A-Z][a-z])", r"\\1 \\2", metadata).casefold()
        explicit_role = entry.get("content_role")
        matched_roles = {explicit_role} if isinstance(explicit_role, str) and explicit_role in ROLE_TERMS else set()
        matched_roles.update(
            role_id for role_id, terms in ROLE_TERMS.items()
            if any(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", metadata) for term in terms)
        )
        for role_id in matched_roles:
            counts[role_id] += 1
            location = entry.get("source_location") or entry.get("context")
            if isinstance(location, str) and location and location not in examples[role_id] and len(examples[role_id]) < 5:
                examples[role_id].append(location)
    counts["content.custom_components"] = sum(
        1 for row in entries if isinstance(row, dict) and row.get("source_kind") == "unity_custom_component_candidate"
    )
    counts["content.dynamic_values"] = sum(
        int(row.get("occurrence_count", 0) or 0) for row in dynamic_templates if isinstance(row, dict)
    )
    result = []
    for definition in CONTENT_ROLES:
        role_id = definition["id"]
        result.append({
            "id": role_id,
            "registry_state": definition["state"],
            "static_evidence_count": counts[role_id],
            "example_locations": examples[role_id],
            "evidence_basis": "field/context/component metadata only; not proof of runtime presentation",
            "runtime_discovery": False,
            "presentation_certified": False,
        })
    return result

def build_surface_coverage(inventory, unity_version=None, backend=None, architecture=None):
    """Build a conservative per-version surface matrix from a read-only inventory."""
    if not isinstance(inventory, dict):
        raise ValueError("invalid-inventory-report")
    files = inventory.get("files") if isinstance(inventory.get("files"), list) else []
    entries = inventory.get("text_entries") if isinstance(inventory.get("text_entries"), list) else []
    issues = inventory.get("issues") if isinstance(inventory.get("issues"), list) else []
    dynamic_templates = inventory.get("dynamic_templates") if isinstance(inventory.get("dynamic_templates"), list) else []

    supplied = (unity_version is not None, backend is not None, architecture is not None)
    profile = None
    profile_issue = None
    if any(supplied) and not all(supplied):
        profile_issue = "UNITY_R43_PROFILE_INPUT_INCOMPLETE"
    elif all(supplied):
        try:
            profile = resolve(unity_version, backend, architecture)
        except (TypeError, ValueError):
            profile_issue = "UNITY_R43_PROFILE_INPUT_INVALID"

    observed, ambiguous, unclassified = _surface_observations(files, entries)
    registry_rows = {
        row["id"]: row
        for row in (profile.get("surface_adapters", []) if profile else [])
        if isinstance(row, dict) and row.get("id")
    }
    surfaces = []
    for surface_id in SURFACE_ORDER:
        definition = registry_rows.get(surface_id, {})
        evidence = observed[surface_id]
        candidate = definition.get("version_candidate") if profile else None
        if not profile:
            status = "profile_not_supplied" if not profile_issue else "profile_input_invalid_or_incomplete"
        elif candidate is False:
            status = "not_candidate_in_version_family"
        elif surface_id == "surface.imgui":
            status = "candidate_not_observable_by_serialized_object_reader" if candidate else "not_candidate_in_version_family"
        elif evidence["object_count"] and evidence["text_entries"]:
            status = "observed_with_text_candidates"
        elif evidence["object_count"]:
            status = "observed_without_extracted_text"
        else:
            status = "candidate_not_observed_in_scanned_resources" if candidate else "not_candidate_in_version_family"
        surfaces.append({
            "id": surface_id,
            "name": definition.get("name", surface_id),
            "version_candidate": candidate,
            "candidate_state": definition.get("state"),
            "package_presence": definition.get("package_presence", "not_scanned"),
            "control_presence": definition.get("control_presence", "not_scanned"),
            "reader_status": status,
            "evidence": evidence,
            "evidence_scope": "serialized component type names and extracted field metadata only",
            "automatic_discovery_certified": False,
            "installable": False,
            "native_render_certified": False,
        })

    ambiguous_rows = [
        {"component_type": name, **ambiguous[name]}
        for name in sorted(ambiguous, key=str.casefold)
    ]
    unclassified_rows = [
        {"component_type": name, "object_count": unclassified[name]}
        for name in sorted(unclassified, key=str.casefold)
    ]
    profile_summary = None
    if profile:
        profile_summary = {
            "version": profile["profile"]["version"],
            "family": profile["profile"]["family"],
            "group": profile["profile"]["group"],
            "backend": profile["profile"]["backend"],
            "architecture": profile["profile"]["architecture"],
            "decision": profile["decision"],
            "reason_codes": profile["reason_codes"],
            "candidate_surfaces": [
                row["id"] for row in surfaces if row["version_candidate"]
            ],
            "install_allowed": False,
            "native_render_certified": False,
        }
    return {
        "schema": SCHEMA,
        "profile": profile_summary,
        "profile_issue": profile_issue,
        "version_family_matrix": version_family_matrix(),
        "surfaces": surfaces,
        "ambiguous_component_types": ambiguous_rows,
        "unclassified_candidate_component_types": unclassified_rows,
        "content_roles": _role_evidence(entries, dynamic_templates),
        "format_coverage": _format_coverage(files),
        "diagnostic_summary": _diagnostic_summary(issues),
        "counts": {
            "surface_types_observed": sum(len(row["evidence"]["component_types"]) for row in surfaces),
            "surface_objects_observed": sum(row["evidence"]["object_count"] for row in surfaces),
            "surface_objects_with_text": sum(row["evidence"]["objects_with_text"] for row in surfaces),
            "surface_text_entries": sum(row["evidence"]["text_entries"] for row in surfaces),
            "ambiguous_component_types": len(ambiguous_rows),
            "unclassified_component_types": len(unclassified_rows),
            "diagnostic_codes": len({row.get("code") for row in issues if isinstance(row, dict) and row.get("code")}),
        },
        "coverage_complete": False,
        "runtime_text_discovered": False,
        "install_allowed": False,
        "native_render_certified": False,
        "interpretation": (
            "La matriz separa candidatos de versión y evidencia observada. La ausencia de un objeto "
            "en el inventario no demuestra que la superficie no exista en el juego. Los nombres de "
            "tipo ambiguos no se asignan a uGUI ni a UI Toolkit. IMGUI no se observa como objeto "
            "serializado. No se certifica cobertura completa ni presentación nativa."
        ),
    }
