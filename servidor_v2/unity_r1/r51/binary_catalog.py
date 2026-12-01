"""Bounded reader for Unity Addressables BinaryContentCatalogData v3."""
import struct

MAGIC = 0x0DE38942
SUPPORTED_VERSIONS = {3}
MAX_BYTES = 16 * 1024 * 1024
MAX_ITEMS = 100000
MAX_DEPENDENCIES = 512
MAX_GRAPH_NODES = 200000
MAX_STRING_PARTS = 1024
MAX_BUNDLE_REFERENCES = 4096
SENTINEL = 0xFFFFFFFF
UNICODE_FLAG = 0x80000000
DYNAMIC_FLAG = 0x40000000
CLEAR_MASK = 0x3FFFFFFF


class BinaryCatalogError(ValueError):
    pass


class _Reader:
    def __init__(self, raw):
        self.raw = bytes(raw)
        if not 32 <= len(self.raw) <= MAX_BYTES:
            raise BinaryCatalogError("binary-catalog-size")

    def _bytes(self, offset, size):
        if type(offset) is not int or type(size) is not int or offset < 0 or size < 0:
            raise BinaryCatalogError("binary-catalog-offset")
        if offset > len(self.raw) or size > len(self.raw) - offset:
            raise BinaryCatalogError("binary-catalog-bounds")
        return self.raw[offset:offset + size]

    def u32(self, offset):
        return struct.unpack("<I", self._bytes(offset, 4))[0]

    def read_string(self, string_id, separator=None):
        if string_id == SENTINEL:
            return None
        if type(string_id) is not int or not 0 <= string_id <= SENTINEL:
            raise BinaryCatalogError("binary-catalog-string-id")
        if string_id & DYNAMIC_FLAG:
            if not separator:
                raise BinaryCatalogError("binary-catalog-dynamic-separator")
            next_id = string_id & CLEAR_MASK
            seen = set()
            parts = []
            while next_id != SENTINEL:
                next_id &= CLEAR_MASK
                if next_id in seen or len(seen) >= MAX_STRING_PARTS:
                    raise BinaryCatalogError("binary-catalog-dynamic-cycle")
                seen.add(next_id)
                string_part, next_id = struct.unpack("<II", self._bytes(next_id, 8))
                parts.append(self._read_auto_string(string_part))
            return separator.join(reversed(parts))
        return self._read_auto_string(string_id)

    def _read_auto_string(self, string_id):
        if string_id == SENTINEL or string_id & DYNAMIC_FLAG:
            raise BinaryCatalogError("binary-catalog-string-flags")
        unicode = bool(string_id & UNICODE_FLAG)
        offset = string_id & CLEAR_MASK if unicode else string_id
        if offset < 4:
            raise BinaryCatalogError("binary-catalog-string-offset")
        length = self.u32(offset - 4)
        if length > MAX_BYTES or (unicode and length % 2):
            raise BinaryCatalogError("binary-catalog-string-length")
        raw = self._bytes(offset, length)
        try:
            return raw.decode("utf-16-le" if unicode else "ascii", "strict")
        except UnicodeError as error:
            raise BinaryCatalogError("binary-catalog-string-encoding") from error

    def read_type_name(self, offset):
        assembly_id, class_id = struct.unpack("<II", self._bytes(offset, 8))
        assembly = self.read_string(assembly_id, ".")
        class_name = self.read_string(class_id, ".")
        if not assembly or not class_name:
            raise BinaryCatalogError("binary-catalog-type-name")
        return class_name

    def read_object_string(self, offset):
        if offset == SENTINEL:
            return None
        type_offset, object_offset = struct.unpack("<II", self._bytes(offset, 8))
        class_name = self.read_type_name(type_offset)
        if class_name not in ("String", "System.String"):
            return None
        string_id = self.u32(object_offset)
        separator_value = struct.unpack("<H", self._bytes(object_offset + 4, 2))[0]
        separator = chr(separator_value) if separator_value else None
        return self.read_string(string_id, separator)

    def read_array(self, offset, item_size, limit=MAX_ITEMS):
        if offset == SENTINEL:
            return []
        if offset < 4 or item_size <= 0:
            raise BinaryCatalogError("binary-catalog-array-offset")
        size = self.u32(offset - 4)
        if size > MAX_BYTES or size % item_size:
            raise BinaryCatalogError("binary-catalog-array-size")
        count = size // item_size
        if count > limit:
            raise BinaryCatalogError("binary-catalog-array-limit")
        data = self._bytes(offset, size)
        if not count:
            return []
        if item_size == 4:
            return [item[0] for item in struct.iter_unpack("<I", data)]
        if item_size == 8:
            return list(struct.iter_unpack("<II", data))
        raise BinaryCatalogError("binary-catalog-array-type")

    def read_location(self, offset):
        _primary, internal, _provider, dependencies, _dep_hash, _extra, type_offset = struct.unpack(
            "<IIIIiII", self._bytes(offset, 28)
        )
        type_name = self.read_type_name(type_offset)
        internal_id = self.read_string(internal, "/")
        dep_offsets = self.read_array(dependencies, 4, MAX_DEPENDENCIES)
        return {
            "offset": offset,
            "type": type_name,
            "internal_id": internal_id,
            "dependencies": dep_offsets,
        }


