"""R41 explicit structured localization readers and context-safe deduplication.

Only declared schemas are interpreted. Unknown JSON/CSV/XML documents remain
pending; arbitrary scalar values are never guessed to be player-facing text.
"""
import csv
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET

SCHEMA = "ia-unity-r41-structured-readers-v1"
JSON_SCHEMA = "unity-ia-catalog-v1"
CSV_SCHEMA = "unity-ia-csv-v1"
XML_SCHEMA = "unity-ia-xml-v1"
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
MAX_TEXT_CHARS = 100000
MAX_ROWS = 20000
MAX_TOTAL_CHARS = 4 * 1024 * 1024
MAX_KEY_CHARS = 1024
MAX_CONTEXT_CHARS = 2048
MAX_CONTEXT_GROUP_CHARS = 512
LANGUAGES = ("en", "ja")
CSV_MARKER = "#unity-ia-csv-v1"
CSV_HEADERS = (
    ("key", "context", "en", "ja"),
    ("key", "context", "context_group", "en", "ja"),
)
STRUCTURED_EXTENSIONS = {".json", ".csv", ".xml", ".tsv", ".yaml", ".yml"}


class StructuredError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise StructuredError("UNITY_R41_JSON_DUPLICATE_KEY")
        result[key] = value
    return result


def _reject_json_constant(_value):
    raise StructuredError("UNITY_R41_JSON_NONFINITE_NUMBER")


def _safe_string(value, field, maximum, allow_empty=False):
    if not isinstance(value, str):
        raise StructuredError("UNITY_R41_FIELD_NOT_STRING:" + field)
    if len(value) > maximum or "\x00" in value:
        raise StructuredError("UNITY_R41_FIELD_SIZE_OR_NUL:" + field)
    if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise StructuredError("UNITY_R41_FIELD_SURROGATE:" + field)
    if not allow_empty and not value.strip():
        raise StructuredError("UNITY_R41_FIELD_EMPTY:" + field)
    controls = sum(1 for char in value if ord(char) < 32 and char not in "\r\n\t")
    if controls:
        raise StructuredError("UNITY_R41_FIELD_CONTROL_CHARACTER:" + field)
    return value


def _make_entries(rows, source_format, base_location, source_schema):
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise StructuredError("UNITY_R41_ROW_COUNT")
    entries = []
    seen_rows = set()
    total_chars = 0
    for index, row in enumerate(rows, 1):
        before_entries = len(entries)
        if not isinstance(row, dict):
            raise StructuredError("UNITY_R41_ROW_NOT_OBJECT")
        allowed = {"key", "context", "context_group", "en", "ja"}
        required = {"key", "context"}
        if not required <= set(row) or not set(row) <= allowed:
            raise StructuredError("UNITY_R41_ROW_FIELDS")
        if not ({"en", "ja"} & set(row)):
            raise StructuredError("UNITY_R41_ROW_WITHOUT_LANGUAGE")
        key = _safe_string(row["key"], "key", MAX_KEY_CHARS)
        context = _safe_string(row["context"], "context", MAX_CONTEXT_CHARS)
        context_group = _safe_string(
            row.get("context_group", context),
            "context_group",
            MAX_CONTEXT_GROUP_CHARS,
        )
        row_identity = (context, key)
        if row_identity in seen_rows:
            raise StructuredError("UNITY_R41_DUPLICATE_LOCALIZATION_ENTRY")
        seen_rows.add(row_identity)
        for language in LANGUAGES:
            if language not in row:
                continue
            source = _safe_string(row[language], language, MAX_TEXT_CHARS, allow_empty=True)
            if not source.strip():
                continue
            total_chars += len(source)
            if total_chars > MAX_TOTAL_CHARS:
                raise StructuredError("UNITY_R41_DOCUMENT_TEXT_BUDGET")
            entries.append({
                "source_kind": "unity_structured_" + source_format,
                "format": source_format,
                "schema": source_schema,
                "source_language": language,
                "key": key,
                "context": context,
                "context_group": context_group,
                "source_location": base_location,
                "row": index,
                "text": source,
            })
        if len(entries) == before_entries:
            raise StructuredError("UNITY_R41_ROW_WITHOUT_NONEMPTY_LANGUAGE")
    return entries


def _parse_json(text, base_location):
    try:
        data = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except StructuredError:
        raise
    except (ValueError, TypeError, RecursionError):
        raise StructuredError("UNITY_R41_JSON_PARSE_FAILED") from None
    if not isinstance(data, dict) or data.get("schema") != JSON_SCHEMA:
        raise StructuredError("UNITY_R41_JSON_SCHEMA_PENDING")
    if set(data) != {"schema", "entries"}:
        raise StructuredError("UNITY_R41_JSON_TOP_LEVEL_FIELDS")
    return _make_entries(data["entries"], "json", base_location, JSON_SCHEMA)


