"""Length-prefixed UTF-8 protocol and bounded warm-cache snapshot for SIGLUS LIVE."""
from __future__ import annotations

import os
import re
import struct
import tempfile
import ctypes
import hashlib
import time
from pathlib import Path

REQUEST_HEADER = struct.Struct("<II")
RESPONSE_HEADER = struct.Struct("<III")
SNAPSHOT_HEADER = struct.Struct("<8s32sI")
SNAPSHOT_ENTRY = struct.Struct("<II")
MAX_FRAME_BYTES = 16 * 1024
MAX_SNAPSHOT_BYTES = 128 * 1024 * 1024
MAX_SNAPSHOT_ROWS = 200000
MAX_NATIVE_WIDE_CHARS = 2048
SNAPSHOT_MAGIC = b"SIGLWC01"
ERROR_PIPE_BUSY = 231
ERROR_FILE_NOT_FOUND = 2
OPEN_EXISTING = 3
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_ATTRIBUTE_NORMAL = 0x00000080


def _valid_nonce(nonce: str) -> bool:
    return isinstance(nonce, str) and re.fullmatch(r"[0-9a-f]{32}", nonce) is not None


def encode_request(sequence: int, source: str) -> bytes:
    if type(sequence) is not int or not 0 <= sequence <= 0xFFFFFFFF:
        raise ValueError("SIGLUS_LIVE_SEQUENCE_INVALID")
    if not isinstance(source, str) or not source:
        raise ValueError("SIGLUS_LIVE_TEXT_INVALID")
    payload = source.encode("utf-8", "strict")
    if len(payload) > MAX_FRAME_BYTES:
        raise ValueError("SIGLUS_LIVE_FRAME_TOO_LARGE")
    return REQUEST_HEADER.pack(sequence, len(payload)) + payload


def encode_response(sequence: int, status: int, translated: str = "") -> bytes:
    if type(sequence) is not int or not 0 <= sequence <= 0xFFFFFFFF:
        raise ValueError("SIGLUS_LIVE_SEQUENCE_INVALID")
    if status not in (0, 1):
        raise ValueError("SIGLUS_LIVE_STATUS_INVALID")
    payload = translated.encode("utf-8", "strict") if status == 0 else b""
    if len(payload) > MAX_FRAME_BYTES:
        raise ValueError("SIGLUS_LIVE_FRAME_TOO_LARGE")
    return RESPONSE_HEADER.pack(sequence, status, len(payload)) + payload


def decode_request(frame: bytes) -> tuple[int, str]:
    if not isinstance(frame, bytes) or len(frame) < REQUEST_HEADER.size:
        raise ValueError("SIGLUS_LIVE_REQUEST_TRUNCATED")
    sequence, size = REQUEST_HEADER.unpack_from(frame)
    if size == 0 or size > MAX_FRAME_BYTES or len(frame) != REQUEST_HEADER.size + size:
        raise ValueError("SIGLUS_LIVE_REQUEST_SIZE_INVALID")
    return sequence, frame[REQUEST_HEADER.size:].decode("utf-8", "strict")


def decode_response(frame: bytes) -> tuple[int, int, str]:
    if not isinstance(frame, bytes) or len(frame) < RESPONSE_HEADER.size:
        raise ValueError("SIGLUS_LIVE_RESPONSE_TRUNCATED")
    sequence, status, size = RESPONSE_HEADER.unpack_from(frame)
    if status not in (0, 1) or size > MAX_FRAME_BYTES or len(frame) != RESPONSE_HEADER.size + size:
        raise ValueError("SIGLUS_LIVE_RESPONSE_SIZE_INVALID")
    if status == 0 and size == 0:
        raise ValueError("SIGLUS_LIVE_RESPONSE_EMPTY")
    text = frame[RESPONSE_HEADER.size:].decode("utf-8", "strict") if size else ""
    return sequence, status, text


