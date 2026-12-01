"""R40 bounded, read-only Unity resource and text inventory.

The scanner never edits game files or executes game code. UnityPy parsing is
isolated in a short-lived worker process and receives only bounded file bytes.
"""
import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

_UNITY_R40_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_UNITY_R40_DIR))
sys.path.insert(0, str(_UNITY_R40_DIR.parent / "r41"))
sys.path.insert(0, str(_UNITY_R40_DIR.parent / "r42"))
sys.path.insert(0, str(_UNITY_R40_DIR.parent / "r43"))
sys.path.insert(0, str(_UNITY_R40_DIR.parent / "r44"))
sys.path.insert(0, str(_UNITY_R40_DIR.parent / "r45"))
from custom_collections import (
    SCHEMA as CUSTOM_COLLECTION_SCHEMA,
    collect_semantic_custom_fields,
)
from surface_matrix import (
    SCHEMA as SURFACE_MATRIX_SCHEMA,
    build_surface_coverage,
    classify_component_type,
)
from surface_readers import (
    SCHEMA as SURFACE_READER_SCHEMA,
    UXML_SCHEMA,
    extract_surface_component_tree,
    parse_uxml_bytes,
)
from structured import (
    MAX_DOCUMENT_BYTES,
    SCHEMA as STRUCTURED_READER_SCHEMA,
    build_translation_units,
)
from r42_extended import (
    SCHEMA as EXTENDED_READER_SCHEMA,
    EXTENDED_STRUCTURED_EXTENSIONS,
    build_dynamic_template_inventory,
    is_player_facing_field,
    parse_extended_structured_bytes,
    parse_extended_structured_text,
)

SCHEMA = "ia-unity-r40-readonly-inventory-v1"
MAX_FILES = 50000
MAX_TOTAL_BYTES = 1024 * 1024 * 1024
MAX_FILE_BYTES = 256 * 1024 * 1024
MAX_PARSE_BYTES = 128 * 1024 * 1024
MAX_TEXT_BYTES = 2 * 1024 * 1024
MAX_TEXT_CHARS = 100000
MAX_WORKER_OUTPUT = 8 * 1024 * 1024
MAX_OBJECTS = 250000
MAX_ENTRIES_PER_CONTAINER = 20000
MAX_TOTAL_TEXT_ENTRIES = 100000
MAX_CONTAINER_TEXT_CHARS = 4 * 1024 * 1024
MAX_TOTAL_TEXT_CHARS = 16 * 1024 * 1024
MAX_UNITYPY_CONTAINERS = 64
MAX_UNITYPY_TOTAL_PARSE_BYTES = 512 * 1024 * 1024
MAX_UNITYPY_TOTAL_SECONDS = 300
DEFAULT_TIMEOUT = 15

TEXT_EXTENSIONS = {
    ".txt", ".po", ".pot", ".strings", ".properties", ".ini", ".csv",
    ".tsv", ".json", ".xml", ".yaml", ".yml", ".bytes",
}
WHOLE_DOCUMENT_EXTENSIONS = {
    ".txt", ".po", ".pot", ".strings", ".properties", ".ini", ".bytes",
}
SERIALIZED_EXTENSIONS = {".assets", ".asset", ".unity", ".prefab"}
BUNDLE_SIGNATURES = (b"UnityFS", b"UnityRaw", b"UnityWeb")
BUNDLE_EXTENSIONS = {".bundle", ".unity3d"}

TEXT_FIELDS = {
    "m_text", "text", "m_placeholder", "m_placeholdertext", "placeholder",
    "m_label", "label", "m_title", "title", "m_description", "description",
    "m_message", "message", "m_caption", "caption", "m_notification",
    "notification", "m_subtitle", "subtitle", "m_content", "content",
    "m_tooltip", "tooltip", "m_hint", "hint", "m_helptext", "helptext",
    "m_localized", "localized", "localizedtext", "m_localizedtext",
}
SURFACE_TYPE_HINTS = (
    "text", "dropdown", "inputfield", "button", "localizedstring",
    "notification", "subtitle", "tooltip", "dialogue", "dialog", "choice",
    "option", "uielements", "uitoolkit", "labelelement", "textelement",
    "textfield", "dropdownfield", "visualelement", "label",
)
YAML_DOCUMENT = re.compile(r"^---\s+!u!(\d+)\s+&(-?\d+)\s*$")
YAML_FIELD = re.compile(r"^(?P<indent>\s*)(?:-\s*)?(?P<key>[A-Za-z_][A-Za-z0-9_]*):\s*(?P<value>.*)$")


class InventoryError(ValueError):
    pass


def _is_junction(path):
    checker = getattr(path, "is_junction", None)
    try:
        return bool(checker()) if checker else False
    except OSError:
        return True


def _is_link(path):
    try:
        return path.is_symlink() or _is_junction(path)
    except OSError:
        return True


def _safe_root(value):
    root = Path(value).expanduser()
    if _is_link(root):
        raise InventoryError("UNITY_R40_LINKED_ROOT")
    try:
        root = root.resolve(strict=True)
    except OSError:
        raise InventoryError("UNITY_R40_ROOT_UNAVAILABLE") from None
    if not root.is_dir() or _is_link(root):
        raise InventoryError("UNITY_R40_ROOT_NOT_DIRECTORY")
    return root


def _relative(path, root):
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        raise InventoryError("UNITY_R40_PATH_ESCAPE") from None
    pure = PurePosixPath(rel)
    if pure.is_absolute() or any(part in ("", ".", "..") for part in pure.parts):
        raise InventoryError("UNITY_R40_UNSAFE_RELATIVE_PATH")
    if "\\" in rel or "\x00" in rel:
        raise InventoryError("UNITY_R40_UNSAFE_RELATIVE_PATH")
    return rel


