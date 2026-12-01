"""R44 surface-specific serialized readers and bounded UI Toolkit UXML reader."""
import csv
import io
import re
import xml.etree.ElementTree as ET

SCHEMA = "ia-unity-r44-surface-readers-v1"
UXML_SCHEMA = "unity-ui-toolkit-uxml-v1"
MAX_UXML_BYTES = 2 * 1024 * 1024
MAX_UXML_ELEMENTS = 20000
MAX_UXML_DEPTH = 64
MAX_UXML_ENTRIES = 20000
MAX_UXML_TEXT_CHARS = 4 * 1024 * 1024
MAX_UXML_FIELD_CHARS = 100000
MAX_SURFACE_TYPES = 128

SURFACE_FIELDS = {
    "surface.guitext": {
        "m_text", "text", "m_tooltip", "tooltip",
    },
    "surface.textmesh": {
        "m_text", "text", "m_tooltip", "tooltip",
    },
    "surface.ugui": {
        "m_text", "text", "m_label", "label", "m_title", "title",
        "m_description", "description", "m_tooltip", "tooltip",
        "m_placeholder", "placeholder", "m_content", "content",
        "m_caption", "caption",
    },
    "surface.tmp": {
        "m_text", "text", "m_label", "label", "m_title", "title",
        "m_description", "description", "m_tooltip", "tooltip",
        "m_placeholder", "placeholder", "m_content", "content",
    },
    "surface.ui_toolkit": {
        "m_text", "text", "m_label", "label", "m_title", "title",
        "m_description", "description", "m_tooltip", "tooltip",
        "m_placeholder", "placeholder", "m_content", "content",
        "m_value", "value",
    },
}

# Only attributes known to represent player-facing UI strings are read.
UXML_TEXT_ATTRIBUTES = {
    "label": ("text", "label", "tooltip"),
    "button": ("text", "tooltip"),
    "toggle": ("label", "tooltip"),
    "foldout": ("text", "tooltip"),
    "helpbox": ("text", "tooltip"),
    "textfield": ("label", "placeholder", "value", "tooltip"),
    "dropdownfield": ("label", "choices", "tooltip"),
    "popupfield": ("label", "choices", "tooltip"),
    "enumfield": ("label", "tooltip"),
    "integerfield": ("label", "tooltip"),
    "floatfield": ("label", "tooltip"),
    "longfield": ("label", "tooltip"),
    "doublefield": ("label", "tooltip"),
    "vector2field": ("label", "tooltip"),
    "vector3field": ("label", "tooltip"),
    "vector4field": ("label", "tooltip"),
    "rectfield": ("label", "tooltip"),
    "boundsfield": ("label", "tooltip"),
    "colorfield": ("label", "tooltip"),
    "objectfield": ("label", "tooltip"),
    "propertyfield": ("label", "tooltip"),
    "maskfield": ("label", "tooltip"),
    "layermaskfield": ("label", "tooltip"),
    "layerfield": ("label", "tooltip"),
    "tagfield": ("label", "tooltip"),
    "toolbarbutton": ("text", "tooltip"),
    "toolbarmenu": ("text", "tooltip"),
    "tab": ("label", "tooltip"),
    "progressbar": ("title", "tooltip"),
    "groupbox": ("text", "tooltip"),
    "text": ("text", "tooltip"),
    "textelement": ("text", "tooltip"),
}
UXML_CONTENT_ROLES = {
    "dropdownfield": "content.options",
    "popupfield": "content.options",
    "textfield": "content.options",
    "enumfield": "content.options",
    "integerfield": "content.options",
    "floatfield": "content.options",
    "longfield": "content.options",
    "doublefield": "content.options",
    "tab": "content.menus",
    "toolbarbutton": "content.menus",
    "toolbarmenu": "content.menus",
    "progressbar": "content.hud",
    "helpbox": "content.notifications",
}
UXML_STRUCTURAL_ELEMENTS = {
    "uxml", "visualelement", "scrollview", "listview", "treeview",
    "twopanesplitview", "multicolumnlistview", "multicolumntreeview",
    "toolbar", "toolbarspacer", "toolbarseparator", "toolbarsearchfield",
    "toolbartoggle", "tabview", "im guicontainer".replace(" ", ""),
    "template", "instance", "attribute", "styles", "style", "styleinclude",
    "templatecontainer", "editorwindow", "inspector",
}
BINDING_EXPRESSION = re.compile(r"^\s*\{\s*(?:Binding|LocalizedString|Property|Resource)\b", re.IGNORECASE)
NONLINGUISTIC = re.compile(r"^[\s\d\W_]+$", re.UNICODE)


