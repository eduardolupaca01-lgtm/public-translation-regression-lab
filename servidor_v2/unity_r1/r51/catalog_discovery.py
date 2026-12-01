"""Read-only, bounded Unity Addressables catalog discovery."""
import json
import os
import stat
from pathlib import Path, PurePosixPath

from binary_catalog import parse_binary_catalog

SCHEMA = "ia-unity-addressables-discovery-v1"
MAX_CATALOG_BYTES = 16 * 1024 * 1024
MAX_SETTINGS_BYTES = 2 * 1024 * 1024
MAX_BUNDLE_BYTES = 32 * 1024 * 1024
MAX_BUNDLE_TOTAL_BYTES = 128 * 1024 * 1024
MAX_BUNDLE_PROBES = 64
MAX_TEXTASSETS_PER_BUNDLE = 32
MAX_CATALOG_CANDIDATES = 128
BUNDLE_SUFFIXES = {".bundle", ".unity3d"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate-json-key")
        result[key] = value
    return result


def _read_bounded(path, limit):
    try:
        path = Path(path)
        before = path.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            return None
        if getattr(before, "st_file_attributes", 0) & 0x400:
            return None
        if before.st_size <= 0 or before.st_size > limit:
            return None
        with path.open("rb") as stream:
            after = os.fstat(stream.fileno())
            if not stat.S_ISREG(after.st_mode) or after.st_size != before.st_size:
                return None
            raw = stream.read(limit + 1)
        if len(raw) > limit or len(raw) != before.st_size:
            return None
        return raw
    except (OSError, ValueError, TypeError):
        return None


def _local_bundle(internal_id):
    if not isinstance(internal_id, str) or not internal_id.casefold().endswith(".bundle"):
        return None
    try:
        from catalog_graph import local_bundle
        return local_bundle(internal_id).casefold()
    except (ValueError, TypeError):
        return None


def _json_catalog_evidence(raw, source_path):
    try:
        document = json.loads(
            raw.decode("utf-8-sig", "strict"),
            object_pairs_hook=_unique_object,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError("non-finite")),
        )
        if not isinstance(document, dict) or not isinstance(document.get("m_InternalIds"), list):
            return None
        if not any(key in document for key in (
            "m_KeyDataString", "m_BucketDataString", "m_EntryDataString", "m_Entries"
        )):
            return None
        from catalog_graph import Catalog
        graph = Catalog(raw)
        bundle_references = set()
        stringtable_references = set()
        stringtable_addresses = set()
        for internal_id in graph.ids:
            candidate = _local_bundle(internal_id)
            if candidate:
                bundle_references.add(candidate)
        for key, bucket_index in graph.string_keys.items():
            for entry_index in graph.buckets[bucket_index]:
                location = graph.location(entry_index)
                if location["type"].rsplit(".", 1)[-1] != "StringTable":
                    continue
                stringtable_addresses.add((key, entry_index))
                for dependency in graph.dependencies(entry_index):
                    candidate = _local_bundle(dependency.get("internal_id"))
                    if candidate:
                        stringtable_references.add(candidate)
                        bundle_references.add(candidate)
                        if len(stringtable_references) > 4096:
                            raise ValueError("stringtable-reference-limit")
                if len(stringtable_addresses) > 2048:
                    raise ValueError("stringtable-address-limit")
        return {
            "recognized": True, "limited": False, "format": "json",
            "path": source_path,
            "bundle_references": sorted(bundle_references)[:4096],
            "stringtable_bundle_references": sorted(stringtable_references)[:4096],
            "stringtable_addresses": len(stringtable_addresses),
            "stringtable_graph_limited": False,
        }
    except Exception:
        return None


def parse_catalog_payload(raw, source_path="", embedded=False):
    if not isinstance(raw, (bytes, bytearray, memoryview)) or not 0 < len(raw) <= MAX_CATALOG_BYTES:
        return None
    raw = bytes(raw)
    if raw.lstrip().startswith(b"{"):
        evidence = _json_catalog_evidence(raw, source_path)
    else:
        evidence = parse_binary_catalog(raw, source_path)
    if evidence is None:
        return None
    if embedded:
        evidence["format"] = "embedded-" + evidence["format"]
    return evidence