def _walk(root):
    """Yield ordinary files only; never follow symlinks or junctions."""
    stack = [root]
    seen = 0
    while stack:
        directory = stack.pop()
        if _is_link(directory):
            yield None, _relative(directory, root), "UNITY_R40_LINKED_DIRECTORY"
            continue
        entries = []
        try:
            with os.scandir(directory) as scan:
                for entry in scan:
                    seen += 1
                    if seen > MAX_FILES * 2:
                        yield None, ".", "UNITY_R40_ENTRY_LIMIT"
                        return
                    entries.append(entry)
            entries.sort(key=lambda item: item.name.casefold())
        except OSError:
            yield None, _relative(directory, root) if directory != root else ".", "UNITY_R40_DIRECTORY_READ_FAILED"
            continue
        subdirs = []
        for entry in entries:
            path = Path(entry.path)
            rel = _relative(path, root)
            try:
                if entry.is_symlink() or _is_junction(path):
                    yield None, rel, "UNITY_R40_LINK_SKIPPED"
                    continue
                if entry.is_dir(follow_symlinks=False):
                    subdirs.append(path)
                elif entry.is_file(follow_symlinks=False):
                    yield path, rel, None
            except OSError:
                yield None, rel, "UNITY_R40_ENTRY_STAT_FAILED"
        stack.extend(reversed(subdirs))


def _read_bounded(path, maximum):
    if _is_link(path):
        raise InventoryError("UNITY_R40_LINK_SKIPPED")
    try:
        before = path.stat(follow_symlinks=False)
    except OSError:
        raise InventoryError("UNITY_R40_FILE_STAT_FAILED") from None
    if not stat.S_ISREG(before.st_mode) or before.st_size < 0 or before.st_size > maximum:
        raise InventoryError("UNITY_R40_FILE_SIZE_OR_TYPE")
    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(str(path), flags)
        with os.fdopen(fd, "rb") as stream:
            raw = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
    except OSError:
        raise InventoryError("UNITY_R40_FILE_READ_FAILED") from None
    if len(raw) > maximum or len(raw) != before.st_size or after.st_size != before.st_size:
        raise InventoryError("UNITY_R40_FILE_CHANGED_OR_OVERSIZE")
    if getattr(before, "st_ino", 0) and getattr(after, "st_ino", 0) and before.st_ino != after.st_ino:
        raise InventoryError("UNITY_R40_FILE_IDENTITY_CHANGED")
    return raw


def _read_head(path, maximum=4096):
    if _is_link(path):
        raise InventoryError("UNITY_R40_LINK_SKIPPED")
    try:
        before = path.stat(follow_symlinks=False)
    except OSError:
        raise InventoryError("UNITY_R40_FILE_STAT_FAILED") from None
    if not stat.S_ISREG(before.st_mode):
        raise InventoryError("UNITY_R40_FILE_SIZE_OR_TYPE")
    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(str(path), flags)
        with os.fdopen(fd, "rb") as stream:
            raw = stream.read(maximum)
            after = os.fstat(stream.fileno())
    except OSError:
        raise InventoryError("UNITY_R40_FILE_READ_FAILED") from None
    if after.st_size != before.st_size:
        raise InventoryError("UNITY_R40_FILE_CHANGED_OR_OVERSIZE")
    if getattr(before, "st_ino", 0) and getattr(after, "st_ino", 0) and before.st_ino != after.st_ino:
        raise InventoryError("UNITY_R40_FILE_IDENTITY_CHANGED")
    return raw


def _decode_text(value):
    if isinstance(value, str):
        text = value
    elif isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        try:
            if raw.startswith(b"\xef\xbb\xbf"):
                text = raw.decode("utf-8-sig", "strict")
            elif raw.startswith(b"\xff\xfe"):
                text = raw.decode("utf-16", "strict")
            elif raw.startswith(b"\xfe\xff"):
                text = raw.decode("utf-16", "strict")
            else:
                text = raw.decode("utf-8", "strict")
        except UnicodeError:
            return None, "unsupported-encoding"
    else:
        return None, "not-text-value"
    if not text or len(text) > MAX_TEXT_CHARS or "\x00" in text:
        return None, "empty-or-oversize-text"
    controls = sum(1 for char in text if ord(char) < 32 and char not in "\r\n\t")
    if controls / max(1, len(text)) > 0.005 or not any(char.isalpha() for char in text):
        return None, "binary-or-nonlinguistic-content"
    return text, None


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _is_yaml_serialized(raw):
    head = raw[:4096].decode("utf-8-sig", "ignore")
    return "%YAML" in head or "--- !u!" in head


def _yaml_scalar(raw):
    value = raw.strip()
    if value in ("|", ">", "|-", ">-", "|+", ">+"):
        return None, "unsupported-yaml-block-scalar"
    if not value:
        return None, "empty-or-block-scalar"
    if value.startswith('"'):
        try:
            result = json.loads(value)
        except (ValueError, TypeError):
            return None, "unsupported-yaml-escape"
    elif value.startswith("'"):
        if len(value) < 2 or not value.endswith("'"):
            return None, "unterminated-yaml-string"
        result = value[1:-1].replace("''", "'")
    else:
        if value[0] in "&*!{}[]|>":
            return None, "unsupported-yaml-node"
        result = re.sub(r"\s+#.*$", "", value).strip()
    if not isinstance(result, str):
        return None, "non-string-yaml-scalar"
    return _decode_text(result)