def _parse_csv(text, base_location):
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != CSV_MARKER:
        raise StructuredError("UNITY_R41_CSV_SCHEMA_PENDING")
    body = "".join(lines[1:])
    try:
        reader = csv.reader(io.StringIO(body, newline=""), strict=True)
        header = next(reader, None)
        if tuple(header or ()) not in CSV_HEADERS:
            raise StructuredError("UNITY_R41_CSV_HEADER")
        rows = []
        for values in reader:
            if not values:
                continue
            if len(rows) >= MAX_ROWS:
                raise StructuredError("UNITY_R41_ROW_COUNT")
            if len(values) != len(header):
                raise StructuredError("UNITY_R41_CSV_COLUMN_COUNT")
            rows.append(dict(zip(header, values)))
    except StructuredError:
        raise
    except (csv.Error, StopIteration, UnicodeError):
        raise StructuredError("UNITY_R41_CSV_PARSE_FAILED") from None
    if not rows:
        raise StructuredError("UNITY_R41_CSV_EMPTY")
    return _make_entries(rows, "csv", base_location, CSV_SCHEMA)


def _parse_xml(text, base_location):
    lowered = text.casefold()
    if "<!doctype" in lowered or "<!entity" in lowered:
        raise StructuredError("UNITY_R41_XML_DTD_FORBIDDEN")
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, ValueError, RecursionError):
        raise StructuredError("UNITY_R41_XML_PARSE_FAILED") from None
    if root.tag != "unity-ia-catalog" or root.attrib != {"schema": XML_SCHEMA}:
        raise StructuredError("UNITY_R41_XML_SCHEMA_PENDING")
    if root.text and root.text.strip():
        raise StructuredError("UNITY_R41_XML_ROOT_TEXT")
    rows = []
    for child in root:
        if child.tag != "entry":
            raise StructuredError("UNITY_R41_XML_ELEMENT")
        if child.attrib.keys() - {"key", "context", "context_group"}:
            raise StructuredError("UNITY_R41_XML_ENTRY_ATTRIBUTES")
        if not {"key", "context"} <= set(child.attrib):
            raise StructuredError("UNITY_R41_XML_ENTRY_ATTRIBUTES")
        if child.text and child.text.strip():
            raise StructuredError("UNITY_R41_XML_ENTRY_TEXT")
        row = dict(child.attrib)
        seen_languages = set()
        for language_node in child:
            if language_node.tag not in LANGUAGES or language_node.attrib or list(language_node):
                raise StructuredError("UNITY_R41_XML_LANGUAGE_ELEMENT")
            if language_node.tag in seen_languages:
                raise StructuredError("UNITY_R41_XML_DUPLICATE_LANGUAGE")
            seen_languages.add(language_node.tag)
            row[language_node.tag] = language_node.text or ""
            if language_node.tail and language_node.tail.strip():
                raise StructuredError("UNITY_R41_XML_MIXED_CONTENT")
        if not seen_languages:
            raise StructuredError("UNITY_R41_XML_ENTRY_WITHOUT_LANGUAGE")
        if child.tail and child.tail.strip():
            raise StructuredError("UNITY_R41_XML_MIXED_CONTENT")
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise StructuredError("UNITY_R41_ROW_COUNT")
    return _make_entries(rows, "xml", base_location, XML_SCHEMA)


def _decode_document(raw):
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise StructuredError("UNITY_R41_DOCUMENT_NOT_BYTES")
    raw = bytes(raw)
    if not raw or len(raw) > MAX_DOCUMENT_BYTES:
        raise StructuredError("UNITY_R41_DOCUMENT_SIZE")
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16", "strict")
        else:
            text = raw.decode("utf-8-sig", "strict")
    except UnicodeError:
        raise StructuredError("UNITY_R41_DOCUMENT_ENCODING") from None
    if "\x00" in text:
        raise StructuredError("UNITY_R41_DOCUMENT_NUL")
    return text