def _remote_catalog_hint(raw):
    if not isinstance(raw, (bytes, bytearray, memoryview)) or not 0 < len(raw) <= MAX_SETTINGS_BYTES:
        return False
    try:
        document = json.loads(
            bytes(raw).decode("utf-8-sig", "strict"),
            object_pairs_hook=_unique_object,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError("non-finite")),
        )
    except Exception:
        return False

    def visit(value, parent_key=""):
        if isinstance(value, dict):
            return any(visit(child, str(key)) for key, child in value.items())
        if isinstance(value, list):
            return any(visit(child, parent_key) for child in value[:100000])
        if isinstance(value, str):
            folded = value.casefold()
            return (
                folded.startswith(("http://", "https://"))
                and ("catalog" in folded or "catalog" in parent_key.casefold())
                and any(suffix in folded for suffix in (".json", ".bin", ".bundle"))
            )
        return False
    return visit(document)


def _embedded_catalogs(raw, source_path):
    found = []
    try:
        import UnityPy
        environment = UnityPy.load(raw)
        objects = getattr(environment, "objects", ())
        if isinstance(objects, dict):
            objects = objects.values()
        for index, obj in enumerate(objects):
            if index >= 512 or len(found) >= MAX_TEXTASSETS_PER_BUNDLE:
                break
            if str(getattr(getattr(obj, "type", None), "name", "")).casefold() != "textasset":
                continue
            try:
                tree = obj.read_typetree()
                payload = tree.get("m_Script") if isinstance(tree, dict) else None
                if isinstance(payload, str):
                    payload = payload.encode("utf-8")
                if isinstance(payload, (bytes, bytearray, memoryview)):
                    evidence = parse_catalog_payload(payload, source_path, embedded=True)
                    if evidence is not None:
                        found.append(evidence)
            except Exception:
                continue
    except Exception:
        return []
    return found


def _empty_result():
    return {
        "schema": SCHEMA,
        "catalog_status": "not-found",
        "catalog_format": "",
        "catalog_paths": [],
        "catalogs_seen": 0,
        "catalogs_recognized": 0,
        "catalogs_unrecognized": 0,
        "catalog_probe_count": 0,
        "catalog_probe_limited": False,
        "remote_catalog_configured": False,
        "bundle_references": [],
        "stringtable_bundle_references": [],
        "stringtable_addresses": 0,
        "stringtable_graph_catalogs_recognized": 0,
        "stringtable_graph_catalogs_limited": 0,
    }