def extract_yaml_fields(raw, relative_path):
    """Read only explicit player-facing serialized field names from Unity YAML."""
    try:
        text = raw.decode("utf-8-sig", "strict")
    except UnicodeError:
        return [], [{"code": "UNITY_R40_YAML_ENCODING_UNSUPPORTED", "path": relative_path}]
    if not _is_yaml_serialized(raw):
        return [], []
    entries, issues = [], []
    total_chars = 0
    class_id, object_id = "unknown", "unknown"
    for line_number, line in enumerate(text.splitlines(), 1):
        doc = YAML_DOCUMENT.match(line)
        if doc:
            class_id, object_id = doc.group(1), doc.group(2)
            continue
        field = YAML_FIELD.match(line)
        if not field or field.group("key").casefold() not in TEXT_FIELDS:
            continue
        value, reason = _yaml_scalar(field.group("value"))
        if reason:
            if reason not in ("empty-or-block-scalar", "binary-or-nonlinguistic-content"):
                issues.append({
                    "code": "UNITY_R40_YAML_FIELD_SKIPPED",
                    "path": relative_path,
                    "line": line_number,
                    "field": field.group("key"),
                    "reason": reason,
                })
            continue
        if total_chars + len(value) > MAX_CONTAINER_TEXT_CHARS:
            issues.append({"code": "UNITY_R40_YAML_TEXT_SIZE_LIMIT", "path": relative_path})
            break
        total_chars += len(value)
        entries.append({
            "source_kind": "unity_yaml_serialized_field",
            "context": relative_path + "#class:" + class_id + "/object:" + object_id +
                       "/" + field.group("key") + "@" + str(line_number),
            "field": field.group("key"),
            "text": value,
            "line": line_number,
        })
        if len(entries) >= MAX_ENTRIES_PER_CONTAINER:
            issues.append({"code": "UNITY_R40_YAML_ENTRY_LIMIT", "path": relative_path})
            break
    return entries, issues


def _walk_known_fields(value, prefix="", depth=0, budget=None):
    if budget is None:
        budget = [0]
    if depth > 12 or budget[0] >= 10000:
        return []
    found = []
    if isinstance(value, dict):
        for key in sorted(value.keys(), key=lambda item: str(item).casefold()):
            if not isinstance(key, str):
                continue
            child = value[key]
            budget[0] += 1
            location = (prefix + "/" + key) if prefix else key
            if key.casefold() in TEXT_FIELDS and isinstance(child, (str, bytes, bytearray, memoryview)):
                found.append((location, child))
            elif isinstance(child, (dict, list, tuple)):
                found.extend(_walk_known_fields(child, location, depth + 1, budget))
            if budget[0] >= 10000:
                break
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            budget[0] += 1
            location = prefix + "[" + str(index) + "]"
            if isinstance(child, (dict, list, tuple)):
                found.extend(_walk_known_fields(child, location, depth + 1, budget))
            if budget[0] >= 10000:
                break
    return found


def _decode_textasset_payload(value):
    if isinstance(value, str):
        text = value
    elif isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        if len(raw) > MAX_DOCUMENT_BYTES:
            return None, "textasset-document-size"
        try:
            if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
                text = raw.decode("utf-16", "strict")
            else:
                text = raw.decode("utf-8-sig", "strict")
        except UnicodeError:
            return None, "unsupported-encoding"
    else:
        return None, "not-text-value"
    if "\x00" in text or len(text.encode("utf-8", "replace")) > MAX_DOCUMENT_BYTES:
        return None, "textasset-document-size-or-nul"
    if any(0xD800 <= ord(char) <= 0xDFFF for char in text):
        return None, "textasset-surrogate"
    return text, None


def extract_textasset_tree(tree, relative_path, path_id="unknown"):
    if not isinstance(tree, dict):
        return [], [{"code": "UNITY_R40_TEXTASSET_TREE_INVALID", "path": relative_path}]
    name = tree.get("m_Name")
    name = (name if isinstance(name, str) else "unnamed")[:256]
    text, reason = _decode_textasset_payload(tree.get("m_Script"))
    if reason:
        return [], [{
            "code": "UNITY_R40_TEXTASSET_CONTENT_SKIPPED",
            "path": relative_path,
            "path_id": str(path_id),
            "reason": reason,
        }]
    asset_location = relative_path + "#TextAsset:" + str(path_id) + "/" + name
    structured = parse_extended_structured_text(text, Path(name).suffix, asset_location)
    if structured["state"] == "parsed":
        for item in structured["entries"]:
            item["asset_name"] = name
            item["asset_path_id"] = str(path_id)
        return structured["entries"], structured["issues"]
    if structured["state"] in ("pending", "failed"):
        return [], structured["issues"]
    plain_text, plain_reason = _decode_text(text)
    if plain_reason:
        return [], [{
            "code": "UNITY_R40_TEXTASSET_CONTENT_SKIPPED",
            "path": relative_path,
            "path_id": str(path_id),
            "reason": plain_reason,
        }]
    return [{
        "source_kind": "unity_textasset",
        "context": asset_location,
        "source_location": asset_location,
        "asset_name": name,
        "asset_path_id": str(path_id),
        "field": "m_Script",
        "text": plain_text,
    }], []


def _walk_custom_fields(value, prefix="", depth=0, budget=None, stats=None):
    if budget is None:
        budget = [0]
    if stats is None:
        stats = {"string_fields_seen": 0, "string_fields_ignored": 0}
    if depth > 12 or budget[0] >= 10000:
        return [], stats
    found = []
    if isinstance(value, dict):
        for key in sorted(value.keys(), key=lambda item: str(item).casefold()):
            if not isinstance(key, str):
                continue
            child = value[key]
            budget[0] += 1
            location = (prefix + "/" + key) if prefix else key
            if isinstance(child, (str, bytes, bytearray, memoryview)):
                stats["string_fields_seen"] += 1
                if is_player_facing_field(key):
                    found.append((location, child))
                else:
                    stats["string_fields_ignored"] += 1
            elif isinstance(child, (dict, list, tuple)):
                nested, stats = _walk_custom_fields(child, location, depth + 1, budget, stats)
                found.extend(nested)
            if budget[0] >= 10000:
                break
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            budget[0] += 1
            location = prefix + "[" + str(index) + "]"
            if isinstance(child, (dict, list, tuple)):
                nested, stats = _walk_custom_fields(child, location, depth + 1, budget, stats)
                found.extend(nested)
            elif isinstance(child, (str, bytes, bytearray, memoryview)):
                stats["string_fields_seen"] += 1
                stats["string_fields_ignored"] += 1
            if budget[0] >= 10000:
                break
    return found, stats


