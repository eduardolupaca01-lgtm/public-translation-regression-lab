"""Optional, read-only binary Unity asset reader using pinned UnityPy.

UnityPy's native typetree acceleration is disabled to keep malformed/untrusted
asset parsing inside the Python implementation. No asset is ever saved or patched.
"""
from __future__ import annotations

import gc
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .inventory import _entry, parse_text_resource

BINARY_SUFFIXES = {".assets", ".bundle", ".assetbundle", ".ab", ".unity3d", ".resource", ".ress"}
MAX_BINARY_FILES = 256
MAX_BINARY_FILE_BYTES = 256 * 1024 * 1024
MAX_BINARY_TOTAL_BYTES = 1024 * 1024 * 1024
MAX_OBJECTS_PER_FILE = 100_000
MAX_TEXT_UNITS_PER_FILE = 20_000
MAX_STRING_CHARS = 20_000
TEXT_FIELD = re.compile(r"(?:^|_)(?:text|localized|dialog|message|description|title|label|content|string|subtitle|caption)(?:$|_)", re.I)


def _decode_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        if not raw or len(raw) > MAX_STRING_CHARS * 4:
            return None
        try:
            return raw.decode("utf-8-sig", "strict")
        except UnicodeDecodeError:
            return None
    return None


def _walk_localized(value: Any, prefix: str = "", depth: int = 0):
    if depth > 16:
        return
    if isinstance(value, dict):
        for key, item in value.items():
            key_text = str(key)
            path = f"{prefix}/{key_text}" if prefix else key_text
            if isinstance(item, str) and TEXT_FIELD.search(key_text):
                yield path, item
            elif isinstance(item, (dict, list, tuple)):
                yield from _walk_localized(item, path, depth + 1)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value[:5000]):
            path = f"{prefix}/{index}" if prefix else str(index)
            if isinstance(item, (dict, list, tuple)):
                yield from _walk_localized(item, path, depth + 1)


def _asset_text_units(text: str, game_id: str, context: str, source_path: str) -> list[dict]:
    if not text or len(text) > MAX_STRING_CHARS * 20:
        return []
    stripped = text.lstrip("\ufeff \t\r\n")
    if stripped.startswith(("{", "[")):
        rows = parse_text_resource(text.encode("utf-8"), game_id, source_path + ".json")
        if rows:
            return rows
    if "\t" in text or ("," in text and "\n" in text):
        rows = parse_text_resource(text.encode("utf-8"), game_id, source_path + ".csv")
        if rows:
            return rows
    rows = []
    for index, line in enumerate(text.splitlines()):
        line = line.strip()
        if not line or len(line) > MAX_STRING_CHARS:
            continue
        row = _entry(game_id, source_path, f"{context}/line/{index}", line)
        if row:
            rows.append(row)
    return rows


def _unitypy_module():
    try:
        import UnityPy
        from UnityPy.helpers import TypeTreeHelper
    except ImportError:
        return None, None
    # The upstream project documents that the C implementation can crash Python.
    TypeTreeHelper.read_typetree_boost = None
    return UnityPy, TypeTreeHelper


