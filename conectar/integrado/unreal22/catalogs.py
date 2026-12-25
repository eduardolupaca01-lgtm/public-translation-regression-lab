"""Unreal 22 experimental catalog codec. No filesystem writes, no game assets.

Supports the LocRes versions observed in the laboratory and the tab-separated
scenario files of the Dice profile. This is not an installer or a runtime hook.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from struct import pack, unpack_from
import re


MAGIC = bytes.fromhex("0e147475674a03fc4a15909dc3377f1b")
MAX_ENTRIES = 2_000_000
MAX_STRING_BYTES = 16 * 1024 * 1024
CONTROL = re.compile(r"#[A-Za-z_][A-Za-z_0-9]*\([^\r\n)]*\)")


class FormatError(ValueError):
    pass


class Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def take(self, n: int) -> bytes:
        if n < 0 or self.pos + n > len(self.data):
            raise FormatError("truncated record")
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def uint(self) -> int:
        return int.from_bytes(self.take(4), "little")

    def int(self) -> int:
        return int.from_bytes(self.take(4), "little", signed=True)

    def count(self) -> int:
        n = self.uint()
        if n > MAX_ENTRIES:
            raise FormatError("entry count exceeds limit")
        return n

    def string(self) -> str:
        n = self.int()
        if n == 0:
            return ""
        width = 2 if n < 0 else 1
        length = abs(n) * width
        if length > MAX_STRING_BYTES:
            raise FormatError("FString exceeds limit")
        raw = self.take(length)
        if raw[-width:] != bytes(width):
            raise FormatError("FString lacks terminator")
        value = raw[:-width].decode("utf-16-le" if width == 2 else "utf-8")
        if "\0" in value:
            raise FormatError("unexpected NUL within FString")
        return value


def fstring(value: str) -> bytes:
    if "\0" in value:
        raise FormatError("embedded NUL")
    if not value:
        return pack("<i", 0)
    if value.isascii():
        raw = value.encode("ascii") + b"\0"
        size = len(raw)
    else:
        raw = value.encode("utf-16-le") + b"\0\0"
        size = -(len(raw) // 2)
    if len(raw) > MAX_STRING_BYTES:
        raise FormatError("FString exceeds limit")
    return pack("<i", size) + raw


@dataclass(frozen=True)
class Entry:
    namespace: str
    key: str
    namespace_hash: int | None
    key_hash: int | None
    source_hash: int
    text: str


@dataclass(frozen=True)
class Catalog:
    version: int
    entries: tuple[Entry, ...]


def decode_locres(data: bytes) -> Catalog:
    r = Reader(data)
    if r.take(16) != MAGIC:
        raise FormatError("unsupported LocRes magic")
    version = r.take(1)[0]
    if version not in (1, 2, 3):
        raise FormatError(f"unsupported LocRes version {version}")
    offset = int.from_bytes(r.take(8), "little", signed=True)
    if not r.pos <= offset <= len(data) - 4:
        raise FormatError("invalid string table offset")
    sr = Reader(data)
    sr.pos = offset
    strings, refs = [], []
    for _ in range(sr.count()):
        strings.append(sr.string())
        refs.append(sr.int() if version >= 2 else -1)
    if sr.pos != len(data):
        raise FormatError("unexpected bytes after table")
    total = r.count() if version >= 2 else None

    def read_key():
        h = r.uint() if version >= 2 else None
        return r.string(), h

    result: list[Entry] = []
    identities = set()
    namespaces = set()
    uses: Counter[int] = Counter()
    for _ in range(r.count()):
        namespace, ns_hash = read_key()
        if namespace in namespaces:
            raise FormatError("duplicate namespace")
        namespaces.add(namespace)
        for _ in range(r.count()):
            key, key_hash = read_key()
            source_hash = r.uint()
            index = r.int()
            if not 0 <= index < len(strings):
                raise FormatError("invalid localized string index")
            ident = namespace, key
            if ident in identities:
                raise FormatError("duplicate identity")
            identities.add(ident)
            uses[index] += 1
            result.append(Entry(namespace, key, ns_hash, key_hash, source_hash, strings[index]))
            if len(result) > MAX_ENTRIES:
                raise FormatError("too many keys")
    if r.pos != offset or (total is not None and total != len(result)):
        raise FormatError("invalid entry section size/count")
    if version >= 2 and any(ref != -1 and ref != uses[i] for i, ref in enumerate(refs)):
        raise FormatError("inconsistent string reference counts")
    return Catalog(version, tuple(result))


def encode_locres(catalog: Catalog, replacements: dict[tuple[str, str], str] | None = None) -> bytes:
    """Build a new resource. Original keys, hashes and namespaces are immutable."""
    version = catalog.version
    if version not in (1, 2, 3):
        raise FormatError("unsupported version")
    replacements = replacements or {}
    groups: dict[str, tuple[int | None, list[Entry]]] = {}
    texts: dict[str, int] = {}
    counts: Counter[str] = Counter()
    keys = {(e.namespace, e.key) for e in catalog.entries}
    if len(keys) != len(catalog.entries) or not replacements.keys() <= keys:
        raise FormatError("duplicate/unknown replacement identity")
    for e in catalog.entries:
        h, records = groups.setdefault(e.namespace, (e.namespace_hash, []))
        if h != e.namespace_hash:
            raise FormatError("namespace hash mismatch")
        records.append(e)
        value = replacements.get((e.namespace, e.key), e.text)
        texts.setdefault(value, len(texts))
        counts[value] += 1

    def key(value, h):
        if version >= 2 and h is None:
            raise FormatError("missing key hash")
        return (pack("<I", h) if version >= 2 else b"") + fstring(value)

    records = bytearray(pack("<I", len(catalog.entries)) if version >= 2 else b"")
    records += pack("<I", len(groups))
    for namespace, (h, entries) in groups.items():
        records += key(namespace, h) + pack("<I", len(entries))
        for e in entries:
            value = replacements.get((e.namespace, e.key), e.text)
            records += key(e.key, e.key_hash) + pack("<Ii", e.source_hash, texts[value])
    table = bytearray(pack("<I", len(texts)))
    for value in texts:
        table += fstring(value)
        if version >= 2:
            table += pack("<i", counts[value])
    return MAGIC + bytes([version]) + pack("<q", 25 + len(records)) + records + table


@dataclass(frozen=True)
class Scenario:
    slots: tuple[str, ...]

    @staticmethod
    def read(data: bytes) -> Scenario:
        if not data.startswith(b"\xff\xfe"):
            raise FormatError("scenario requires UTF-16LE BOM")
        return Scenario(tuple(data[2:].decode("utf-16-le").split("\t")))

    def write(self, replacements: dict[int, str] | None = None) -> bytes:
        """Replace whole slots, preserving tab topology and all script controls.

        The caller must preserve speaker labels and voice tags verbatim. Newline
        layout remains a caller decision; raw CR/LF and placeholders are checked
        separately by a future rendering adapter.
        """
        replacements = replacements or {}
        if not replacements.keys() <= set(range(len(self.slots))):
            raise FormatError("unknown slot")
        result = list(self.slots)
        for i, value in replacements.items():
            source = self.slots[i]
            if not source.strip() or not value.strip():
                raise FormatError("cannot modify empty slot")
            if "\t" in value or "\0" in value:
                raise FormatError("replacement would alter tab structure")
            if CONTROL.findall(source) != CONTROL.findall(value):
                raise FormatError("replacement would alter script controls")
            result[i] = value
        return b"\xff\xfe" + "\t".join(result).encode("utf-16-le")

    @property
    def nonempty(self) -> int:
        return sum(bool(slot.strip()) for slot in self.slots)