def extract_component_tree(tree, relative_path, type_name, path_id="unknown", allow_custom=False):
    entries, issues = [], []
    if allow_custom:
        fields, stats, traversal_issues = collect_semantic_custom_fields(
            tree, relative_path, is_player_facing_field
        )
        issues.extend(traversal_issues)
        stats["semantic_scalar_values_extracted"] = 0
        stats["collection_values_extracted"] = 0
        stats["semantic_candidates_rejected"] = 0
    else:
        fields = [(field_path, raw_value, "r40_known_field_allowlist")
                  for field_path, raw_value in _walk_known_fields(tree)]
        stats = {"string_fields_seen": 0, "string_fields_ignored": 0}
    for field_path, raw_value, field_detection in fields:
        text, reason = _decode_text(raw_value)
        if reason:
            if allow_custom:
                stats["semantic_candidates_rejected"] += 1
            continue
        entries.append({
            "source_kind": "unity_custom_component_candidate" if allow_custom else "unity_serialized_component",
            "context": relative_path + "#" + str(type_name) + ":" + str(path_id) + "/" + field_path,
            "source_location": relative_path + "#" + str(type_name) + ":" + str(path_id) + "/" + field_path,
            "component_type": str(type_name)[:128],
            "field": field_path,
            "field_detection": field_detection if allow_custom else "r40_known_field_allowlist",
            "text": text,
        })
        if allow_custom:
            if field_detection == "r45_semantic_string_collection":
                stats["collection_values_extracted"] += 1
            else:
                stats["semantic_scalar_values_extracted"] += 1
        if len(entries) >= MAX_ENTRIES_PER_CONTAINER:
            issues.append({"code": "UNITY_R40_COMPONENT_ENTRY_LIMIT", "path": relative_path})
            break
    if allow_custom:
        return entries, issues, stats
    return entries, issues


def _worker_extract(raw):
    """Executed only in a disposable child process; returns bounded text evidence."""
    try:
        import UnityPy
    except Exception:
        return {"status": "unavailable", "code": "UNITY_R40_UNITYPY_UNAVAILABLE", "entries": [], "issues": []}
    try:
        env = UnityPy.load(raw)
    except Exception as error:
        return {"status": "parse_failed", "code": "UNITY_R40_UNITYPY_PARSE_FAILED",
                "detail": type(error).__name__, "entries": [], "issues": []}
    objects = getattr(env, "objects", ())
    entries, issues = [], []
    object_count = 0
    textasset_count = 0
    surface_count = 0
    custom_count = 0
    custom_with_text_count = 0
    custom_string_fields_seen = 0
    custom_string_fields_ignored = 0
    custom_collection_fields_seen = 0
    custom_collection_values_seen = 0
    custom_collection_values_extracted = 0
    custom_collection_values_ignored = 0
    surface_type_counts = {}
    surface_type_text_counts = {}
    surface_type_overflow_count = 0
    total_text_chars = 0
    for obj in objects:
        object_count += 1
        if object_count > MAX_OBJECTS:
            issues.append({"code": "UNITY_R40_OBJECT_LIMIT"})
            break
        info = getattr(obj, "type", None)
        type_name = getattr(info, "name", "") or ""
        if not isinstance(type_name, str):
            type_name = str(type_name)
        folded = type_name.casefold()
        is_textasset = folded == "textasset"
        is_custom_mono = folded == "monobehaviour"
        surface_id = classify_component_type(type_name)
        is_surface = not is_textasset and (
            surface_id is not None or any(token in folded for token in SURFACE_TYPE_HINTS)
        )
        surface_type_key = type_name[:128]
        if is_surface:
            if surface_type_key in surface_type_counts:
                surface_type_counts[surface_type_key] += 1
            elif len(surface_type_counts) < 128:
                surface_type_counts[surface_type_key] = 1
                surface_type_text_counts[surface_type_key] = 0
            else:
                surface_type_overflow_count += 1
        if not (is_textasset or is_surface or is_custom_mono):
            continue
        try:
            tree = obj.read_typetree()
            path_id = getattr(obj, "path_id", "unknown")
            if is_textasset:
                found, warnings = extract_textasset_tree(tree, "<container>", path_id)
                textasset_count += 1
            elif is_custom_mono:
                found, warnings, field_stats = extract_component_tree(
                    tree, "<container>", type_name, path_id, allow_custom=True
                )
                custom_count += 1
                custom_string_fields_seen += field_stats["string_fields_seen"]
                custom_string_fields_ignored += field_stats["string_fields_ignored"]
                custom_collection_fields_seen += field_stats["collection_fields_seen"]
                custom_collection_values_seen += field_stats["collection_values_seen"]
                custom_collection_values_extracted += field_stats["collection_values_extracted"]
                custom_collection_values_ignored += field_stats["collection_values_ignored"]
                if found:
                    custom_with_text_count += 1
            else:
                if surface_id in {
                    "surface.guitext", "surface.textmesh", "surface.ugui",
                    "surface.tmp", "surface.ui_toolkit",
                }:
                    found, warnings = extract_surface_component_tree(
                        tree, "<container>", type_name, path_id, surface_id, _decode_text
                    )
                else:
                    found, warnings = extract_component_tree(tree, "<container>", type_name, path_id)
                surface_count += 1
            found_chars = sum(len(item.get("text", "")) for item in found)
            if total_text_chars + found_chars > MAX_CONTAINER_TEXT_CHARS:
                issues.append({"code": "UNITY_R40_CONTAINER_TEXT_SIZE_LIMIT"})
                break
            entries.extend(found)
            total_text_chars += found_chars
            if is_surface and found and surface_type_key in surface_type_text_counts:
                surface_type_text_counts[surface_type_key] += 1
            issues.extend(warnings)
        except Exception as error:
            issues.append({
                "code": "UNITY_R40_OBJECT_TYPETREE_FAILED",
                "type": type_name[:128],
                "path_id": str(getattr(obj, "path_id", "unknown"))[:80],
                "reason": type(error).__name__,
            })
        if len(entries) >= MAX_ENTRIES_PER_CONTAINER:
            issues.append({"code": "UNITY_R40_CONTAINER_ENTRY_LIMIT"})
            break
    return {
        "status": "parsed",
        "objects_seen": object_count,
        "textassets_seen": textasset_count,
        "surface_objects_seen": surface_count,
        "surface_type_counts": dict(sorted(surface_type_counts.items(), key=lambda item: item[0].casefold())),
        "surface_type_text_counts": dict(sorted(surface_type_text_counts.items(), key=lambda item: item[0].casefold())),
        "surface_type_overflow_count": surface_type_overflow_count,
        "custom_monobehaviours_seen": custom_count,
        "custom_monobehaviours_with_text": custom_with_text_count,
        "custom_string_fields_seen": custom_string_fields_seen,
        "custom_string_fields_ignored": custom_string_fields_ignored,
        "custom_collection_fields_seen": custom_collection_fields_seen,
        "custom_collection_values_seen": custom_collection_values_seen,
        "custom_collection_values_extracted": custom_collection_values_extracted,
        "custom_collection_values_ignored": custom_collection_values_ignored,
        "other_objects_skipped": max(0, object_count - textasset_count - surface_count - custom_count),
        "entries": entries[:MAX_ENTRIES_PER_CONTAINER],
        "issues": issues[:1000],
    }