def _local_name(value):
    if not isinstance(value, str):
        return ""
    return value.rsplit("}", 1)[-1].split(":")[-1]


def _namespace(value):
    if isinstance(value, str) and value.startswith("{") and "}" in value:
        return value[1:].split("}", 1)[0]
    return ""


def _text_candidate(value):
    if not isinstance(value, str) or not value or len(value) > MAX_UXML_FIELD_CHARS or "\x00" in value:
        return False
    controls = sum(1 for char in value if ord(char) < 32 and char not in "\r\n\t")
    if controls or not any(char.isalpha() for char in value):
        return False
    return True

def _choice_values(raw):
    if not isinstance(raw, str) or len(raw) > MAX_UXML_FIELD_CHARS:
        return None
    try:
        rows = list(csv.reader(io.StringIO(raw, newline=""), strict=True))
    except csv.Error:
        return None
    if len(rows) != 1 or len(rows[0]) > 1000:
        return None
    return rows[0]


def _surface_component_name(namespace, local):
    if namespace:
        return namespace + "." + local
    return "UnityEngine.UIElements." + local


def parse_uxml_bytes(raw, relative_path=""):
    """Extract only declared player-facing attributes from bounded UXML documents."""
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        return {
            "state": "failed", "schema": UXML_SCHEMA, "entries": [],
            "surface_type_counts": {}, "surface_type_text_counts": {},
            "issues": [{"code": "UNITY_R44_UXML_NOT_BYTES", "path": relative_path}],
        }
    raw = bytes(raw)
    if not raw or len(raw) > MAX_UXML_BYTES:
        return {
            "state": "failed", "schema": UXML_SCHEMA, "entries": [],
            "surface_type_counts": {}, "surface_type_text_counts": {},
            "issues": [{"code": "UNITY_R44_UXML_SIZE_LIMIT", "path": relative_path}],
        }
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16", "strict")
        else:
            text = raw.decode("utf-8-sig", "strict")
    except UnicodeError:
        return {
            "state": "failed", "schema": UXML_SCHEMA, "entries": [],
            "surface_type_counts": {}, "surface_type_text_counts": {},
            "issues": [{"code": "UNITY_R44_UXML_ENCODING_UNSUPPORTED", "path": relative_path}],
        }
    if "\x00" in text or any(0xD800 <= ord(char) <= 0xDFFF for char in text):
        return {
            "state": "failed", "schema": UXML_SCHEMA, "entries": [],
            "surface_type_counts": {}, "surface_type_text_counts": {},
            "issues": [{"code": "UNITY_R44_UXML_INVALID_TEXT", "path": relative_path}],
        }
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, re.IGNORECASE):
        return {
            "state": "failed", "schema": UXML_SCHEMA, "entries": [],
            "surface_type_counts": {}, "surface_type_text_counts": {},
            "issues": [{"code": "UNITY_R44_UXML_DTD_FORBIDDEN", "path": relative_path}],
        }
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, ValueError, RecursionError):
        return {
            "state": "failed", "schema": UXML_SCHEMA, "entries": [],
            "surface_type_counts": {}, "surface_type_text_counts": {},
            "issues": [{"code": "UNITY_R44_UXML_PARSE_FAILED", "path": relative_path}],
        }
    if _local_name(root.tag).casefold() != "uxml":
        return {
            "state": "pending", "schema": None, "entries": [],
            "surface_type_counts": {}, "surface_type_text_counts": {},
            "issues": [{"code": "UNITY_R44_UXML_ROOT_UNRECOGNIZED", "path": relative_path}],
        }

    entries = []
    issues = []
    surface_type_counts = {}
    surface_type_text_counts = {}
    total_text_chars = 0
    element_count = 0
    unsupported_elements = []
    custom_namespace_elements = []
    stack = [(root, "UXML", 0)]
    surface_type_overflow = 0
    while stack:
        element, parent_context, depth = stack.pop()
        element_count += 1
        if element_count > MAX_UXML_ELEMENTS:
            issues.append({"code": "UNITY_R44_UXML_ELEMENT_LIMIT", "path": relative_path})
            break
        local = _local_name(element.tag)
        if len(local) > 128:
            issues.append({"code": "UNITY_R44_UXML_ELEMENT_NAME_LIMIT", "path": relative_path})
            local = local[:128]
        folded = local.casefold()
        namespace = _namespace(element.tag)
        if depth > MAX_UXML_DEPTH:
            issues.append({"code": "UNITY_R44_UXML_DEPTH_LIMIT", "path": relative_path})
            continue
        context = parent_context + "/" + local + "[" + str(element_count) + "]"
        if len(context) > 1800:
            context = context[:1800]
            issues.append({"code": "UNITY_R44_UXML_CONTEXT_LIMIT", "path": relative_path})
        component_type = _surface_component_name(namespace, local)[:256]
        is_ui_namespace = not namespace or "uielements" in namespace.casefold()
        attributes = UXML_TEXT_ATTRIBUTES.get(folded) if is_ui_namespace else None
        if namespace and not is_ui_namespace and len(custom_namespace_elements) < 20:
            custom_namespace_elements.append(local)
            issues.append({
                "code": "UNITY_R44_UXML_CUSTOM_NAMESPACE_ELEMENT_PENDING",
                "path": relative_path,
                "element": local,
            })
        if attributes is not None:
            if component_type in surface_type_counts:
                surface_type_counts[component_type] += 1
            elif len(surface_type_counts) < MAX_SURFACE_TYPES:
                surface_type_counts[component_type] = 1
                surface_type_text_counts[component_type] = 0
            else:
                surface_type_overflow += 1
            element_has_text = False
            for attribute in attributes:
                raw_value = element.attrib.get(attribute)
                if raw_value is None or not raw_value.strip():
                    continue
                if BINDING_EXPRESSION.match(raw_value):
                    issues.append({
                        "code": "UNITY_R44_UXML_BINDING_EXPRESSION_PENDING",
                        "path": relative_path,
                        "source_location": relative_path + "#" + context + "@" + attribute,
                    })
                    continue
                values = _choice_values(raw_value) if attribute == "choices" else [raw_value]
                if values is None:
                    issues.append({
                        "code": "UNITY_R44_UXML_CHOICES_PARSE_FAILED",
                        "path": relative_path,
                        "source_location": relative_path + "#" + context + "@" + attribute,
                    })
                    continue
                for choice_index, candidate in enumerate(values):
                    if not _text_candidate(candidate):
                        continue
                    if len(entries) >= MAX_UXML_ENTRIES or total_text_chars + len(candidate) > MAX_UXML_TEXT_CHARS:
                        issues.append({"code": "UNITY_R44_UXML_TEXT_BUDGET_LIMIT", "path": relative_path})
                        break
                    field_name = attribute + "[" + str(choice_index) + "]" if attribute == "choices" else attribute
                    location = relative_path + "#" + context + "@" + field_name
                    entry = {
                        "source_kind": "unity_ui_toolkit_uxml",
                        "context": location,
                        "source_location": location,
                        "component_type": component_type,
                        "surface_id": "surface.ui_toolkit",
                        "field": field_name,
                        "field_detection": "r44_uxml_element_attribute_allowlist",
                        "text": candidate,
                    }
                    if folded in UXML_CONTENT_ROLES:
                        entry["content_role"] = UXML_CONTENT_ROLES[folded]
                    entries.append(entry)
                    total_text_chars += len(candidate)
                    element_has_text = True
            # TextElement-like content may be authored as an XML text node.
            if folded in {"label", "text", "textelement", "button", "helpbox"}:
                raw_node_text = element.text or ""
                if _text_candidate(raw_node_text):
                    if len(entries) >= MAX_UXML_ENTRIES or total_text_chars + len(raw_node_text) > MAX_UXML_TEXT_CHARS:
                        issues.append({"code": "UNITY_R44_UXML_TEXT_BUDGET_LIMIT", "path": relative_path})
                    else:
                        location = relative_path + "#" + context + "@#text"
                        entry = {
                            "source_kind": "unity_ui_toolkit_uxml",
                            "context": location,
                            "source_location": location,
                            "component_type": component_type,
                            "surface_id": "surface.ui_toolkit",
                            "field": "#text",
                            "field_detection": "r44_uxml_element_text_node",
                            "text": raw_node_text,
                        }
                        if folded in UXML_CONTENT_ROLES:
                            entry["content_role"] = UXML_CONTENT_ROLES[folded]
                        entries.append(entry)
                        total_text_chars += len(raw_node_text)
                        element_has_text = True
            if element_has_text and component_type in surface_type_counts:
                surface_type_text_counts[component_type] = surface_type_text_counts.get(component_type, 0) + 1
        elif is_ui_namespace and folded not in UXML_STRUCTURAL_ELEMENTS:
            if len(unsupported_elements) < 20:
                unsupported_elements.append(local)
            issues.append({
                "code": "UNITY_R44_UXML_ELEMENT_UNSUPPORTED",
                "path": relative_path,
                "element": local[:128],
            })
        if folded == "imguicontainer":
            issues.append({
                "code": "UNITY_R44_UXML_IMGUI_CONTAINER_NOT_SCANNED",
                "path": relative_path,
                "source_location": relative_path + "#" + context,
            })
        children = list(element)
        for child in reversed(children):
            stack.append((child, context, depth + 1))

    return {
        "state": "parsed",
        "schema": UXML_SCHEMA,
        "entries": entries,
        "surface_type_counts": dict(sorted(surface_type_counts.items(), key=lambda item: item[0].casefold())),
        "surface_type_text_counts": dict(sorted(surface_type_text_counts.items(), key=lambda item: item[0].casefold())),
        "element_count": element_count,
        "text_entries": len(entries),
        "text_characters": total_text_chars,
        "unsupported_elements": sorted(set(unsupported_elements), key=str.casefold),
        "custom_namespace_elements": sorted(set(custom_namespace_elements), key=str.casefold),
        "surface_type_overflow_count": surface_type_overflow,
        "issues": issues[:1000],
        "read_only": True,
        "game_executed": False,
    }


