"""WOLF-only laboratory reader for explicitly open, stored DXArchive v8.

This is an opt-in structural reader, not a game launcher, unpacker of protected
data, or runtime compatibility claim. It never executes, renames, writes or
repackages a source archive. No key recovery, encryption or compression code.
Only the public, uncompressed layout is supported. The fixtures are original.
"""
from dataclasses import dataclass
from pathlib import Path
import os
import stat
import struct
import unicodedata
from contextlib import ExitStack

HEADER = struct.Struct('<4sI4QIIB15s')
FILE = struct.Struct('<9Q')
DIRECTORY = struct.Struct('<4Q')
STORED = (1 << 64) - 1
OPEN_STORED_FLAGS = 3
MAX_INDEX = 8 << 20
MAX_FILE = 32 << 20
MAX_TOTAL = 160 << 20
MAX_ENTRIES = 20000
MAX_DEPTH = 24
CODECS = {932: 'cp932', 65001: 'utf-8', 1252: 'cp1252', 20127: 'ascii'}
BANNED = frozenset(('CON','PRN','AUX','NUL','CONIN$','CONOUT$',
    *(f'COM{x}' for x in '123456789¹²³'), *(f'LPT{x}' for x in '123456789¹²³')))


def require(condition, code):
    if not condition:
        raise ValueError('DX8_' + code)


def plain_file(path):
    """Reject symlinks and Windows reparse points, including ancestors."""
    for p in (path, *path.parents):
        s = p.lstat()
        require(not stat.S_ISLNK(s.st_mode) and not (
            getattr(s, 'st_file_attributes', 0) & 0x400), 'RUTA')
    require(stat.S_ISREG(path.lstat().st_mode), 'RUTA')


def component(name):
    require(bool(name) and name not in ('.', '..') and
            name[-1] not in ' .' and len(name) <= 255 and
            not any(c in '/\\:*?"<>|' or ord(c) < 32 or ord(c) == 127 for c in name)
            and name.split('.')[0].upper() not in BANNED, 'NOMBRE')
    return name


def identity(s):
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


@dataclass(frozen=True)
class Entry:
    parts: tuple
    offset: int
    size: int

    @property
    def key(self):
        return '/'.join(self.parts)


class OpenDX8:
    """Read one bounded public archive; close with a context manager."""
    def __init__(self, path):
        self.path = Path(path).absolute()
        self.handle = None
        self.entries = {}
        self._identity = None

    def __enter__(self):
        plain_file(self.path)
        self.handle = self.path.open('rb')
        try:
            s = os.fstat(self.handle.fileno())
            require(stat.S_ISREG(s.st_mode) and identity(s) == identity(self.path.lstat()), 'RUTA')
            self._identity = identity(s)
            self._parse(s.st_size)
            return self
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *exc):
        if self.handle is not None:
            self.handle.close()
            self.handle = None

    def _exact(self, offset, count):
        self.handle.seek(offset)
        raw = self.handle.read(count)
        require(len(raw) == count, 'TRUNCADO')
        return raw

    def unchanged(self):
        require(self.handle is not None and
                identity(os.fstat(self.handle.fileno())) == self._identity and
                identity(self.path.lstat()) == self._identity, 'CAMBIO_ORIGEN')

    def _parse(self, size):
        require(size >= HEADER.size, 'CABECERA')
        magic, length, start, table, names_end, dirs_start, cp, flags, _, reserved = HEADER.unpack(self._exact(0, HEADER.size))
        require(magic == b'DX\x08\0', 'VERSION')
        # Check flags BEFORE reading any index or entry. Unknown, encrypted
        # or compressed-index variants are deliberately never interpreted.
        require(flags == OPEN_STORED_FLAGS and not any(reserved), 'PERFIL_NO_ABIERTO')
        require(cp in CODECS, 'CODIFICACION')
        require(HEADER.size <= start <= table <= size and
                0 < length <= MAX_INDEX and table + length == size and
                0 < names_end <= dirs_start < length and
                (dirs_start - names_end) % FILE.size == 0 and
                (length - dirs_start) % DIRECTORY.size == 0, 'RANGOS')
        file_count = (dirs_start - names_end) // FILE.size
        dir_count = (length - dirs_start) // DIRECTORY.size
        require(file_count <= MAX_ENTRIES and 0 < dir_count <= MAX_ENTRIES, 'LIMITE')
        index = self._exact(table, length)
        codec = CODECS[cp]
        names = memoryview(index)[:names_end]

        def name_at(pos):
            require(0 <= pos <= len(names) - 4, 'NOMBRE')
            units = struct.unpack_from('<H', names, pos)[0]
            width = units * 4
            require(0 < width <= 1024 and pos + 4 + 2 * width <= len(names), 'NOMBRE')
            chunks = [bytes(names[pos+4+i*width:pos+4+(i+1)*width]) for i in (0,1)]
            decoded = []
            for chunk in chunks:
                field, sep, pad = chunk.partition(b'\0')
                require(sep and not any(pad), 'NOMBRE')
                try:
                    decoded.append(component(field.decode(codec, 'strict')))
                except UnicodeError as exc:
                    raise ValueError('DX8_CODIFICACION') from exc
            require(decoded[0].casefold() == decoded[1].casefold(), 'NOMBRE')
            return decoded[1]

        used_dirs, used_files, keys, ranges = set(), set(), set(), []
        entries = {}

        def visit(ptr, parent, own, prefix):
            require(len(prefix) <= MAX_DEPTH and ptr % DIRECTORY.size == 0 and
                    0 <= ptr <= length - dirs_start - DIRECTORY.size and ptr not in used_dirs, 'DIRECTORIO')
            used_dirs.add(ptr)
            own_ref, parent_ref, count, begin = DIRECTORY.unpack_from(index, dirs_start + ptr)
            if ptr == 0:
                require(parent_ref == STORED and own_ref in (STORED,0), 'RAIZ')
            else:
                require(parent_ref == parent and own_ref == own, 'DIRECTORIO')
            require(count <= MAX_ENTRIES and begin % FILE.size == 0 and
                    begin <= dirs_start - names_end and count * FILE.size <= dirs_start - names_end - begin,
                    'RANGOS')
            for ordinal in range(count):
                off = begin + ordinal * FILE.size
                require(off not in used_files, 'DUPLICADO')
                used_files.add(off)
                name, attrs, _, _, _, data, amount, packed, huff = FILE.unpack_from(index, names_end + off)
                # Reparse points, device records, and unknown special attributes
                # are never exposed as files. Ordinary archive/readonly/hidden/
                # system/normal/directory flags are sufficient for this profile.
                require(attrs & ~0xB7 == 0, 'ATRIBUTOS')
                parts = prefix + (name_at(name),)
                key = unicodedata.normalize('NFC','/'.join(parts)).casefold()
                require(key not in keys and len('/'.join(parts)) <= 1024, 'DUPLICADO')
                keys.add(key)
                require(packed == STORED and huff == STORED, 'COMPRESION_NO_COMPATIBLE')
                if attrs & 0x10:
                    require(amount == 0, 'DIRECTORIO')
                    visit(data, ptr, off, parts)
                else:
                    require(data <= table-start and amount <= table-start-data, 'RANGOS')
                    entry = Entry(parts, start + data, amount)
                    entries[entry.key] = entry
                    if amount:
                        ranges.append((entry.offset,entry.offset+amount))

        visit(0, STORED, STORED, ())
        # Some writers include a root pseudo-file at record zero. No other
        # unreachable records may be silently disregarded.
        missing = set(range(0, dirs_start-names_end, FILE.size)) - used_files
        require(not missing or missing == {0}, 'INDICE_INCOMPLETO')
        if missing:
            _, attrs, _, _, _, data, length0, packed, huff = FILE.unpack_from(index, names_end)
            require(attrs == 0x10 and data == 0 and length0 == 0 and
                    packed == STORED and huff == STORED, 'RAIZ')
        require(len(used_dirs) == dir_count, 'INDICE_INCOMPLETO')
        ranges.sort()
        require(all(a[1] <= b[0] for a,b in zip(ranges,ranges[1:])), 'SOLAPAMIENTO')
        self.unchanged()
        self.entries = entries

    def read(self, key):
        require(key in self.entries, 'ENTRADA')
        entry = self.entries[key]
        require(entry.size <= MAX_FILE, 'LIMITE')
        self.unchanged()
        result = self._exact(entry.offset, entry.size)
        self.unchanged()
        return result