def _worker_main():
    raw = sys.stdin.buffer.read(MAX_PARSE_BYTES + 1)
    if len(raw) > MAX_PARSE_BYTES:
        result = {"status": "held", "code": "UNITY_R40_PARSE_INPUT_LIMIT", "entries": [], "issues": []}
    else:
        result = _worker_extract(raw)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0 if result.get("status") == "parsed" else 2


def _run_unitypy(raw, timeout=DEFAULT_TIMEOUT):
    if type(timeout) not in (int, float) or not 1 <= timeout <= 60:
        raise InventoryError("UNITY_R40_INVALID_WORKER_TIMEOUT")
    script = str(Path(__file__).resolve())
    command = (
        [sys.executable, "--unitypy-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-I", script, "--unitypy-worker"]
    )
    try:
        completed = subprocess.run(
            command,
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
            env={key: value for key, value in os.environ.items()
                 if key.upper() in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG")},
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "code": "UNITY_R40_UNITYPY_TIMEOUT", "entries": [], "issues": []}
    except OSError:
        return {"status": "worker_failed", "code": "UNITY_R40_UNITYPY_WORKER_FAILED", "entries": [], "issues": []}
    if len(completed.stdout) > MAX_WORKER_OUTPUT:
        return {"status": "held", "code": "UNITY_R40_WORKER_OUTPUT_LIMIT", "entries": [], "issues": []}
    try:
        result = json.loads(completed.stdout.decode("utf-8", "strict"))
    except (UnicodeError, ValueError):
        return {"status": "worker_failed", "code": "UNITY_R40_WORKER_PROTOCOL_INVALID", "entries": [], "issues": []}
    if not isinstance(result, dict) or not isinstance(result.get("entries"), list):
        return {"status": "worker_failed", "code": "UNITY_R40_WORKER_PROTOCOL_INVALID", "entries": [], "issues": []}
    return result


def _classify(relative, path, raw_head):
    parts = [part.casefold() for part in PurePosixPath(relative).parts]
    name = path.name.casefold()
    suffix = path.suffix.casefold()
    categories = []
    if "streamingassets" in parts:
        categories.append("streamingassets")
    if "resources" in parts or name in ("resources.assets", "resources.resource"):
        categories.append("resources")
    if raw_head.startswith(BUNDLE_SIGNATURES) or suffix in BUNDLE_EXTENSIONS:
        categories.append("assetbundle_candidate")
    if suffix in SERIALIZED_EXTENSIONS or name in ("globalgamemanagers", "maindata") or re.fullmatch(r"level\d{1,3}", name):
        categories.append("serialized_unity_candidate")
    if suffix == ".uxml":
        categories.append("ui_toolkit_document_candidate")
    if suffix in TEXT_EXTENSIONS and "streamingassets" in categories:
        categories.append("streaming_text_candidate")
    return categories


def _streaming_document(raw, relative, suffix):
    if len(raw) > MAX_TEXT_BYTES:
        return None, {"code": "UNITY_R40_STREAMING_TEXT_SIZE_LIMIT", "path": relative}
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16", "strict")
        else:
            text = raw.decode("utf-8-sig", "strict")
    except UnicodeError:
        return None, {"code": "UNITY_R40_STREAMING_TEXT_ENCODING_UNSUPPORTED", "path": relative}
    if not text or "\x00" in text or not any(char.isalpha() for char in text):
        return None, {"code": "UNITY_R40_STREAMING_TEXT_NOT_LINGUISTIC", "path": relative}
    record = {
        "path": relative,
        "format": suffix.lstrip("."),
        "encoding": "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8",
        "size": len(raw),
        "sha256": _sha(raw),
        "characters": len(text),
        "lines": text.count("\n") + 1,
    }
    if suffix in WHOLE_DOCUMENT_EXTENSIONS and len(text) <= MAX_TEXT_CHARS:
        entry = {
            "source_kind": "streamingassets_text_document",
            "context": relative + "#document",
            "field": "document",
            "text": text,
        }
        issue = None
    elif suffix in WHOLE_DOCUMENT_EXTENSIONS:
        entry = None
        record["state"] = "document_character_limit"
        issue = {"code": "UNITY_R40_STREAMING_TEXT_CHARACTER_LIMIT", "path": relative}
    else:
        entry = None
        record["state"] = "structured_candidate_schema_not_selected"
        issue = {"code": "UNITY_R40_STRUCTURED_SCHEMA_PENDING", "path": relative}
    return (record, entry), issue


def scan(root, parse_unity_objects=True, worker_timeout=DEFAULT_TIMEOUT, unitypy_parser=None,
         unity_version=None, backend=None, architecture=None):
    """Build a bounded inventory. The root and every candidate are read-only."""
    root = _safe_root(root)
    files, entries, issues = [], [], []
    total_bytes = 0
    total_text_chars = 0
    unitypy_containers = 0
    unitypy_bytes = 0
    unitypy_started = time.monotonic()
    scanned = 0

    def add_entries(found, relative):
        nonlocal total_text_chars
        for item in found:
            if not isinstance(item, dict) or not isinstance(item.get("text"), str):
                continue
            text_size = len(item["text"])
            if len(entries) >= MAX_TOTAL_TEXT_ENTRIES or total_text_chars + text_size > MAX_TOTAL_TEXT_CHARS:
                issues.append({"code": "UNITY_R40_TOTAL_TEXT_BUDGET_LIMIT", "path": relative})
                return False
            entries.append(item)
            total_text_chars += text_size
        return True

    for path, relative, walk_issue in _walk(root):
        if walk_issue:
            issues.append({"code": walk_issue, "path": relative})
            continue
        if path is None:
            continue
        scanned += 1
        if scanned > MAX_FILES:
            issues.append({"code": "UNITY_R40_FILE_LIMIT", "path": "."})
            break
        try:
            info = path.stat(follow_symlinks=False)
        except OSError:
            issues.append({"code": "UNITY_R40_FILE_STAT_FAILED", "path": relative})
            continue
        if not stat.S_ISREG(info.st_mode):
            issues.append({"code": "UNITY_R40_NON_REGULAR_FILE_SKIPPED", "path": relative})
            continue
        total_bytes += info.st_size
        if total_bytes > MAX_TOTAL_BYTES:
            issues.append({"code": "UNITY_R40_TOTAL_SIZE_LIMIT", "path": relative})
            break
        if info.st_size > MAX_FILE_BYTES:
            issues.append({"code": "UNITY_R40_FILE_SIZE_LIMIT", "path": relative, "size": info.st_size})
            continue
        try:
            head = _read_head(path, 4096)
        except InventoryError as error:
            issues.append({"code": str(error), "path": relative})
            continue
        categories = _classify(relative, path, head[:16])
        if not categories:
            continue

        record = {
            "path": relative,
            "size": info.st_size,
            "categories": categories,
            "sha256": None,
            "parse_state": "inventory_only",
        }

        need_full_bytes = (
            "streaming_text_candidate" in categories or
            "ui_toolkit_document_candidate" in categories or
            "serialized_unity_candidate" in categories or
            "assetbundle_candidate" in categories
        )
        raw = None
        if need_full_bytes:
            maximum = MAX_TEXT_BYTES if (
                ("streaming_text_candidate" in categories or "ui_toolkit_document_candidate" in categories)
                and not ("serialized_unity_candidate" in categories or "assetbundle_candidate" in categories)
            ) else MAX_PARSE_BYTES
            if info.st_size > maximum:
                record["parse_state"] = "size_held"
                issues.append({"code": "UNITY_R40_PARSE_FILE_SIZE_LIMIT", "path": relative, "size": info.st_size})
            else:
                try:
                    raw = _read_bounded(path, maximum)
                    record["sha256"] = _sha(raw)
                except InventoryError as error:
                    record["parse_state"] = "read_failed"
                    issues.append({"code": str(error), "path": relative})

        if raw is not None and "ui_toolkit_document_candidate" in categories:
            uxml = parse_uxml_bytes(raw, relative)
            record["structured_state"] = uxml["state"]
            record["structured_schema"] = uxml.get("schema")
            record["structured_entries"] = len(uxml["entries"])
            record["ui_toolkit_element_count"] = uxml.get("element_count", 0)
            record["ui_toolkit_unsupported_elements"] = uxml.get("unsupported_elements", [])
            record["surface_type_counts"] = uxml.get("surface_type_counts", {})
            record["surface_type_text_counts"] = uxml.get("surface_type_text_counts", {})
            record["surface_objects_seen"] = sum(record["surface_type_counts"].values())
            record["surface_type_overflow_count"] = uxml.get("surface_type_overflow_count", 0)
            record["parse_state"] = "ui_toolkit_uxml_read" if uxml["state"] == "parsed" else uxml["state"]
            if uxml["state"] == "parsed":
                add_entries(uxml["entries"], relative)
            issues.extend(uxml["issues"])

        if raw is not None and "streaming_text_candidate" in categories:
            suffix = path.suffix.casefold()
            if suffix in EXTENDED_STRUCTURED_EXTENSIONS:
                structured = parse_extended_structured_bytes(raw, suffix, relative)
                record["structured_state"] = structured["state"]
                record["structured_schema"] = structured.get("schema")
                record["structured_entries"] = len(structured["entries"])
                if structured["state"] == "parsed":
                    record["parse_state"] = "structured_read"
                    add_entries(structured["entries"], relative)
                else:
                    issues.extend(structured["issues"])
            else:
                parsed, issue = _streaming_document(raw, relative, suffix)
                if issue:
                    issues.append(issue)
                elif parsed:
                    doc, entry = parsed
                    record["streaming_document"] = doc
                    if entry:
                        add_entries([entry], relative)

        if raw is not None and "serialized_unity_candidate" in categories and _is_yaml_serialized(raw):
            found, warnings = extract_yaml_fields(raw, relative)
            add_entries(found, relative)
            issues.extend(warnings)
            record["parse_state"] = "yaml_serialized_fields_read"

        is_binary_unity = (
            "assetbundle_candidate" in categories or
            ("serialized_unity_candidate" in categories and not _is_yaml_serialized(raw or b""))
        )
        if raw is not None and parse_unity_objects and is_binary_unity:
            elapsed = time.monotonic() - unitypy_started
            if unitypy_containers >= MAX_UNITYPY_CONTAINERS:
                parsed = {"status": "budget_held", "code": "UNITY_R40_UNITYPY_CONTAINER_BUDGET_LIMIT", "entries": [], "issues": []}
            elif unitypy_bytes + len(raw) > MAX_UNITYPY_TOTAL_PARSE_BYTES:
                parsed = {"status": "budget_held", "code": "UNITY_R40_UNITYPY_TOTAL_BYTES_BUDGET_LIMIT", "entries": [], "issues": []}
            elif elapsed >= MAX_UNITYPY_TOTAL_SECONDS:
                parsed = {"status": "budget_held", "code": "UNITY_R40_UNITYPY_TIME_BUDGET_LIMIT", "entries": [], "issues": []}
            else:
                unitypy_containers += 1
                unitypy_bytes += len(raw)
                remaining_seconds = max(1, MAX_UNITYPY_TOTAL_SECONDS - elapsed)
                if unitypy_parser is None:
                    parsed = _run_unitypy(raw, min(worker_timeout, remaining_seconds))
                else:
                    try:
                        parsed = unitypy_parser(raw, relative)
                    except Exception as error:
                        parsed = {"status": "parse_failed", "code": "UNITY_R40_INJECTED_PARSER_FAILED",
                                  "detail": type(error).__name__, "entries": [], "issues": []}
            if not isinstance(parsed, dict) or not isinstance(parsed.get("entries"), list):
                parsed = {"status": "worker_failed", "code": "UNITY_R40_WORKER_PROTOCOL_INVALID",
                          "entries": [], "issues": []}
            record["parse_state"] = parsed.get("status", "unknown")
            copied_entries = []
            for item in parsed.get("entries", [])[:MAX_ENTRIES_PER_CONTAINER]:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    copied = dict(item)
                    for location_field in ("context", "source_location"):
                        if isinstance(copied.get(location_field), str):
                            copied[location_field] = copied[location_field].replace("<container>", relative)
                    if not copied.get("source_location"):
                        copied["source_location"] = relative
                    copied_entries.append(copied)
            add_entries(copied_entries, relative)
            for issue in parsed.get("issues", [])[:1000]:
                if isinstance(issue, dict):
                    copied_issue = dict(issue)
                    issue_location = copied_issue.pop("path", None)
                    if isinstance(issue_location, str):
                        copied_issue["source_location"] = issue_location.replace("<container>", relative)
                    issues.append({"path": relative, **copied_issue})
            if parsed.get("code"):
                issues.append({"code": parsed["code"], "path": relative})
            record["objects_seen"] = parsed.get("objects_seen", 0)
            record["textassets_seen"] = parsed.get("textassets_seen", 0)
            record["surface_objects_seen"] = parsed.get("surface_objects_seen", 0)
            def bounded_type_counts(value):
                if not isinstance(value, dict):
                    return {}
                return {
                    str(key)[:128]: count
                    for key, count in sorted(value.items(), key=lambda item: str(item[0]).casefold())[:128]
                    if isinstance(key, str) and type(count) is int and 0 <= count <= MAX_OBJECTS
                }
            record["surface_type_counts"] = bounded_type_counts(parsed.get("surface_type_counts"))
            record["surface_type_text_counts"] = bounded_type_counts(parsed.get("surface_type_text_counts"))
            overflow_count = parsed.get("surface_type_overflow_count", 0)
            record["surface_type_overflow_count"] = (
                overflow_count if type(overflow_count) is int and 0 <= overflow_count <= MAX_OBJECTS else 0
            )
            record["custom_monobehaviours_seen"] = parsed.get("custom_monobehaviours_seen", 0)
            record["custom_monobehaviours_with_text"] = parsed.get("custom_monobehaviours_with_text", 0)
            record["custom_string_fields_seen"] = parsed.get("custom_string_fields_seen", 0)
            record["custom_string_fields_ignored"] = parsed.get("custom_string_fields_ignored", 0)
            for field in (
                "custom_collection_fields_seen", "custom_collection_values_seen",
                "custom_collection_values_extracted", "custom_collection_values_ignored",
            ):
                value = parsed.get(field, 0)
                record[field] = value if type(value) is int and 0 <= value <= MAX_OBJECTS else 0
            record["other_objects_skipped"] = parsed.get("other_objects_skipped", 0)
        elif raw is not None and is_binary_unity and not parse_unity_objects:
            record["parse_state"] = "inventory_only_parse_disabled"
            issues.append({"code": "UNITY_R40_UNITYPY_PARSE_DISABLED", "path": relative})

        files.append(record)

    files.sort(key=lambda row: row["path"].casefold())
    entries.sort(key=lambda row: (
        str(row.get("context", "")).casefold(),
        str(row.get("source_location", "")).casefold(),
        str(row.get("text", "")),
    ))
    translation_units = build_translation_units(entries)
    dynamic_templates, template_issues = build_dynamic_template_inventory(entries)
    issues.extend(template_issues)
    issues.sort(key=lambda row: (row.get("path", "").casefold(), row.get("code", "")))
    aggregate_surface_types = {}
    aggregate_surface_types_with_text = {}
    for file_row in files:
        for type_name, count in (file_row.get("surface_type_counts") or {}).items():
            aggregate_surface_types[type_name] = aggregate_surface_types.get(type_name, 0) + count
        for type_name, count in (file_row.get("surface_type_text_counts") or {}).items():
            aggregate_surface_types_with_text[type_name] = aggregate_surface_types_with_text.get(type_name, 0) + count
    counts = {
        "files_scanned": scanned,
        "files_in_inventory": len(files),
        "bytes_seen": total_bytes,
        "streamingassets_files": sum("streamingassets" in row["categories"] for row in files),
        "resources_files": sum("resources" in row["categories"] for row in files),
        "assetbundle_candidates": sum("assetbundle_candidate" in row["categories"] for row in files),
        "serialized_unity_candidates": sum("serialized_unity_candidate" in row["categories"] for row in files),
        "text_entries": len(entries),
        "translation_units": len(translation_units),
        "deduplicated_occurrences": len(entries) - len(translation_units),
        "dynamic_template_units": len(dynamic_templates),
        "dynamic_template_occurrences": sum(row["occurrence_count"] for row in dynamic_templates),
        "custom_monobehaviours_seen": sum(row.get("custom_monobehaviours_seen", 0) for row in files),
        "custom_monobehaviours_with_text": sum(row.get("custom_monobehaviours_with_text", 0) for row in files),
        "custom_string_fields_seen": sum(row.get("custom_string_fields_seen", 0) for row in files),
        "custom_string_fields_ignored": sum(row.get("custom_string_fields_ignored", 0) for row in files),
        "custom_collection_fields_seen": sum(row.get("custom_collection_fields_seen", 0) for row in files),
        "custom_collection_values_seen": sum(row.get("custom_collection_values_seen", 0) for row in files),
        "custom_collection_values_extracted": sum(row.get("custom_collection_values_extracted", 0) for row in files),
        "custom_collection_values_ignored": sum(row.get("custom_collection_values_ignored", 0) for row in files),
        "structured_documents": sum("structured_state" in row for row in files),
        "structured_documents_parsed": sum(row.get("structured_state") == "parsed" for row in files),
        "structured_entries": sum(row.get("structured_entries", 0) for row in files),
        "ui_toolkit_uxml_documents": sum("ui_toolkit_document_candidate" in row.get("categories", []) for row in files),
        "ui_toolkit_uxml_documents_parsed": sum(
            "ui_toolkit_document_candidate" in row.get("categories", []) and row.get("structured_state") == "parsed"
            for row in files
        ),
        "ui_toolkit_elements_observed": sum(row.get("ui_toolkit_element_count", 0) for row in files),
        "text_characters": total_text_chars,
        "unitypy_containers_attempted": unitypy_containers,
        "unitypy_bytes_attempted": unitypy_bytes,
        "textassets_seen": sum(row.get("textassets_seen", 0) for row in files),
        "surface_objects_seen": sum(row.get("surface_objects_seen", 0) for row in files),
        "surface_type_counts": dict(sorted(aggregate_surface_types.items(), key=lambda item: item[0].casefold())),
        "surface_type_text_counts": dict(sorted(aggregate_surface_types_with_text.items(), key=lambda item: item[0].casefold())),
        "surface_type_overflow_count": sum(row.get("surface_type_overflow_count", 0) for row in files),
        "other_serialized_objects_skipped": sum(row.get("other_objects_skipped", 0) for row in files),
    }
    blocking_suffixes = (
        "LIMIT", "FAILED", "SKIPPED", "UNSUPPORTED", "HELD", "UNAVAILABLE",
        "PENDING", "INVALID", "OVERSIZE", "CHANGED", "DISABLED", "BUDGET",
    )
    blocking = any(
        item.get("code", "").startswith(("UNITY_R41_", "UNITY_R42_", "UNITY_R44_", "UNITY_R45_"))
        or item.get("code", "").endswith(blocking_suffixes)
        or "PARSE_FAILED" in item.get("code", "")
        or "NOT_LINGUISTIC" in item.get("code", "")
        for item in issues
    )
    surface_coverage = build_surface_coverage(
        {
            "files": files,
            "text_entries": entries,
            "issues": issues,
            "dynamic_templates": dynamic_templates,
        },
        unity_version=unity_version,
        backend=backend,
        architecture=architecture,
    )
    return {
        "schema": SCHEMA,
        "root": str(root),
        "read_only": True,
        "game_executed": False,
        "game_files_modified": False,
        "translation_performed": False,
        "install_allowed": False,
        "native_render_certified": False,
        "complete": not blocking,
        "structured_reader_schema": STRUCTURED_READER_SCHEMA,
        "extended_reader_schema": EXTENDED_READER_SCHEMA,
        "surface_matrix_schema": SURFACE_MATRIX_SCHEMA,
        "surface_reader_schema": SURFACE_READER_SCHEMA,
        "custom_collection_reader_schema": CUSTOM_COLLECTION_SCHEMA,
        "coverage": {
            "streamingassets_plain_text": "bounded_documents_only",
            "streamingassets_structured_formats": "r41_json_csv_xml_plus_r42_tsv_yaml_gettext_po",
            "textasset_structured_formats": "r41_json_csv_xml_plus_r42_tsv_yaml_gettext_po",
            "contextual_deduplication": "exact_text_language_and_context_group",
            "custom_monobehaviours": "r45_semantic_scalar_and_named_collection_allowlist_only",
            "custom_component_string_collections": "r45_semantic_field_named_string_arrays_only",
            "dynamic_template_analysis": "static_placeholder_and_markup_evidence_only",
            "runtime_generated_text": "static_templates_only_no_live_values",
            "textasset": "read_when_unitypy_type_tree_and_text_decode_succeed",
            "known_serialized_surface_fields": "allowlist_only",
            "surface_matrix": "r43_version_candidates_compared_with_serialized_inventory_evidence",
            "surface_specific_serialized_readers": "r44_per_surface_field_allowlists",
            "ui_toolkit_uxml": "r44_bounded_uxml_text_attribute_reader",
            "unitypy_parse_budget": {
                "max_containers": MAX_UNITYPY_CONTAINERS,
                "max_bytes": MAX_UNITYPY_TOTAL_PARSE_BYTES,
                "max_seconds": MAX_UNITYPY_TOTAL_SECONDS,
            },
            "total_text_budget_characters": MAX_TOTAL_TEXT_CHARS,
            "all_game_text_covered": False,
        },
        "counts": counts,
        "files": files,
        "text_entries": entries,
        "translation_units": translation_units,
        "dynamic_templates": dynamic_templates,
        "template_analysis_issues": template_issues,
        "surface_coverage": surface_coverage,
        "issues": issues,
        "interpretation": (
            "Inventory and extracted strings are evidence candidates only. They do not prove "
            "that all game text is covered, that OPUS translated it, or that native UI presented it."
        ),
    }


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "--unitypy-worker":
        return _worker_main()
    parser = argparse.ArgumentParser(description="Unity R40 bounded read-only resource inventory")
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--no-unitypy", action="store_true")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--unity-version")
    parser.add_argument("--backend", choices=("mono", "il2cpp"))
    parser.add_argument("--arch", choices=("x86", "x64"))
    args = parser.parse_args(argv)
    try:
        report = scan(
            args.root,
            parse_unity_objects=not args.no_unitypy,
            worker_timeout=args.timeout,
            unity_version=args.unity_version,
            backend=args.backend,
            architecture=args.arch,
        )
    except InventoryError as error:
        print(json.dumps({"schema": SCHEMA, "error": str(error), "read_only": True}, separators=(",", ":")))
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