def discover_catalogs_from_rows(rows):
    """Inspect local catalog files by signature, then a bounded set of bundles."""
    rows = list(rows)
    result = _empty_result()
    direct = []
    settings = []
    bundles = []
    for path, relative, issue in rows:
        if path is None or issue or not isinstance(relative, str):
            continue
        pure = PurePosixPath(relative)
        name = pure.name.casefold()
        suffix = pure.suffix.casefold()
        parts = {part.casefold() for part in pure.parts}
        in_streaming = "streamingassets" in parts
        if in_streaming and name == "settings.json":
            settings.append((path, relative))
        if in_streaming and suffix in BUNDLE_SUFFIXES:
            try:
                info = path.lstat()
                size = info.st_size
                regular = stat.S_ISREG(info.st_mode)
            except OSError:
                size, regular = MAX_BUNDLE_BYTES + 1, False
            if regular:
                bundles.append((path, relative, size, name.startswith("catalog")))
        if suffix in (".json", ".bin") and name != "settings.json" and (
            name.startswith("catalog") or in_streaming
        ):
            direct.append((path, relative, suffix))

    for path, _relative in settings[:8]:
        raw = _read_bounded(path, MAX_SETTINGS_BYTES)
        if raw is not None and _remote_catalog_hint(raw):
            result["remote_catalog_configured"] = True

    direct.sort(key=lambda item: (
        0 if PurePosixPath(item[1]).name.casefold().startswith("catalog") else 1,
        0 if item[2] == ".bin" else 1,
        item[1].casefold(),
    ))
    recognized = []
    for path, relative, _suffix in direct[:MAX_CATALOG_CANDIDATES]:
        raw = _read_bounded(path, MAX_CATALOG_BYTES)
        evidence = parse_catalog_payload(raw, relative) if raw is not None else None
        if evidence is None:
            result["catalogs_unrecognized"] += 1
        else:
            recognized.append(evidence)
    result["catalogs_seen"] = min(len(direct), MAX_CATALOG_CANDIDATES)
    if len(direct) > MAX_CATALOG_CANDIDATES:
        result["catalog_probe_limited"] = True

    if not any(item["stringtable_addresses"] > 0 for item in recognized):
        bundles.sort(key=lambda item: (
            0 if item[3] else 1,
            item[2],
            item[1].casefold(),
        ))
        candidates = [item for item in bundles if 0 < item[2] <= MAX_BUNDLE_BYTES]
        if len(candidates) > MAX_BUNDLE_PROBES or len(candidates) < len(bundles):
            result["catalog_probe_limited"] = True
        total_bytes = 0
        for path, relative, size, _named in candidates[:MAX_BUNDLE_PROBES]:
            if total_bytes + size > MAX_BUNDLE_TOTAL_BYTES:
                result["catalog_probe_limited"] = True
                break
            raw = _read_bounded(path, MAX_BUNDLE_BYTES)
            if raw is None:
                continue
            total_bytes += len(raw)
            result["catalog_probe_count"] += 1
            embedded = _embedded_catalogs(raw, relative)
            if embedded:
                recognized.extend(embedded)
                if any(item["stringtable_addresses"] > 0 for item in embedded):
                    break

    result["catalogs_recognized"] = len(recognized)
    if recognized:
        formats = sorted({item["format"] for item in recognized})
        result["catalog_format"] = formats[0] if len(formats) == 1 else "mixed"
        result["catalog_paths"] = list(dict.fromkeys(
            item["path"] for item in recognized if item.get("path")
        ))[:3]
        bundle_references = set()
        stringtable_references = set()
        addresses = 0
        graph_recognized = 0
        graph_limited = 0
        for item in recognized:
            bundle_references.update(item["bundle_references"])
            stringtable_references.update(item["stringtable_bundle_references"])
            addresses += item["stringtable_addresses"]
            graph_recognized += int(item["stringtable_addresses"] > 0)
            graph_limited += int(item["stringtable_graph_limited"])
        result["bundle_references"] = sorted(bundle_references)[:4096]
        result["stringtable_bundle_references"] = sorted(stringtable_references)[:4096]
        result["stringtable_addresses"] = min(addresses, 2048)
        result["stringtable_graph_catalogs_recognized"] = graph_recognized
        result["stringtable_graph_catalogs_limited"] = graph_limited
        result["catalog_status"] = (
            "recognized-stringtables" if addresses > 0 else "recognized-no-stringtables"
        )
    elif result["remote_catalog_configured"]:
        result["catalog_status"] = "remote-catalog-configured"
    elif result["catalog_probe_limited"]:
        result["catalog_status"] = "not-found-probe-limited"
    elif result["catalogs_unrecognized"]:
        result["catalog_status"] = "unrecognized"
    return result


def family_catalog_summary(root, data):
    """Cross-version catalog detection while preserving the legacy R35 enum."""
    streaming_root = Path(root) / data / "StreamingAssets"
    if not streaming_root.is_dir():
        return "not-found", 0
    try:
        import readers
        rows = [
            (path, f"{data}/StreamingAssets/{relative}", issue)
            for path, relative, issue in readers._walk(streaming_root)
        ]
        result = discover_catalogs_from_rows(rows)
    except Exception:
        return "catalog-unverified", 0
    if result["stringtable_addresses"] > 0:
        return "local-json-stringtable-candidate", result["stringtable_addresses"]
    if result["catalogs_recognized"] > 0:
        return "local-json-no-stringtable", 0
    if result["catalog_status"] == "unrecognized":
        return "catalog-unverified", 0
    return "binary-or-unrecognized", 0


def install_r35_family_patch():
    try:
        import r35_family
        r35_family.catalog_summary = family_catalog_summary
        return True
    except Exception:
        return False
