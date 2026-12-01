"""R45 bounded semantic reader for custom MonoBehaviour string collections."""
SCHEMA = "ia-unity-r45-semantic-custom-collection-reader-v1"

MAX_DEPTH = 12
MAX_NODES = 10000
MAX_ENTRIES = 20000
MAX_FIELD_PATH_CHARS = 1024
TEXT_TYPES = (str, bytes, bytearray, memoryview)
CONTAINER_TYPES = (dict, list, tuple)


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
    issues = []
    stack = [(tree, "", 0, False)]
    depth_limited = False
    budget_limited = False
    entry_limited = False
    path_limited = False

    while stack:
        value, prefix, depth, allow_scalar_items = stack.pop()
        stats["max_depth_seen"] = max(stats["max_depth_seen"], depth)
        if depth > MAX_DEPTH:
            depth_limited = True
            continue

        if isinstance(value, dict):
            items = sorted(value.items(), key=lambda item: str(item[0]).casefold(), reverse=True)
            for key, child in items:
                if not isinstance(key, str):
                    continue
                if stats["nodes_visited"] >= MAX_NODES:
                    budget_limited = True
                    break
                stats["nodes_visited"] += 1
                field_path = (prefix + "/" + key) if prefix else key
                if len(field_path) > MAX_FIELD_PATH_CHARS:
                    path_limited = True
                    continue
                semantic = bool(is_player_facing_field(key))
                if isinstance(child, TEXT_TYPES):
                    stats["string_fields_seen"] += 1
                    if semantic:
                        if len(found) >= MAX_ENTRIES:
                            entry_limited = True
                            break
                        found.append((field_path, child, "r45_semantic_scalar_field"))
                        stats["semantic_scalar_candidates"] += 1
                    else:
                        stats["string_fields_ignored"] += 1
                elif isinstance(child, dict):
                    stack.append((child, field_path, depth + 1, False))
                elif isinstance(child, (list, tuple)):
                    if semantic:
                        stats["collection_fields_seen"] += 1
                    stack.append((child, field_path, depth + 1, semantic))
            if budget_limited or entry_limited:
                break

        elif isinstance(value, (list, tuple)):
            for index in range(len(value) - 1, -1, -1):
                if stats["nodes_visited"] >= MAX_NODES:
                    budget_limited = True
                    break
                stats["nodes_visited"] += 1
                child = value[index]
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
                            break
                        found.append((field_path, child, "r45_semantic_string_collection"))
                        stats["collection_value_candidates"] += 1
                    else:
                        stats["string_fields_ignored"] += 1
                        stats["collection_values_ignored"] += 1
                elif isinstance(child, dict):
                    stack.append((child, field_path, depth + 1, False))
                elif isinstance(child, (list, tuple)):
                    stack.append((child, field_path, depth + 1, allow_scalar_items))
                if len(found) >= MAX_ENTRIES:
                    entry_limited = True
                    break
            if budget_limited or entry_limited:
                break

    if depth_limited:
        issues.append(_issue("UNITY_R45_CUSTOM_COMPONENT_DEPTH_LIMIT", relative_path))
    if budget_limited:
        issues.append(_issue("UNITY_R45_CUSTOM_COMPONENT_NODE_BUDGET_LIMIT", relative_path))
    if path_limited:
        issues.append(_issue("UNITY_R45_CUSTOM_FIELD_PATH_LIMIT", relative_path))
    if entry_limited:
        issues.append(_issue("UNITY_R45_CUSTOM_COMPONENT_ENTRY_LIMIT", relative_path))

    return found, stats, issues