def encode_cache_snapshot(nonce: str, rows: list[tuple[str, str]]) -> bytes:
    if not _valid_nonce(nonce):
        raise ValueError("SIGLUS_LIVE_NONCE_INVALID")
    if len(rows) > MAX_SNAPSHOT_ROWS:
        raise ValueError("SIGLUS_LIVE_SNAPSHOT_ROWS_INVALID")
    encoded = []
    seen = set()
    total = SNAPSHOT_HEADER.size
    for source, translated in rows:
        if not isinstance(source, str) or not isinstance(translated, str):
            continue
        if not source or not translated or source == translated or source in seen:
            continue
        src = source.encode("utf-8", "strict")
        dst = translated.encode("utf-8", "strict")
        if len(src) > MAX_FRAME_BYTES or len(dst) > MAX_FRAME_BYTES:
            continue
        row_size = SNAPSHOT_ENTRY.size + len(src) + len(dst)
        if total + row_size > MAX_SNAPSHOT_BYTES:
            break
        encoded.append(SNAPSHOT_ENTRY.pack(len(src), len(dst)) + src + dst)
        total += row_size
        seen.add(source)
    return SNAPSHOT_HEADER.pack(SNAPSHOT_MAGIC, nonce.encode("ascii"), len(encoded)) + b"".join(encoded)


def decode_cache_snapshot(raw: bytes, nonce: str) -> list[tuple[str, str]]:
    if not _valid_nonce(nonce) or not isinstance(raw, bytes) or len(raw) < SNAPSHOT_HEADER.size or len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("SIGLUS_LIVE_SNAPSHOT_INVALID")
    magic, token, count = SNAPSHOT_HEADER.unpack_from(raw)
    if magic != SNAPSHOT_MAGIC or token != nonce.encode("ascii") or count > MAX_SNAPSHOT_ROWS:
        raise ValueError("SIGLUS_LIVE_SNAPSHOT_HEADER_INVALID")
    pos = SNAPSHOT_HEADER.size
    rows = []
    seen = set()
    for _ in range(count):
        if pos + SNAPSHOT_ENTRY.size > len(raw):
            raise ValueError("SIGLUS_LIVE_SNAPSHOT_TRUNCATED")
        source_size, target_size = SNAPSHOT_ENTRY.unpack_from(raw, pos)
        pos += SNAPSHOT_ENTRY.size
        if not 1 <= source_size <= MAX_FRAME_BYTES or not 1 <= target_size <= MAX_FRAME_BYTES:
            raise ValueError("SIGLUS_LIVE_SNAPSHOT_ROW_SIZE_INVALID")
        end = pos + source_size + target_size
        if end > len(raw):
            raise ValueError("SIGLUS_LIVE_SNAPSHOT_TRUNCATED")
        source = raw[pos:pos + source_size].decode("utf-8", "strict")
        translated = raw[pos + source_size:end].decode("utf-8", "strict")
        pos = end
        if not source or not translated or source == translated or source in seen:
            raise ValueError("SIGLUS_LIVE_SNAPSHOT_ROW_INVALID")
        rows.append((source, translated))
        seen.add(source)
    if pos != len(raw):
        raise ValueError("SIGLUS_LIVE_SNAPSHOT_TRAILING_DATA")
    return rows


