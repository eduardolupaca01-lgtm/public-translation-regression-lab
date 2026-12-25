"""UE 5.2 Zen package export/class inspection, without interpreting properties.

The source of the semantic class names is the game's global ScriptObjects chunk,
not substring guessing. A caller may supply a trusted local block decoder to
IoIndex. Unversioned property layouts intentionally remain unsupported.
"""
from collections import Counter
from dataclasses import dataclass
from struct import unpack, unpack_from

from catalogs import Reader, FormatError
from container_index import IoIndex, require


def name_batch(reader: Reader) -> tuple[str, ...]:
    n = reader.count()
    if not n:
        return ()
    string_bytes = reader.uint()
    reader.take(8+n*8)
    headers = reader.take(n*2)
    start = reader.pos
    names = []
    for i in range(n):
        a, b = headers[2*i:2*i+2]
        wide = bool(a & 128)
        length = ((a & 127) << 8) | b
        value = reader.take(length * (2 if wide else 1))
        names.append(value.decode("utf-16-le" if wide else "utf-8"))
    require(reader.pos-start == string_bytes, "name batch byte count mismatch")
    return tuple(names)


def script_classes(global_index: IoIndex) -> dict[int, str]:
    require(len(global_index.chunks) == 1, "unexpected global ScriptObjects profile")
    reader = Reader(global_index.read_chunk(0))
    names = name_batch(reader)
    classes = {}
    for _ in range(reader.count()):
        name_index, number, global_id, outer, cdo = unpack("<IIQQQ", reader.take(32))
        idx = name_index & 0x3FFFFFFF
        require(idx < len(names), "invalid global name index")
        classes[global_id] = names[idx]
    require(reader.pos == len(reader.data), "unexpected ScriptObjects trailing data")
    return classes


@dataclass(frozen=True)
class Export:
    name: str
    class_name: str
    offset: int
    size: int


def parse_header(header: bytes, package_size: int, classes: dict[int, str]):
    reader = Reader(header)
    versioned, head, package_name, name_number, flags, cooked, hashes, imports, exports, bundle, graph = unpack("<11I", reader.take(44))
    require(versioned == 0, "versioned Zen header not supported")
    require(head == len(header) and 44 <= hashes <= imports <= exports <= bundle <= graph <= head, "invalid Zen offsets")
    require((bundle-exports) % 72 == 0, "invalid export map")
    names = name_batch(reader)
    require(reader.pos <= hashes, "invalid package name batch")
    result = []
    for off in range(exports, bundle, 72):
        serial_offset, serial_size, name_index, number, outer, class_id, super_id, template_id, public_hash, object_flags, filter_flags = unpack_from("<QQIIQQQQQIB", header, off)
        idx = name_index & 0x3FFFFFFF
        data_offset = head + serial_offset - cooked
        require(idx < len(names) and head <= data_offset <= package_size-serial_size, "invalid export bounds")
        label = classes.get(class_id, {0:"LOCAL_EXPORT", 1:"UNRESOLVED_SCRIPT", 2:"PACKAGE_IMPORT", 3:"UNKNOWN"}[class_id >> 62])
        result.append(Export(names[idx], label, data_offset, serial_size))
    return flags, tuple(result)


def package_exports(index: IoIndex, path: str, classes: dict[int, str]):
    resource = index.resources[path]
    first = index.read_range(resource.index, 0, 8)
    size = unpack_from("<I", first, 4)[0]
    require(44 <= size <= min(resource.size, 16*1024*1024), "Zen header size exceeds profile limits")
    header = index.read_range(resource.index, 0, size)
    return parse_header(header, resource.size, classes)


def census(index: IoIndex, classes: dict[int, str]):
    counts = Counter()
    packages = exports = 0
    errors = []
    for path in index.resources:
        if not path.endswith((".uasset", ".umap")):
            continue
        try:
            flags, entries = package_exports(index, path, classes)
            counts.update(e.class_name for e in entries)
            packages += 1
            exports += len(entries)
        except (FormatError, OSError, UnicodeError, ValueError) as error:
            errors.append((path, str(error)))
    return {"packages": packages, "exports": exports, "classes": dict(counts), "errors": errors}
