"""R45 bounded semantic reader for custom MonoBehaviour string collections."""
SCHEMA = "ia-unity-r45-semantic-custom-collection-reader-v1"

MAX_DEPTH = 12
MAX_NODES = 10000
MAX_ENTRIES = 20000
MAX_FIELD_PATH_CHARS = 1024
TEXT_TYPES = (str, bytes, bytearray, memoryview)


def _issue(code, relative_path):
    return {"code": code, "path": relative_path}


def collect_semantic_custom_fields(tree, relative_path, is_player_facing_field):
    """Collect semantic scalar fields and strings in explicitly semantic lists.

    Dict values are selected by their own field names. A semantic list may
    contain direct strings (or nested lists of strings); lists of records are
    traversed by each record's own field names and do not inherit the parent
    field's semantic status.
    """
    stats = {
        "string_fields_seen": 0,
        "string_fields_ignored": 0,
        "semantic_scalar_candidates": 0,
        "collection_fields_seen": 0,
        "collection_values_seen": 0,
        "collection_values_ignored": 0,
        "collection_value_candidates": 0,
        "nodes_visited": 0,
        "max_depth_seen": 0,
    }
    if not isinstance(tree, dict):
        return [], stats, [_issue("UNITY_R45_CUSTOM_TREE_NOT_MAPPING", relative_path)]

    found = []
    depth_limited = False
    budget_limited = False
    entry_limited = False
    path_limited = False

    def visit(value, prefix, depth, allow_scalar_items=False):
        nonlocal depth_limited, budget_limited, entry_limited, path_limited
        stats["max_depth_seen"] = max(stats["max_depth_seen"], depth)
        if depth > MAX_DEPTH:
            depth_limited = True
            return
        if budget_limited or entry_limited:
            return

        if isinstance(value, dict):
            for key in sorted(value.keys(), key=lambda item: str(item).casefold()):
                if not isinstance(key, str):
                    continue
                if stats["nodes_visited"] >= MAX_NODES:
                    budget_limited = True
                    return
                stats["nodes_visited"] += 1
                field_path = (prefix + "/" + key) if prefix else key
                if len(field_path) > MAX_FIELD_PATH_CHARS:
                    path_limited = True
                    continue
                semantic = bool(is_player_facing_field(key))
                child = value[key]
                if isinstance(child, TEXT_TYPES):
                    stats["string_fields_seen"] += 1
                    if semantic:
                        if len(found) >= MAX_ENTRIES:
                            entry_limited = True
                            return
                        found.append((field_path, child, "r45_semantic_scalar_field"))
                        stats["semantic_scalar_candidates"] += 1
                    else:
                        stats["string_fields_ignored"] += 1
                elif isinstance(child, dict):
                    visit(child, field_path, depth + 1, False)
                elif isinstance(child, (list, tuple)):
                    if semantic:
                        stats["collection_fields_seen"] += 1
                    visit(child, field_path, depth + 1, semantic)
                if budget_limited or entry_limited:
                    return

        elif isinstance(value, (list, tuple)):
            for index, child in enumerate(value):
                if stats["nodes_visited"] >= MAX_NODES:
                    budget_limited = True
                    return
                stats["nodes_visited"] += 1
                field_path = prefix + "[" + str(index) + "]"
                if len(field_path) > MAX_FIELD_PATH_CHARS:
                    path_limited = True
                    continue
                if isinstance(child, TEXT_TYPES):
                    stats["string_fields_seen"] += 1
                    stats["collection_values_seen"] += 1
                    if allow_scalar_items:
                        if len(found) >= MAX_ENTRIES:
                            entry_limited = True
                            return
                        found.append((field_path, child, "r45_semantic_string_collection"))
                        stats["collection_value_candidates"] += 1
                    else:
                        stats["string_fields_ignored"] += 1
                        stats["collection_values_ignored"] += 1
                elif isinstance(child, dict):
                    visit(child, field_path, depth + 1, False)
                elif isinstance(child, (list, tuple)):
                    visit(child, field_path, depth + 1, allow_scalar_items)
                if budget_limited or entry_limited:
                    return

    visit(tree, "", 0, False)

    issues = []
    if depth_limited:
        issues.append(_issue("UNITY_R45_CUSTOM_COMPONENT_DEPTH_LIMIT", relative_path))
    if budget_limited:
        issues.append(_issue("UNITY_R45_CUSTOM_COMPONENT_NODE_BUDGET_LIMIT", relative_path))
    if path_limited:
        issues.append(_issue("UNITY_R45_CUSTOM_FIELD_PATH_LIMIT", relative_path))
    if entry_limited:
        issues.append(_issue("UNITY_R45_CUSTOM_COMPONENT_ENTRY_LIMIT", relative_path))

    return found, stats, issues