def _ordinary_directory(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise ValueError("SIGLUS_LIVE_ROOT_INVALID")
    attributes = getattr(path.stat(), "st_file_attributes", 0)
    if attributes & 0x400:
        raise ValueError("SIGLUS_LIVE_ROOT_REPARSE_POINT")


def _atomic_write(path: Path, payload: bytes) -> None:
    _ordinary_directory(path.parent)
    if path.is_symlink():
        raise ValueError("SIGLUS_LIVE_SNAPSHOT_PATH_INVALID")
    fd, temporary = tempfile.mkstemp(prefix=".siglus-live-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_cache_snapshot(memory, live_root: Path, nonce: str, quality, *,
                         legacy_cache_schema: str = "",
                         legacy_excluded_sources=()) -> int:
    _ordinary_directory(live_root)
    if not _valid_nonce(nonce):
        raise ValueError("SIGLUS_LIVE_NONCE_INVALID")
    rows = []
    seen = set()
    lock = getattr(memory, "lock", None)
    if lock is not None:
        lock.acquire()
    try:
        cursor = memory.db.execute(
            "SELECT key_sha256, source, original, translated FROM translations "
            "WHERE schema_version=? ORDER BY created_unix DESC, rowid DESC LIMIT ?",
            (2, MAX_SNAPSHOT_ROWS * 4),
        )
        excluded_sources = legacy_excluded_sources or ()
        for stored_key, language, source, translated in cursor:
            if language not in ("ja", "en") or source in seen:
                continue
            # Previous betas wrote a small set of fixed Spanish UI values into
            # SQLite under the v1 key namespace. Do not publish those stale
            # rows to the native hook; the live worker will ask OPUS for them.
            # Once OPUS writes a v2 row for the same source, it is eligible.
            if legacy_cache_schema and source.strip() in excluded_sources:
                legacy_key = hashlib.sha256(
                    (legacy_cache_schema + "\0live-full\0" + language + "\0" + source).encode("utf-8")
                ).hexdigest()
                if stored_key == legacy_key:
                    continue
            if not isinstance(source, str) or not isinstance(translated, str):
                continue
            if not source or not translated or source == translated:
                continue
            # The native x86 hook stores strings in a bounded 2,048-unit
            # std::wstring. One oversized row must never invalidate the
            # entire snapshot and hide otherwise valid menu choices.
            try:
                if (len(source.encode("utf-16-le")) // 2 > MAX_NATIVE_WIDE_CHARS or
                        len(translated.encode("utf-16-le")) // 2 > MAX_NATIVE_WIDE_CHARS):
                    continue
            except UnicodeEncodeError:
                continue
            if quality(language, source, translated):
                continue
            rows.append((source, translated))
            seen.add(source)
            if len(rows) >= MAX_SNAPSHOT_ROWS:
                break
    finally:
        if lock is not None:
            lock.release()
    raw = encode_cache_snapshot(nonce, rows)
    _atomic_write(live_root / "warm-cache.bin", raw)
    return len(rows)


def _read_exact(kernel32, handle, size: int) -> bytes:
    from ctypes import byref, create_string_buffer, wintypes
    result = bytearray()
    while len(result) < size:
        buffer = create_string_buffer(size - len(result))
        received = wintypes.DWORD(0)
        ok = kernel32.ReadFile(handle, buffer, len(buffer), byref(received), None)
        if not ok or received.value == 0:
            raise EOFError("SIGLUS_LIVE_PIPE_CLOSED")
        result.extend(buffer.raw[:received.value])
    return bytes(result)


def _write_all(kernel32, handle, payload: bytes) -> None:
    from ctypes import byref, create_string_buffer, wintypes
    offset = 0
    while offset < len(payload):
        part = payload[offset:]
        buffer = create_string_buffer(part)
        written = wintypes.DWORD(0)
        ok = kernel32.WriteFile(handle, buffer, len(part), byref(written), None)
        if not ok or written.value == 0:
            raise EOFError("SIGLUS_LIVE_PIPE_CLOSED")
        offset += written.value


def _connect_pipe(pipe_name: str, timeout_seconds: float):
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE
    )
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.ReadFile.argtypes = (
        wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID
    )
    kernel32.ReadFile.restype = wintypes.BOOL
    kernel32.WriteFile.argtypes = (
        wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID
    )
    kernel32.WriteFile.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.WaitNamedPipeW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD)
    kernel32.WaitNamedPipeW.restype = wintypes.BOOL
    invalid_handle = ctypes.c_void_p(-1).value
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        handle = kernel32.CreateFileW(
            pipe_name, GENERIC_READ | GENERIC_WRITE, 0, None,
            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, None
        )
        if handle not in (None, invalid_handle):
            return kernel32, handle
        error = ctypes.get_last_error()
        if error not in (ERROR_PIPE_BUSY, ERROR_FILE_NOT_FOUND):
            raise OSError(error, "SIGLUS_LIVE_PIPE_CONNECT_FAILED")
        kernel32.WaitNamedPipeW(pipe_name, 250)
        time.sleep(0.05)
    raise TimeoutError("SIGLUS_LIVE_PIPE_CONNECT_TIMEOUT")


def run_named_pipe_client(pipe_name: str, translate, connect_timeout: float = 30.0):
    if os.name != "nt" or not isinstance(pipe_name, str) or not pipe_name.startswith("\\\\.\\pipe\\"):
        raise ValueError("SIGLUS_LIVE_PIPE_INVALID")
    kernel32, handle = _connect_pipe(pipe_name, connect_timeout)
    try:
        while True:
            header = _read_exact(kernel32, handle, REQUEST_HEADER.size)
            sequence, size = REQUEST_HEADER.unpack(header)
            if size == 0 or size > MAX_FRAME_BYTES:
                raise ValueError("SIGLUS_LIVE_REQUEST_SIZE_INVALID")
            source = _read_exact(kernel32, handle, size).decode("utf-8", "strict")
            try:
                translated = translate(source)
                response = (
                    encode_response(sequence, 0, translated)
                    if isinstance(translated, str) and translated
                    else encode_response(sequence, 1)
                )
            except Exception:
                response = encode_response(sequence, 1)
            _write_all(kernel32, handle, response)
    except EOFError:
        return
    finally:
        kernel32.CloseHandle(handle)
