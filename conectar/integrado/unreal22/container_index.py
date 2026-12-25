"""Experimental, read-only Unreal 5.2 container inventory.

Supports the observed PAK v11 and unencrypted/unsigned IoStore TOC v5 profile.
No extraction to disk, no executables, no third-party decoder bundled.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha1
import json
from pathlib import Path, PurePosixPath
from struct import unpack, unpack_from
from typing import Callable

from catalogs import FormatError, Reader

NONE = 0xFFFFFFFF
MAX_READ = 64 * 1024 * 1024
Decoder = Callable[[str, bytes, int], bytes]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise FormatError(message)


def exact_read(path: Path, off: int, size: int, limit: int = MAX_READ) -> bytes:
    require(0 <= size <= limit and 0 <= off <= path.stat().st_size - size, "invalid read bounds")
    with path.open("rb") as f:
        f.seek(off)
        data = f.read(size)
    require(len(data) == size, "short read")
    return data


def decode(method: str, data: bytes, size: int, decoder: Decoder | None) -> bytes:
    require(0 <= size <= MAX_READ, "decompressed size exceeds limit")
    if method == "None":
        result = data
    elif decoder is None:
        raise FormatError(f"decoder required: {method}")
    else:
        result = decoder(method, data, size)
    require(len(result) == size, "decompression size mismatch")
    return result


def q(r: Reader) -> int:
    return int.from_bytes(r.take(8), "little")


def route(parent: str, child: str) -> str:
    return parent.rstrip("/") + "/" + child.lstrip("/")


@dataclass(frozen=True)
class Resource:
    path: str
    size: int
    index: int


class PakIndex:
    def __init__(self, path: Path, decoder: Decoder | None = None):
        self.path = path
        self.decoder = decoder
        end = path.stat().st_size
        tail = exact_read(path, end - 205, 205)
        require(tail[0] == 0 and tail[1:5] == bytes.fromhex("e1126f5a"), "encrypted or unsupported PAK")
        version, index_off, index_size = unpack_from("<IQQ", tail, 5)
        require(version == 11, "unsupported PAK version")
        raw = exact_read(path, index_off, index_size)
        require(sha1(raw).digest() == tail[25:45], "PAK index SHA1 mismatch")
        self.methods = ["None"] + [tail[45+i*32:45+(i+1)*32].split(b"\0")[0].decode("ascii") for i in range(5)]
        r = Reader(raw)
        mount = r.string()
        count = r.count()
        q(r)  # path hash seed

        def subindex():
            present = r.uint()
            require(present in (0, 1), "invalid subindex flag")
            if not present:
                return None
            off, size = q(r), q(r)
            digest = r.take(20)
            data = exact_read(path, off, size)
            require(sha1(data).digest() == digest, "PAK subindex SHA1 mismatch")
            return data

        subindex()  # path hash index; validate, directory enumeration is authoritative
        directory = subindex()
        self.encoded = r.take(r.uint())
        require(r.uint() == 0, "nonencoded PAK entries unsupported")
        self.resources: dict[str, Resource] = {}
        if directory is not None:
            d = Reader(directory)
            for _ in range(d.count()):
                parent = d.string()
                for _ in range(d.count()):
                    name, pos = d.string(), d.int()
                    require(pos >= 0, "deleted/nonencoded PAK entry unsupported")
                    full = route(mount, route(parent, name))
                    require(full not in self.resources, "duplicate PAK path")
                    _, size, _, _, _, _ = self.entry(pos)
                    self.resources[full] = Resource(full, size, pos)
            require(d.pos == len(directory), "directory length mismatch")
        require(count == len(self.resources), "PAK entry count mismatch")

    def entry(self, pos: int):
        require(0 <= pos < len(self.encoded), "invalid PAK record offset")
        r = Reader(self.encoded)
        r.pos = pos
        bits = r.uint()
        method, encrypted, n = (bits >> 23) & 63, (bits >> 22) & 1, (bits >> 6) & 65535
        step = bits & 63
        step = r.uint() if step == 63 else step << 11
        offset = r.uint() if bits & (1 << 31) else q(r)
        size = r.uint() if bits & (1 << 30) else q(r)
        compressed = (r.uint() if bits & (1 << 29) else q(r)) if method else size
        require(not encrypted and method < len(self.methods), "unsupported PAK record")
        blocks = [r.uint() for _ in range(n)] if method and n > 1 else ([compressed] if method else [])
        return offset, size, compressed, method, step, blocks

    def read(self, path: str) -> bytes:
        o, size, compressed, method, step, blocks = self.entry(self.resources[path].index)
        require(size <= MAX_READ, "resource exceeds read limit")
        h = exact_read(self.path, o, 48)
        _, cs, us, m = unpack_from("<QQQI", h)
        require((cs, us, m) == (compressed, size, method), "PAK entry header mismatch")
        if not method:
            require(exact_read(self.path, o+48, 1) == b"\0", "encrypted data")
            return exact_read(self.path, o+53, size)
        nb = unpack("<I", exact_read(self.path, o+48, 4))[0]
        require(nb == len(blocks), "PAK compression block count mismatch")
        spans = exact_read(self.path, o+52, 16*nb)
        require(exact_read(self.path, o+52+16*nb, 1) == b"\0", "encrypted data")
        out = bytearray()
        for j in range(nb):
            start, end = unpack_from("<QQ", spans, j*16)
            require(end-start == blocks[j], "PAK compressed block size mismatch")
            payload = exact_read(self.path, o+start, end-start)
            out += decode(self.methods[method], payload, min(step or size, size-len(out)), self.decoder)
        require(len(out) == size, "PAK output size mismatch")
        return bytes(out)


class IoIndex:
    def __init__(self, path: Path, decoder: Decoder | None = None):
        self.path = path
        self.decoder = decoder
        self.data_path = path.with_suffix(".ucas")
        b = exact_read(path, 0, path.stat().st_size)
        require(b[:16] == b"-==--==--==--==-" and b[16] == 5 and len(b) >= 144, "unsupported IoStore header")
        hs, n, nb, bs, nm, ml, self.block_size, ds, parts = unpack_from("<9I", b, 20)
        require(hs == 144 and bs == 12 and parts == 1 and self.block_size == 65536, "unsupported IoStore layout")
        require(not b[80] & 6, "encrypted/signed IoStore unsupported")
        require(n <= 2_000_000 and nb <= 2_000_000 and nm <= 16 and ml <= 64, "TOC counts exceed limit")
        seeds = unpack_from("<I", b, 84)[0]
        overflow = unpack_from("<I", b, 96)[0]
        off = hs + n*12
        require(off + n*10 + (seeds+overflow)*4 + nb*12 + nm*ml + ds <= len(b), "truncated TOC tables")
        self.chunks = [(int.from_bytes(b[off+i*10:off+i*10+5], "big"), int.from_bytes(b[off+i*10+5:off+i*10+10], "big")) for i in range(n)]
        off += n*10 + (seeds+overflow)*4
        self.blocks = []
        for j in range(nb):
            v = b[off+j*12:off+(j+1)*12]
            self.blocks.append((int.from_bytes(v[:5], "little"), int.from_bytes(v[5:8], "little"), int.from_bytes(v[8:11], "little"), v[11]))
        off += nb*12
        self.methods = ["None"] + [b[off+i*ml:off+(i+1)*ml].split(b"\0")[0].decode("ascii") for i in range(nm)]
        off += nm*ml
        self.resources: dict[str, Resource] = {}
        if not ds:
            return
        r = Reader(b[off:off+ds])
        mount = r.string()
        dirs = [tuple(r.uint() for _ in range(4)) for _ in range(r.count())]
        files = [tuple(r.uint() for _ in range(3)) for _ in range(r.count())]
        names = [r.string() for _ in range(r.count())]
        require(r.pos == ds and bool(dirs), "invalid directory")
        visited_dirs, visited_files = set(), set()
        pending = [(0, mount)]
        while pending:
            d, parent = pending.pop()
            while d != NONE:
                require(d < len(dirs) and d not in visited_dirs, "invalid directory graph")
                visited_dirs.add(d)
                name, child, sibling, f = dirs[d]
                require(name == NONE or name < len(names), "invalid directory name")
                prefix = parent if name == NONE else route(parent, names[name])
                while f != NONE:
                    require(f < len(files) and f not in visited_files, "invalid file chain")
                    visited_files.add(f)
                    fname, nxt, i = files[f]
                    require(fname < len(names) and i < n, "invalid file index")
                    full = route(prefix, names[fname])
                    require(full not in self.resources, "duplicate IoStore path")
                    self.resources[full] = Resource(full, self.chunks[i][1], i)
                    f = nxt
                if child != NONE:
                    pending.append((child, prefix))
                d = sibling
        require(len(visited_files) == len(files) and len(visited_dirs) == len(dirs), "unreachable directory entries")

    @lru_cache(maxsize=128)
    def block(self, j: int) -> bytes:
        require(0 <= j < len(self.blocks), "invalid compression block")
        off, compressed, size, method = self.blocks[j]
        require(method < len(self.methods) and size <= self.block_size, "unsupported compression block")
        return decode(self.methods[method], exact_read(self.data_path, off, compressed), size, self.decoder)

    def read_range(self, i: int, offset: int, n: int) -> bytes:
        require(0 <= i < len(self.chunks), "invalid chunk")
        base, size = self.chunks[i]
        require(0 <= n <= MAX_READ and 0 <= offset <= size-n, "invalid chunk range")
        if not n:
            return b""
        off = base + offset
        first, last = off//self.block_size, (off+n-1)//self.block_size
        payload = b"".join(self.block(j) for j in range(first, last+1))
        start = off % self.block_size
        require(start+n <= len(payload), "short chunk")
        return payload[start:start+n]

    def read_chunk(self, i: int) -> bytes:
        require(0 <= i < len(self.chunks), "invalid chunk")
        return self.read_range(i, 0, self.chunks[i][1])

    def read(self, path: str) -> bytes:
        return self.read_chunk(self.resources[path].index)


def main():
    p = argparse.ArgumentParser(description="Read-only PAK/IoStore profile inventory")
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    result = []
    for path in sorted(args.directory.glob("*.pak")) + sorted(args.directory.glob("*.utoc")):
        try:
            obj = PakIndex(path) if path.suffix == ".pak" else IoIndex(path)
            result.append({"container": path.name, "resources": len(obj.resources),
                           "extensions": dict(Counter(PurePosixPath(p).suffix.lower() for p in obj.resources))})
        except (FormatError, OSError, UnicodeError, ValueError) as err:
            result.append({"container": path.name, "error": str(err)})
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
