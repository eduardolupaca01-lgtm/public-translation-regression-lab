"""Complete read-only inventory for supported Unity text resources and binary assets."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import stat
import xml.etree.ElementTree as ET
from pathlib import Path

from .unitypy_reader import BINARY_SUFFIXES, scan_binary_assets

TEXT_SUFFIXES = {".json", ".csv", ".xml", ".yaml", ".yml", ".txt", ".ini", ".po", ".properties", ".strings", ".asset", ".prefab", ".unity", ".bytes", ".textasset"}
SKIP_DIRS = {"ia traductora", "bepinex", "melonloader", ".git", "temp", "obj", "library", "logs", "crash reports"}
# No product-level file, total-byte, or text-count ceiling.
MAX_FILES = None
MAX_FILE_BYTES = None
MAX_TOTAL_BYTES = None
MAX_TEXT_CHARS = None
MAX_UNITS_PER_TEXT_FILE = None
JAPANESE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff]")
ENGLISH_CUES = {"play", "start", "continue", "options", "save", "load", "exit", "attack", "menu", "welcome", "press", "select", "new", "game", "yes", "no", "hello", "open", "close", "settings", "back", "next", "return", "inventory", "quest", "use", "cancel", "confirm", "level", "quit", "pause", "resume", "shop", "buy", "sell", "item", "equip", "skill", "magic", "fight", "talk", "choose", "enter", "leave", "accept", "decline", "the", "and", "you", "your", "this", "that", "is", "are", "was", "were", "to", "of", "in", "on", "for", "with", "not", "have", "will", "what", "where", "when", "who", "why", "how", "please", "thank"}


def source_language(text: str, declared: str | None = None) -> str | None:
    if declared in {"en", "ja"}:
        return declared
    if JAPANESE.search(text):
        return "ja"
    words = set(re.findall(r"[A-Za-z]+", text.casefold()))
    if words & ENGLISH_CUES:
        return "en"
    # Include ordinary Latin-script UI strings even without an English cue word.
    if re.search(r"[A-Za-z]", text):
        return "en"
    return None


def _stable_id(game_id: str, context: str, language: str, text: str, supplied: str = "") -> str:
    if supplied and re.fullmatch(r"[A-Za-z0-9_.:/-]{1,256}", supplied):
        return supplied
    raw = "\0".join((game_id, context, language, text)).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _path_language(path: str) -> str | None:
    parts = {part.casefold() for part in Path(path).parts}
    name = Path(path).stem.casefold()
    if parts.intersection({"ja", "jp", "jpn", "japanese"}) or name.endswith(("_ja", ".ja", "-ja", "_jp", "-jp")):
        return "ja"
    if parts.intersection({"en", "eng", "english"}) or name.endswith(("_en", ".en", "-en")):
        return "en"
    return None


def _entry(game_id: str, path: str, context: str, text: object, language: str | None = None, supplied_id: str = "") -> dict | None:
    if not isinstance(text, str) or not text.strip():
        return None
    lang = source_language(text, language) or _path_language(path)
    if lang not in {"en", "ja"}:
        return None
    context = (context or path).strip()[:512]
    return {"id": _stable_id(game_id, context, lang, text, supplied_id), "context": context, "language": lang, "text": text, "source_path": path.replace("\\", "/"), "priority": 1}


def _walk_json(value, game_id: str, path: str, out: list[dict], context: str = "", inherited_lang: str | None = None, inherited_id: str = "") -> None:
    if isinstance(value, list):
        for index, item in enumerate(value):
            _walk_json(item, game_id, path, out, f"{context}/{index}" if context else str(index), inherited_lang, inherited_id)
    elif isinstance(value, dict):
        local_context = str(value.get("context") or value.get("key") or value.get("id") or context or path)[:512]
        local_id = str(value.get("id") or value.get("key") or inherited_id)
        declared = value.get("language") or value.get("lang") or inherited_lang
        if isinstance(value.get("text"), str):
            row = _entry(game_id, path, local_context, value["text"], str(declared) if declared else None, local_id)
            if row:
                out.append(row)
        for locale, lang in (("en", "en"), ("english", "en"), ("ja", "ja"), ("japanese", "ja")):
            if isinstance(value.get(locale), str):
                row = _entry(game_id, path, local_context, value[locale], lang, local_id)
                if row:
                    out.append(row)
        for key, item in value.items():
            if isinstance(item, str) and str(key).casefold() != "text" and re.search(r"text|localized|dialog|message|description|title|label|content|string|subtitle|caption", str(key), re.I):
                row = _entry(game_id, path, local_context, item, str(declared) if declared else None, local_id)
                if row:
                    out.append(row)
            elif isinstance(item, (dict, list)):
                _walk_json(item, game_id, path, out, f"{local_context}/{key}"[:512], str(declared) if declared else None, local_id)


def _parse_csv(raw: str, game_id: str, path: str) -> list[dict]:
    rows = []
    reader = csv.DictReader(raw.splitlines())
    fields = {str(x).strip().casefold() for x in (reader.fieldnames or [])}
    if not fields.intersection({"text", "en", "english", "ja", "japanese", "source"}):
        return rows
    for index, item in enumerate(reader):
        context = item.get("context") or item.get("key") or item.get("id") or f"{Path(path).stem}/{index}"
        supplied_id = item.get("id") or item.get("key") or ""
        for col, lang in (("text", item.get("language") or item.get("lang")), ("source", item.get("language") or item.get("lang")), ("en", "en"), ("english", "en"), ("ja", "ja"), ("japanese", "ja")):
            if col in item and item.get(col):
                row = _entry(game_id, path, context, item[col], lang, supplied_id)
                if row:
                    rows.append(row)
    return rows


def _parse_xml(raw: str, game_id: str, path: str) -> list[dict]:
    rows = []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return rows
    for index, node in enumerate(root.iter()):
        tag = node.tag.rsplit("}", 1)[-1].casefold()
        if tag not in {"string", "entry", "text", "translation", "localizedstring"}:
            continue
        value = node.text or node.attrib.get("text") or node.attrib.get("value")
        context = node.attrib.get("name") or node.attrib.get("key") or node.attrib.get("id") or f"{Path(path).stem}/{index}"
        lang = node.attrib.get("language") or node.attrib.get("lang")
        row = _entry(game_id, path, context, value, lang, node.attrib.get("id", ""))
        if row:
            rows.append(row)
    return rows


def _parse_key_value(raw: str, game_id: str, path: str) -> list[dict]:
    rows = []
    if path.casefold().endswith(".po"):
        msgid = None
        for line in raw.splitlines():
            if line.startswith("msgid "):
                try: msgid = json.loads(line[6:])
                except ValueError: msgid = None
            elif line.startswith("msgstr ") and msgid:
                row = _entry(game_id, path, f"{Path(path).stem}/{hashlib.sha1(msgid.encode()).hexdigest()[:12]}", msgid, None)
                if row:
                    rows.append(row)
                msgid = None
        return rows
    for index, line in enumerate(raw.splitlines()):
        match = re.match(r"\s*([^#;][^=:]{0,255})\s*[=:]\s*(.*?)\s*$", line)
        if not match:
            continue
        key, value = match.group(1).strip(), match.group(2)
        if not value or not re.search(r"text|dialog|message|title|label|name|play|menu|option|string", key, re.I):
            continue
        row = _entry(game_id, path, key or f"line/{index}", value, None)
        if row:
            rows.append(row)
    return rows


def _yaml_scalar(value: str) -> str:
    value = value.strip()
    if value.startswith('"'):
        try: return json.loads(value)
        except ValueError: return value.strip('"')
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    return value.split(" #", 1)[0].strip()


def _parse_unity_yaml(raw: str, game_id: str, path: str) -> list[dict]:
    rows = []
    table_match = re.search(r"(?m)^\s*m_TableCollectionName:\s*(.+?)\s*$", raw)
    table_name = _yaml_scalar(table_match.group(1)) if table_match else Path(path).stem
    starts = list(re.finditer(r"(?m)^\s*-\s*m_Id:\s*([^\r\n]+)", raw))
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(raw)
        block = raw[match.start():end]
        localized = re.search(r"(?m)^\s*m_Localized:\s*(.+?)\s*$", block)
        if not localized:
            continue
        key = _yaml_scalar(match.group(1))
        value = _yaml_scalar(localized.group(1))
        row = _entry(game_id, path, f"{table_name}/{key}", value, _path_language(path), key)
        if row:
            rows.append(row)
    if not rows:
        for index, match in enumerate(re.finditer(r"(?m)^\s*m_(?:Text|Name|LocalizedText):\s*(.+?)\s*$", raw)):
            value = _yaml_scalar(match.group(1))
            row = _entry(game_id, path, f"{table_name}/{index}", value, _path_language(path))
            if row:
                rows.append(row)
    return rows


def decode_resource_text(raw: bytes) -> str | None:
    """Decode bounded UTF-8/UTF-16 text without treating arbitrary binary as text."""
    if not raw:
        return None
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            return raw.decode("utf-16", "strict")
        if raw.startswith(b"\xef\xbb\xbf"):
            return raw.decode("utf-8-sig", "strict")
        try:
            return raw.decode("utf-8", "strict")
        except UnicodeDecodeError:
            pass
        if len(raw) % 2:
            return None
        for encoding in ("utf-16le", "utf-16be"):
            try:
                candidate = raw.decode(encoding, "strict")
            except UnicodeDecodeError:
                continue
            if not candidate or "\x00" in candidate:
                continue
            printable = sum(char.isprintable() or char in "\r\n\t" for char in candidate)
            if printable / len(candidate) >= 0.85:
                return candidate
        return None
    except UnicodeDecodeError:
        return None


def parse_text_resource(raw: bytes, game_id: str, path: str) -> list[dict]:
    if not raw or (MAX_FILE_BYTES is not None and len(raw) > MAX_FILE_BYTES):
        return []
    text = decode_resource_text(raw)
    if text is None:
        return []
    suffix = Path(path).suffix.casefold()
    try:
        if suffix == ".json":
            value = json.loads(text)
            rows: list[dict] = []
            _walk_json(value, game_id, path, rows)
            return rows
        if suffix == ".csv":
            return _parse_csv(text, game_id, path)
        if suffix == ".xml":
            return _parse_xml(text, game_id, path)
        if suffix in {".asset", ".prefab", ".unity", ".yaml", ".yml"}:
            return _parse_unity_yaml(text, game_id, path)
        if suffix in {".ini", ".txt", ".properties", ".strings", ".po"}:
            return _parse_key_value(text, game_id, path)
        if suffix in {".bytes", ".textasset"}:
            if text.lstrip().startswith(("{", "[")):
                try:
                    value = json.loads(text)
                    rows: list[dict] = []
                    _walk_json(value, game_id, path, rows)
                    if rows:
                        return rows
                except ValueError:
                    pass
            if "," in text and "\\n" in text:
                rows = _parse_csv(text, game_id, path)
                if rows:
                    return rows
            rows = _parse_key_value(text, game_id, path)
            if rows:
                return rows
            result = []
            for index, line in enumerate(text.splitlines()):
                row = _entry(game_id, path, "line/{}".format(index), line)
                if row:
                    result.append(row)
            return result
    except (ValueError, TypeError, csv.Error):
        return []
    return []


def scan_resources(game_root: str | os.PathLike[str], game_id: str, *, max_files: int | None = None,
                   max_total_bytes: int | None = None, include_binary_assets: bool = True,
                   unitypy_module=None) -> dict:
    requested_root = Path(game_root).expanduser().absolute()
    if requested_root.is_symlink():
        raise ValueError("UNITY_E1_GAME_ROOT_LINKED")
    root = requested_root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("UNITY_E1_GAME_ROOT_INVALID")
    rows: list[dict] = []
    seen = set()
    scanned = skipped = total_bytes = 0
    unsupported = set()
    stack = [root]
    while stack and (max_files is None or scanned < max_files) and (max_total_bytes is None or total_bytes < max_total_bytes):
        current = stack.pop()
        try:
            children = sorted(current.iterdir(), key=lambda p: p.name.casefold())
        except OSError:
            continue
        for child in children:
            try:
                st = child.lstat()
            except OSError:
                skipped += 1
                continue
            if stat.S_ISLNK(st.st_mode):
                skipped += 1
                continue
            if stat.S_ISDIR(st.st_mode):
                if child.name.casefold() not in SKIP_DIRS:
                    stack.append(child)
                continue
            if not stat.S_ISREG(st.st_mode):
                skipped += 1
                continue
            if child.suffix.casefold() not in TEXT_SUFFIXES:
                if child.suffix and child.suffix.casefold() not in BINARY_SUFFIXES:
                    unsupported.add(child.suffix.casefold())
                continue
            if st.st_size <= 0 or (max_total_bytes is not None and total_bytes + st.st_size > max_total_bytes):
                skipped += 1
                continue
            try:
                raw = child.read_bytes()
            except OSError:
                skipped += 1
                continue
            rel = str(child.relative_to(root)).replace("\\", "/")
            scanned += 1
            total_bytes += len(raw)
            for row in parse_text_resource(raw, game_id, rel):
                identity = (row["id"], row["language"], row["text"])
                if identity not in seen:
                    seen.add(identity)
                    rows.append(row)

    binary = {"units": [], "counts": {"files_seen": 0, "files_read": 0, "objects": 0, "text_units": 0, "bytes_read": 0}, "status": "disabled", "complete": True}
    if include_binary_assets:
        binary = scan_binary_assets(root, game_id, unitypy_module=unitypy_module)
        for row in binary["units"]:
            identity = (row["id"], row["language"], row["text"])
            if identity not in seen:
                seen.add(identity)
                rows.append(row)

    rows.sort(key=lambda r: (r["priority"], r["source_path"].casefold(), r["context"], r["id"]))
    text_complete = not stack and (max_files is None or scanned < max_files) and (max_total_bytes is None or total_bytes < max_total_bytes)
    return {
        "schema": "unity-e1-inventory-v1",
        "game_id": game_id,
        "units": rows,
        "counts": {
            "files_read": scanned,
            "text_units": len(rows),
            "skipped": skipped,
            "bytes_read": total_bytes,
            "binary_files_seen": binary["counts"]["files_seen"],
            "binary_files_read": binary["counts"]["files_read"],
            "binary_objects": binary["counts"]["objects"],
            "binary_bytes_read": binary["counts"]["bytes_read"],
        },
        "unsupported_extensions": sorted(unsupported),
        "binary_status": binary["status"],
        "complete": text_complete and binary["complete"],
    }