def parse_structured_text(text, extension="", base_location=""):
    """Parse one of the explicit R41 schemas, or report that its schema is pending."""
    if not isinstance(text, str):
        return {"state": "failed", "format": None, "schema": None, "entries": [],
                "issues": [{"code": "UNITY_R41_DOCUMENT_NOT_TEXT"}]}
    if len(text) > MAX_DOCUMENT_BYTES or "\x00" in text:
        return {"state": "failed", "format": None, "schema": None, "entries": [],
                "issues": [{"code": "UNITY_R41_DOCUMENT_SIZE_OR_NUL", "path": base_location}]}
    if any(0xD800 <= ord(char) <= 0xDFFF for char in text):
        return {"state": "failed", "format": None, "schema": None, "entries": [],
                "issues": [{"code": "UNITY_R41_DOCUMENT_SURROGATE", "path": base_location}]}
    try:
        if len(text.encode("utf-8", "strict")) > MAX_DOCUMENT_BYTES:
            return {"state": "failed", "format": None, "schema": None, "entries": [],
                    "issues": [{"code": "UNITY_R41_DOCUMENT_SIZE", "path": base_location}]}
    except UnicodeError:
        return {"state": "failed", "format": None, "schema": None, "entries": [],
                "issues": [{"code": "UNITY_R41_DOCUMENT_SURROGATE", "path": base_location}]}
    suffix = extension.casefold() if isinstance(extension, str) else ""
    stripped = text.lstrip("\ufeff \t\r\n")
    if suffix == ".json" or re.match(r'^\{\s*"schema"\s*:', stripped):
        source_format = "json"
        parser = _parse_json
    elif suffix == ".csv" or stripped.startswith(CSV_MARKER):
        source_format = "csv"
        parser = _parse_csv
    elif suffix == ".xml" or stripped.startswith("<?xml") or stripped.startswith("<unity-ia-catalog"):
        source_format = "xml"
        parser = _parse_xml
    elif suffix in STRUCTURED_EXTENSIONS:
        return {
            "state": "pending",
            "format": suffix.lstrip("."),
            "schema": None,
            "entries": [],
            "issues": [{"code": "UNITY_R41_FORMAT_SCHEMA_PENDING", "path": base_location}],
        }
    else:
        return {"state": "not_structured", "format": None, "schema": None, "entries": [], "issues": []}
    try:
        entries = parser(text, base_location)
    except StructuredError as error:
        state = "pending" if error.code.endswith("SCHEMA_PENDING") else "failed"
        return {
            "state": state,
            "format": source_format,
            "schema": None,
            "entries": [],
            "issues": [{"code": error.code, "path": base_location}],
        }
    schema = entries[0]["schema"] if entries else (
        JSON_SCHEMA if source_format == "json" else CSV_SCHEMA if source_format == "csv" else XML_SCHEMA
    )
    return {
        "state": "parsed",
        "format": source_format,
        "schema": schema,
        "entries": entries,
        "issues": [],
    }


def parse_structured_bytes(raw, extension="", base_location=""):
    try:
        text = _decode_document(raw)
    except StructuredError as error:
        return {
            "state": "failed",
            "format": extension.lstrip(".") if isinstance(extension, str) else None,
            "schema": None,
            "entries": [],
            "issues": [{"code": error.code, "path": base_location}],
        }
    return parse_structured_text(text, extension, base_location)


def build_translation_units(entries):
    """Deduplicate only identical text within the same explicit context group.

    Different contexts remain separate unless the source schema explicitly
    assigns the same context_group. Every original occurrence is retained.
    """
    groups = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
            continue
        language = entry.get("source_language", "und")
        context = entry.get("context", "unknown")
        context_group = entry.get("context_group") or context
        text = entry["text"]
        identity = (language, text, context_group)
        group = groups.setdefault(identity, [])
        group.append({
            "context": context,
            "key": entry.get("key"),
            "source_location": entry.get("source_location"),
            "source_kind": entry.get("source_kind"),
            "format": entry.get("format"),
            "row": entry.get("row"),
        })
    units = []
    for (language, source, context_group), occurrences in groups.items():
        occurrences.sort(key=lambda row: (
            str(row.get("source_location") or ""),
            str(row.get("context") or ""),
            str(row.get("key") or ""),
            str(row.get("source_kind") or ""),
        ))
        identity_bytes = json.dumps(
            [language, context_group, source],
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        unit_id = hashlib.sha256(identity_bytes).hexdigest()
        units.append({
            "unit_id": unit_id,
            "source_language": language,
            "context_group": context_group,
            "text": source,
            "text_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
            "occurrence_count": len(occurrences),
            "contexts": sorted({row["context"] for row in occurrences if row.get("context")}),
            "keys": sorted({row["key"] for row in occurrences if row.get("key")}),
            "occurrences": occurrences,
        })
    units.sort(key=lambda row: (
        row["source_language"],
        row["context_group"],
        row["text"],
        row["unit_id"],
    ))
    return units