@dataclass
class VerifiedCore:
    """In-memory verified WOLF resources; never game launch authorization."""
    documents: dict
    report: dict


def verify_open_core(data):
    """Read only explicitly open BasicData/MapData packages from a local
    authorized project. No media payloads, no arbitrary files, no export.
    Both full indices must pass before reading any resource bytes.
    """
    from wolf_text import Resource
    root = Path(data)
    docs = {}
    selected = []
    with ExitStack() as stack:
        basic = stack.enter_context(OpenDX8(root/'BasicData.data'))
        maps = stack.enter_context(OpenDX8(root/'MapData.data'))
        require('CommonEvent.dat' in basic.entries, 'SIN_EVENTOS')
        map_keys = sorted(k for k in maps.entries if '/' not in k and k.lower().endswith('.mps'))
        require(bool(map_keys), 'SIN_MAPAS')
        selected.append((basic,'CommonEvent.dat','BasicData/CommonEvent.dat',None))
        for db in ('DataBase','CDataBase','SysDatabase'):
            dat, project = db+'.dat',db+'.project'
            if dat in basic.entries or project in basic.entries:
                require(dat in basic.entries and project in basic.entries, 'ESQUEMA')
                selected.append((basic,dat,'BasicData/'+dat,project))
        selected.extend((maps,k,'MapData/'+k,None) for k in map_keys)
        total = sum(archive.entries[key].size + (archive.entries[project].size if project else 0)
                    for archive,key,_,project in selected)
        require(total <= MAX_TOTAL, 'LIMITE')
        for archive,key,relative,project in selected:
            raw = archive.read(key)
            schema = archive.read(project) if project else None
            if project:
                require(len(schema) <= 16 << 20, 'LIMITE')
            try:
                # Distinguish event/map/database before using the existing
                # parser. An arbitrary valid WOLF resource is not sufficient.
                common = raw[:6] == b'\0W\0\0OL'
                db = common and raw[7:10] == b'FM\0'
                expected = db if project else common and not db if archive is basic else raw[:16] == bytes(10)+b'WOLFM\0'
                require(expected, 'TIPO_RECURSO')
                doc = Resource(raw,schema)
            except (ValueError,IndexError,UnicodeError,RecursionError,KeyError,struct.error) as exc:
                raise ValueError('DX8_RECURSO_NO_COMPATIBLE') from exc
            docs[relative] = doc
        basic.unchanged()
        maps.unchanged()
        slots = sum(len(doc.slots) for doc in docs.values())
        require(slots > 0, 'SIN_TEXTO')
        return VerifiedCore(docs, dict(profile='DX8_open_stored', packages=2,
            indexed_files=len(basic.entries)+len(maps.entries), verified_resources=len(docs),
            candidate_slots=slots, read_bytes=total, presentation_verified=False,
            source_modified=False))