def parse_binary_catalog(raw, source_path=""):
    """Return validated local Addressables dependency evidence, or None."""
    try:
        reader = _Reader(raw)
        magic, version, keys_offset, _id, _instance, _scene, _init, _hash = struct.unpack(
            "<ii6I", reader._bytes(0, 32)
        )
        if magic != MAGIC or version not in SUPPORTED_VERSIONS:
            return None
        key_rows = reader.read_array(keys_offset, 8, MAX_ITEMS)
        from catalog_graph import local_bundle

        location_cache = {}
        bundle_references = set()
        stringtable_references = set()
        stringtable_addresses = set()
        graph_nodes = 0
        limited = False

        def location(offset):
            if offset not in location_cache:
                location_cache[offset] = reader.read_location(offset)
            return location_cache[offset]

        def walk(root_offset):
            nonlocal graph_nodes, limited
            pending = [root_offset]
            seen = set()
            while pending:
                current = pending.pop()
                if current == SENTINEL or current in seen:
                    continue
                seen.add(current)
                graph_nodes += 1
                if graph_nodes > MAX_GRAPH_NODES:
                    limited = True
                    return
                current_location = location(current)
                yield current_location
                pending.extend(current_location["dependencies"])

        def add_local_bundle(target, internal_id):
            if not isinstance(internal_id, str) or not internal_id.casefold().endswith(".bundle"):
                return
            try:
                target.add(local_bundle(internal_id).casefold())
            except (ValueError, TypeError):
                return

        for key_offset, location_set_offset in key_rows:
            key = reader.read_object_string(key_offset)
            location_offsets = reader.read_array(location_set_offset, 4, MAX_ITEMS)
            for root_offset in location_offsets:
                if root_offset == SENTINEL:
                    continue
                root = location(root_offset)
                is_stringtable = root["type"].rsplit(".", 1)[-1] == "StringTable"
                if is_stringtable:
                    stringtable_addresses.add((key or "", root_offset))
                    if len(stringtable_addresses) > 2048:
                        limited = True
                        break
                for dependency in walk(root_offset):
                    add_local_bundle(bundle_references, dependency["internal_id"])
                    if is_stringtable:
                        add_local_bundle(stringtable_references, dependency["internal_id"])
                    if len(bundle_references) > MAX_BUNDLE_REFERENCES or len(stringtable_references) > MAX_BUNDLE_REFERENCES:
                        limited = True
                        break
                if limited:
                    break
            if limited:
                break

        return {
            "recognized": True,
            "limited": limited,
            "format": "binary",
            "path": source_path,
            "bundle_references": sorted(bundle_references)[:MAX_BUNDLE_REFERENCES],
            "stringtable_bundle_references": sorted(stringtable_references)[:MAX_BUNDLE_REFERENCES],
            "stringtable_addresses": min(len(stringtable_addresses), 2048),
            "stringtable_graph_limited": limited,
        }
    except (BinaryCatalogError, OSError, ValueError, TypeError, IndexError, struct.error, RecursionError):
        return None