def extract_surface_component_tree(tree, relative_path, type_name, path_id, surface_id, decode_text):
    """Read only surface-specific text fields from a serialized component tree."""
    allowed = SURFACE_FIELDS.get(surface_id)
    if not allowed or not isinstance(tree, dict):
        return [], [{"code": "UNITY_R44_SURFACE_READER_UNAVAILABLE", "path": relative_path}]
    allowed = set(allowed)
    container_fields = set()
    if "dropdown" in str(type_name).casefold():
        container_fields.add("m_options")
        allowed.add("m_options")
    found = []
    issues = []
    budget = [0]
    depth_limited = False
    budget_limited = False
    stack = [(tree, "", 0)]
    while stack:
        value, prefix, depth = stack.pop()
        if depth > 12:
            depth_limited = True
            continue
        if budget[0] >= 10000:
            budget_limited = True
            continue
        if isinstance(value, dict):
            items = sorted(value.items(), key=lambda item: str(item[0]).casefold(), reverse=True)
            for key, child in items:
                if not isinstance(key, str):
                    continue
                budget[0] += 1
                field_path = (prefix + "/" + key) if prefix else key
                if key.casefold() in allowed and isinstance(child, (str, bytes, bytearray, memoryview)):
                    found.append((field_path, child))
                elif key.casefold() in container_fields and isinstance(child, (dict, list, tuple)):
                    stack.append((child, field_path, depth + 1))
                if budget[0] >= 10000:
                    break
        elif isinstance(value, (list, tuple)):
            for index in range(len(value) - 1, -1, -1):
                child = value[index]
                budget[0] += 1
                field_path = prefix + "[" + str(index) + "]"
                if isinstance(child, (dict, list, tuple)):
                    stack.append((child, field_path, depth + 1))
                if budget[0] >= 10000:
                    break

    if depth_limited:
        issues.append({"code": "UNITY_R44_SURFACE_DEPTH_LIMIT", "path": relative_path})
    if budget_limited or budget[0] >= 10000:
        issues.append({"code": "UNITY_R44_SURFACE_NODE_BUDGET_LIMIT", "path": relative_path})
    entries = []
    for field_path, raw_value in found:
        text, reason = decode_text(raw_value)
        if reason:
            continue
        location = relative_path + "#" + str(type_name) + ":" + str(path_id) + "/" + field_path
        entries.append({
            "source_kind": "unity_surface_component_candidate",
            "context": location,
            "source_location": location,
            "component_type": str(type_name)[:128],
            "surface_id": surface_id,
            "field": field_path,
            "field_detection": "r44_surface_specific_allowlist",
            "text": text,
        })
        if len(entries) >= 20000:
            issues.append({"code": "UNITY_R44_SURFACE_ENTRY_LIMIT", "path": relative_path})
            break
    return entries, issues