def read_binary_asset(path: str | Path, game_id: str, *, unitypy_module=None) -> dict:
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError:
        return {"units": [], "status": "unreadable", "objects": 0}
    if not size or size > MAX_BINARY_FILE_BYTES:
        return {"units": [], "status": "size-limit", "objects": 0}

    if unitypy_module is None:
        unitypy_module, _ = _unitypy_module()
    if unitypy_module is None:
        return {"units": [], "status": "reader-unavailable", "objects": 0}

    units: list[dict] = []
    object_count = 0
    try:
        env = unitypy_module.load(str(path))
        for obj in env.objects:
            object_count += 1
            if object_count > MAX_OBJECTS_PER_FILE:
                return {"units": units, "status": "object-limit", "objects": object_count}
            type_name = getattr(getattr(obj, "type", None), "name", "")
            path_id = getattr(obj, "path_id", object_count)
            try:
                if type_name == "TextAsset":
                    parsed = obj.parse_as_object()
                    name = str(getattr(parsed, "m_Name", "") or f"TextAsset-{path_id}")
                    text = _decode_text(getattr(parsed, "m_Script", None))
                    if text:
                        units.extend(_asset_text_units(text, game_id, f"{name}/{path_id}", str(path)))
                elif type_name in {"MonoBehaviour", "ScriptableObject"}:
                    parsed = obj.parse_as_dict()
                    name = str(parsed.get("m_Name", "") or f"{type_name}-{path_id}") if isinstance(parsed, dict) else f"{type_name}-{path_id}"
                    for field_path, text in _walk_localized(parsed):
                        if len(units) >= MAX_TEXT_UNITS_PER_FILE:
                            break
                        row = _entry(game_id, str(path), f"{name}/{path_id}/{field_path}", text)
                        if row:
                            units.append(row)
                if len(units) >= MAX_TEXT_UNITS_PER_FILE:
                    break
            except Exception:
                # A malformed/unsupported object is isolated; other objects remain scannable.
                continue
        return {"units": units[:MAX_TEXT_UNITS_PER_FILE], "status": "read", "objects": object_count}
    except Exception as exc:
        return {"units": units[:MAX_TEXT_UNITS_PER_FILE], "status": "parse-error:" + type(exc).__name__, "objects": object_count}
    finally:
        try:
            del env
        except UnboundLocalError:
            pass
        gc.collect()


def scan_binary_assets(game_root: str | Path, game_id: str, *, unitypy_module=None,
                       max_files: int = MAX_BINARY_FILES,
                       max_total_bytes: int = MAX_BINARY_TOTAL_BYTES) -> dict:
    root = Path(game_root).expanduser().resolve(strict=True)
    paths = []
    total = 0
    for path in sorted(root.rglob("*"), key=lambda p: str(p).casefold()):
        try:
            if path.is_symlink() or not path.is_file() or path.suffix.casefold() not in BINARY_SUFFIXES:
                continue
            size = path.stat().st_size
        except OSError:
            continue
        if not size or size > MAX_BINARY_FILE_BYTES or total + size > max_total_bytes:
            continue
        paths.append(path)
        total += size
        if len(paths) >= max_files:
            break

    if not paths:
        return {"units": [], "counts": {"files_seen": 0, "files_read": 0, "objects": 0, "text_units": 0, "bytes_read": 0},
                "status": "no-binary-assets", "complete": True}
    if unitypy_module is None:
        unitypy_module, _ = _unitypy_module()
    if unitypy_module is None:
        return {"units": [], "counts": {"files_seen": len(paths), "files_read": 0, "objects": 0, "text_units": 0, "bytes_read": 0},
                "status": "reader-unavailable", "complete": False}

    rows = []
    files_read = objects = bytes_read = 0
    statuses = {}
    for path in paths:
        try:
            size = path.stat().st_size
            result = read_binary_asset(path, game_id, unitypy_module=unitypy_module)
            statuses[result["status"]] = statuses.get(result["status"], 0) + 1
            if result["status"] == "read":
                files_read += 1
                bytes_read += size
                objects += result["objects"]
                rows.extend(result["units"])
        except OSError:
            statuses["unreadable"] = statuses.get("unreadable", 0) + 1
    deduped = {}
    for row in rows:
        deduped[(row["id"], row["language"], row["text"])] = row
    complete = len(paths) < max_files and total < max_total_bytes and all(k == "read" for k in statuses)
    return {"units": sorted(deduped.values(), key=lambda r: (r["source_path"], r["context"], r["id"])),
            "counts": {"files_seen": len(paths), "files_read": files_read, "objects": objects,
                       "text_units": len(deduped), "bytes_read": bytes_read},
            "status": statuses, "complete": complete}
