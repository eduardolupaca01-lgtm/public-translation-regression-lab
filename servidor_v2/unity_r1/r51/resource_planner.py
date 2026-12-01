"""R50 version-aware, read-only Unity resource prioritization.

This module changes scan order only. It does not skip candidates, infer text,
authorize installation, modify files, or certify runtime presentation.
"""
import json
import re
from pathlib import PurePosixPath

SCHEMA = "ia-unity-r51-resource-priority-v1"
MAX_CATALOG_HINT_BYTES = 2 * 1024 * 1024
MAX_CATALOG_IDS = 100000
MAX_CATALOG_ID_CHARS = 2048
MAX_EXAMPLES = 3
MAX_STRINGTABLE_ADDRESSES = 2048
MAX_STRINGTABLE_REFERENCES = 4096
LABELS = ("catalog", "addressables_stringtable_dependency", "addressables_dependency",
          "localization_named", "streaming_text", "serialized_core", "generic_bundle", "other")
LOCALIZATION_TERMS = {
    "localization", "localisation", "locale", "locales", "language", "languages",
    "stringtable", "stringtables", "string_table", "string_tables",
    "translation", "translations", "i18n", "l10n", "dialogue", "dialogues",
    "subtitle", "subtitles", "caption", "captions", "menu", "menus",
    "text", "texts", "strings",
}
TEXT_EXTENSIONS = {
    ".txt", ".po", ".pot", ".strings", ".properties", ".ini", ".csv",
    ".tsv", ".json", ".xml", ".yaml", ".yml", ".bytes", ".uxml",
}
SERIALIZED_EXTENSIONS = {".assets", ".asset", ".unity", ".prefab"}
BUNDLE_EXTENSIONS = {".bundle", ".unity3d"}
ATTEMPTED_STATES = {"parsed", "timeout", "parse_failed", "worker_failed"}
FAILED_STATES = {"timeout", "parse_failed", "worker_failed"}
HELD_STATES = {"held", "budget_held", "size_held"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate-key")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("non-finite-number")


def _safe_catalog_reference(value):
    if not isinstance(value, str) or not value or len(value) > MAX_CATALOG_ID_CHARS:
        return None
    value = value.replace("\\", "/").strip()
    if "://" in value or "\x00" in value:
        return None
    if "}" in value:
        value = value.rsplit("}", 1)[-1].lstrip("/")
    if not value or value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        return None
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    if not any(value.casefold().endswith(ext) for ext in BUNDLE_EXTENSIONS):
        return None
    return "/".join(parts).casefold()


def catalog_bundle_references(raw):
    """Read only the m_InternalIds list from a bounded Addressables catalog."""
    if not isinstance(raw, (bytes, bytearray, memoryview)) or not 0 < len(raw) <= MAX_CATALOG_HINT_BYTES:
        return {"recognized": False, "references": []}
    try:
        text = bytes(raw).decode("utf-8-sig", "strict")
        document = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (UnicodeError, ValueError, TypeError, RecursionError):
        return {"recognized": False, "references": []}
    if not isinstance(document, dict) or not isinstance(document.get("m_InternalIds"), list):
        return {"recognized": False, "references": []}
    ids = document["m_InternalIds"]
    if len(ids) > MAX_CATALOG_IDS:
        return {"recognized": True, "references": [], "limited": True}
    references = sorted({
        item for value in ids
        if (item := _safe_catalog_reference(value)) is not None
    })
    return {"recognized": True, "references": references, "limited": False}


def catalog_stringtable_bundle_references(raw):
    """Resolve only typed StringTable -> local bundle dependencies.

    This uses the bounded Addressables graph decoder already exercised by R27.
    Unsupported catalog layouts remain on the conservative R50 hint path.
    """
    if not isinstance(raw, (bytes, bytearray, memoryview)) or not 0 < len(raw) <= MAX_CATALOG_HINT_BYTES:
        return {"recognized": False, "references": [], "addresses": 0, "limited": False}
    try:
        from catalog_graph import Catalog, LOCAL, local_bundle
        graph = Catalog(bytes(raw))
        if len(graph.string_keys) > MAX_STRINGTABLE_ADDRESSES:
            return {
                "recognized": True, "references": [],
                "addresses": len(graph.string_keys), "limited": True,
            }
        references = set()
        addresses = set()
        for key, bucket_index in sorted(graph.string_keys.items()):
            for entry_index in graph.buckets[bucket_index]:
                location = graph.location(entry_index)
                if not isinstance(location.get("type"), str) or location["type"].split(".")[-1] != "StringTable":
                    continue
                addresses.add((key, entry_index))
                if len(addresses) > MAX_STRINGTABLE_ADDRESSES:
                    return {
                        "recognized": True, "references": [],
                        "addresses": len(addresses), "limited": True,
                    }
                for dependency in graph.dependencies(entry_index):
                    internal_id = dependency.get("internal_id")
                    if not isinstance(internal_id, str) or not internal_id.startswith(LOCAL):
                        continue
                    if not internal_id.casefold().endswith(".bundle"):
                        continue
                    try:
                        relative = local_bundle(internal_id)
                    except ValueError:
                        continue
                    references.add(relative.casefold())
                    if len(references) > MAX_STRINGTABLE_REFERENCES:
                        return {
                            "recognized": True, "references": [],
                            "addresses": len(addresses), "limited": True,
                        }
        return {
            "recognized": True,
            "references": sorted(references),
            "addresses": len(addresses),
            "limited": False,
        }
    except Exception:
        # A catalog with an unknown or malformed graph does not lose R50's
        # m_InternalIds fallback; it simply contributes no typed graph hints.
        return {"recognized": False, "references": [], "addresses": 0, "limited": False}


def _family(unity_version):
    if not isinstance(unity_version, str) or not unity_version:
        return "unclassified"
    try:
        from unity_pipeline import version_profile
        return version_profile(unity_version)["group"]
    except (ValueError, ImportError, KeyError):
        return "unclassified"


def _match_references(rows, references):
    files = [relative.casefold() for path, relative, issue in rows if path is not None and not issue]
    by_name = {}
    for relative in files:
        by_name.setdefault(PurePosixPath(relative).name, []).append(relative)
    matched = set()
    for reference in references:
        direct = [
            relative for relative in files
            if relative == reference or relative.endswith("/" + reference)
            or reference.endswith("/" + relative)
        ]
        if len(direct) == 1:
            matched.add(direct[0])
            continue
        candidates = by_name.get(PurePosixPath(reference).name, [])
        if len(candidates) == 1:
            matched.add(candidates[0])
    return matched


def _label(relative, matched, stringtable_matched, catalog_paths):
    folded = relative.casefold()
    pure = PurePosixPath(relative)
    name = pure.name.casefold()
    suffix = pure.suffix.casefold()
    parts = {part.casefold() for part in pure.parts}
    if folded in catalog_paths or (name.startswith("catalog") and suffix in (".json", ".bin", ".bundle", ".unity3d")):
        return "catalog"
    if folded in stringtable_matched:
        return "addressables_stringtable_dependency"
    if folded in matched:
        return "addressables_dependency"
    compact = re.sub(r"[^a-z0-9]+", "", folded)
    tokens = set(re.findall(r"[a-z0-9]+", folded))
    if suffix in BUNDLE_EXTENSIONS and (
        tokens & LOCALIZATION_TERMS
        or any(term in compact for term in (
            "localization", "localisation", "stringtable", "translation",
            "dialogue", "subtitle", "language",
        ))
    ):
        return "localization_named"
    if "streamingassets" in parts and suffix in TEXT_EXTENSIONS:
        return "streaming_text"
    if (
        suffix in SERIALIZED_EXTENSIONS
        or name in ("globalgamemanagers", "maindata", "resources.assets", "resources.resource")
        or re.fullmatch(r"level[0-9]{1,3}", name)
        or re.fullmatch(r"sharedassets[0-9]+\\.assets", name)
    ):
        return "serialized_core"
    if suffix in BUNDLE_EXTENSIONS:
        return "generic_bundle"
    return "other"


def _tier_order(family):
    modern = {
        "catalog": 0, "addressables_stringtable_dependency": 1,
        "addressables_dependency": 2, "localization_named": 3,
        "streaming_text": 4, "serialized_core": 5, "generic_bundle": 6, "other": 9,
    }
    legacy = {
        "catalog": 0, "serialized_core": 1,
        "addressables_stringtable_dependency": 2, "localization_named": 3,
        "streaming_text": 3, "addressables_dependency": 4,
        "generic_bundle": 5, "other": 9,
    }
    return legacy if family in ("legacy", "classic") else modern


def plan_walk(rows, unity_version=None, backend=None, architecture=None,
              catalog_references=(), catalog_stats=None, catalog_stringtable_references=(),
              catalog_paths=()):
    """Return every walk row, deterministically ordered by relevance and family."""
    rows = list(rows)
    family = _family(unity_version)
    matched = _match_references(rows, set(catalog_references))
    stringtable_matched = _match_references(rows, set(catalog_stringtable_references))
    catalog_path_set = {str(value).casefold() for value in catalog_paths}
    order = _tier_order(family)
    by_path = {}
    scored = []
    counts = {label: 0 for label in LABELS}
    examples = {label: [] for label in LABELS}
    for item in rows:
        path, relative, issue = item
        label = "other" if path is None or issue else _label(relative, matched, stringtable_matched, catalog_path_set)
        tier = order[label]
        counts[label] += 1
        if path is not None and not issue and len(examples[label]) < MAX_EXAMPLES:
            examples[label].append(relative)
        if path is not None and not issue:
            by_path[relative] = {"label": label, "tier": tier}
        scored.append((tier, relative.casefold(), item))
    scored.sort(key=lambda row: (row[0], row[1]))
    stats = catalog_stats or {}
    return {
        "items": [row[2] for row in scored],
        "family_group": family,
        "unity_version": unity_version or "",
        "backend": backend or "",
        "architecture": architecture or "",
        "catalog_status": str(stats.get("catalog_status", "not-found")),
        "catalog_format": str(stats.get("catalog_format", "")),
        "catalog_paths": list(stats.get("catalog_paths", []))[:3],
        "catalogs_seen": int(stats.get("catalogs_seen", 0)),
        "catalogs_recognized": int(stats.get("catalogs_recognized", 0)),
        "catalogs_unrecognized": int(stats.get("catalogs_unrecognized", 0)),
        "catalog_probe_count": int(stats.get("catalog_probe_count", 0)),
        "catalog_probe_limited": bool(stats.get("catalog_probe_limited", False)),
        "remote_catalog_configured": bool(stats.get("remote_catalog_configured", False)),
        "catalog_bundle_references": len(set(catalog_references)),
        "matched_bundle_files": len(matched),
        "stringtable_graph_catalogs_recognized": int(stats.get("stringtable_graph_catalogs_recognized", 0)),
        "stringtable_graph_catalogs_limited": int(stats.get("stringtable_graph_catalogs_limited", 0)),
        "stringtable_addresses": int(stats.get("stringtable_addresses", 0)),
        "stringtable_bundle_references": len(set(catalog_stringtable_references)),
        "matched_stringtable_bundle_files": len(stringtable_matched),
        "priority_counts": counts,
        "priority_examples": examples,
        "by_path": by_path,
    }


def summarize(plan, files):
    attempted = {label: 0 for label in LABELS}
    parsed = {label: 0 for label in LABELS}
    failed = {label: 0 for label in LABELS}
    held = {label: 0 for label in LABELS}
    for row in files:
        meta = plan["by_path"].get(row.get("path"))
        if not meta:
            continue
        label = meta["label"]
        state = row.get("parse_state")
        if state in ATTEMPTED_STATES:
            attempted[label] += 1
        if state == "parsed":
            parsed[label] += 1
        if state in FAILED_STATES:
            failed[label] += 1
        if state in HELD_STATES:
            held[label] += 1
    return {
        "schema": SCHEMA,
        "unity_version": plan["unity_version"],
        "family_group": plan["family_group"],
        "backend": plan["backend"],
        "architecture": plan["architecture"],
        "candidate_files": sum(plan["priority_counts"][key] for key in LABELS if key != "other"),
        "catalogs_seen": plan["catalogs_seen"],
        "catalogs_recognized": plan["catalogs_recognized"],
        "catalog_bundle_references": plan["catalog_bundle_references"],
        "matched_bundle_files": plan["matched_bundle_files"],
        "catalog_status": plan["catalog_status"],
        "catalog_format": plan["catalog_format"],
        "catalog_paths": plan["catalog_paths"],
        "catalogs_unrecognized": plan["catalogs_unrecognized"],
        "catalog_probe_count": plan["catalog_probe_count"],
        "catalog_probe_limited": plan["catalog_probe_limited"],
        "remote_catalog_configured": plan["remote_catalog_configured"],
        "stringtable_graph_catalogs_recognized": plan["stringtable_graph_catalogs_recognized"],
        "stringtable_graph_catalogs_limited": plan["stringtable_graph_catalogs_limited"],
        "stringtable_addresses": plan["stringtable_addresses"],
        "stringtable_bundle_references": plan["stringtable_bundle_references"],
        "matched_stringtable_bundle_files": plan["matched_stringtable_bundle_files"],
        "priority_counts": plan["priority_counts"],
        "unitypy_attempted_by_priority": attempted,
        "unitypy_parsed_by_priority": parsed,
        "unitypy_failed_by_priority": failed,
        "unitypy_budget_held_by_priority": held,
        "priority_examples": plan["priority_examples"],
        "meaning": "Orden versionado con dependencias StringTable tipadas cuando el catálogo admite el grafo conocido; no demuestra extracción completa ni autoriza instalación.",
    }


def install(readers, argv):
    """Patch the in-process R40 scan order for one read-only diagnostic invocation."""
    def option(name):
        try:
            return argv[argv.index(name) + 1]
        except (ValueError, IndexError):
            return None

    state = {"plan": None, "summary": None, "catalog_discovery": None}
    original_walk = readers._walk
    original_scan = readers.scan

    def prioritized_walk(root):
        rows = list(original_walk(root))
        from catalog_discovery import discover_catalogs_from_rows
        discovery = discover_catalogs_from_rows(rows)
        state["catalog_discovery"] = discovery
        stats = {
            "catalog_status": discovery["catalog_status"],
            "catalog_format": discovery["catalog_format"],
            "catalog_paths": discovery["catalog_paths"],
            "catalogs_seen": discovery["catalogs_seen"],
            "catalogs_recognized": discovery["catalogs_recognized"],
            "catalogs_unrecognized": discovery["catalogs_unrecognized"],
            "catalog_probe_count": discovery["catalog_probe_count"],
            "catalog_probe_limited": discovery["catalog_probe_limited"],
            "remote_catalog_configured": discovery["remote_catalog_configured"],
            "stringtable_graph_catalogs_recognized": discovery["stringtable_graph_catalogs_recognized"],
            "stringtable_graph_catalogs_limited": discovery["stringtable_graph_catalogs_limited"],
            "stringtable_addresses": discovery["stringtable_addresses"],
        }
        state["plan"] = plan_walk(
            rows,
            unity_version=option("--unity-version"),
            backend=option("--backend"),
            architecture=option("--arch"),
            catalog_references=discovery["bundle_references"],
            catalog_stats=stats,
            catalog_stringtable_references=discovery["stringtable_bundle_references"],
            catalog_paths=discovery["catalog_paths"],
        )
        return iter(state["plan"]["items"])

    def prioritized_scan(*args, **kwargs):
        report = original_scan(*args, **kwargs)
        plan = state.get("plan")
        if plan is not None:
            for row in report.get("files", []):
                meta = plan["by_path"].get(row.get("path"))
                if meta:
                    row["resource_priority"] = meta["label"]
                    row["resource_priority_tier"] = meta["tier"]
            state["summary"] = summarize(plan, report.get("files", []))
            report["resource_plan"] = state["summary"]
            if isinstance(report.get("coverage"), dict):
                report["coverage"]["resource_priority_plan"] = SCHEMA
        return report

    readers._walk = prioritized_walk
    readers.scan = prioritized_scan
    return state
